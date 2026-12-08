from datetime import date
from typing import Any
from uuid import UUID, uuid5

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from kernel.accounts.services import create_member
from kernel.people.models import PersonContact, PersonRole
from kernel.people.services import add_contact, add_role, create_person
from kernel.rbac.models import Role
from kernel.rbac.services import assign_role, seed_default_roles
from kernel.tenancy.context import scope, tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from shared.finance.models import Account, ChargeItem
from shared.finance.services import Posting, checked_paisa, control_account, post_journal
from shared.hr.models import Employee
from shared.notify.services import add_sms_credit

from packs.school.academics.services import create_year
from packs.school.exams.setup import configure_policy
from packs.school.pilot.models import OpeningBalance
from packs.school.students.models import StudentProfile
from packs.school.students.services import link_guardian, register_student

OPTIONAL_MODULES = ("attendance", "fees", "exams", "portal", "assistant")


@transaction.atomic
def onboard(actor: User, data: dict[str, Any]) -> Tenant:
    active = scope.get()
    if (
        not settings.ONBOARDING_CONTROL_TENANT
        or not active
        or not Tenant.objects.select_for_update()
        .filter(pk=active.tenant_id, slug=settings.ONBOARDING_CONTROL_TENANT)
        .exists()
    ):
        raise PermissionDenied
    if Tenant.objects.filter(slug=data["slug"]).exists():
        raise ValidationError(_("The tenant slug is already in use."))
    tenant = Tenant.objects.create(name=data["name"], slug=data["slug"], plan=data["plan"])
    with tenant_scope(tenant.pk, ip=active.ip, user_agent=active.user_agent) as setup:
        setup.actor_id = actor.pk
        seed_default_roles()
        owner = create_member(
            email=data["owner_email"],
            phone=None,
            password=data["owner_password"],
            display_name=data["owner_name"],
        )
        assign_role(owner.pk, Role.objects.get(code="owner").pk)
        for code in OPTIONAL_MODULES:
            FeatureFlag.objects.create(code=code, enabled=code in data["features"])
        create_year(**data["academic_year"])
        income = Account.objects.create(
            code="fee-income", name="Fee income", kind=Account.Kind.INCOME
        )
        for item in data["fee_heads"]:
            ChargeItem.objects.create(
                name=item["name"],
                default_price=checked_paisa(item["amount"]),
                income_account=income,
            )
        for code, name, kind in (
            ("receivable", "Accounts receivable", Account.Kind.ASSET),
            ("advances", "Customer advances", Account.Kind.LIABILITY),
        ):
            Account.objects.create(code=code, name=name, kind=kind)
            TenantSetting.objects.create(key=f"finance-{code}", value=code)
        configure_policy(**data["grade_policy"])
        if data["sms_credit"]:
            add_sms_credit(data["sms_credit"], "Pilot onboarding")
    return tenant


def ensure_contact_account(display_name: str, email: str, phone: str, role: str) -> Membership:
    fields = {"phone": phone} if phone else {"email": email}
    user = User.objects.filter(**fields).first()
    if user:
        if (email and user.email != email) or (phone and user.phone != phone):
            raise ValidationError(_("The contact identifiers do not match the account."))
        member = Membership.objects.filter(user=user, is_void=False).first()
        if not member:
            raise ValidationError(_("An existing cross-tenant account requires an invitation."))
    else:
        user = User.objects.create_user(email or None, phone=phone or None)
        member = Membership.objects.create(user=user, display_name=display_name)
    assign_role(member.pk, Role.objects.get(code=role, is_void=False).pk)
    return member


def import_student(row: dict[str, str]) -> None:
    student = register_student(
        {
            "first_name": row["first_name"],
            "last_name": row["last_name"],
            "dob": date.fromisoformat(row["dob"]) if row["dob"] else None,
        },
        year_id=UUID(row["year_id"]),
        section_id=UUID(row["section_id"]),
        number=row["number"],
    )
    if row["phone"] or row["email"]:
        account = ensure_contact_account(
            f"{row['first_name']} {row['last_name']}",
            row["email"].lower(),
            row["phone"],
            "student",
        )
        student.account = account.user
        student.save()


def import_guardian(row: dict[str, str]) -> None:
    student = StudentProfile.objects.get(number=row["student_number"], is_void=False)
    email, phone = row["email"].lower(), row["phone"]
    if not (email or phone):
        raise ValidationError(_("A guardian requires a phone number or email."))
    member = ensure_contact_account(
        f"{row['first_name']} {row['last_name']}", email, phone, "parent"
    )
    contacts = PersonContact.objects.filter(is_void=False)
    contacts = contacts.filter(phone=phone) if phone else contacts.filter(email=email)
    previous = contacts.select_related("person").first()
    if previous is None:
        person = create_person({"first_name": row["first_name"], "last_name": row["last_name"]})
        add_contact(person.pk, phone=phone, email=email, whatsapp=False)
    else:
        person = previous.person
    if not student.guardians.filter(account=member.user, is_void=False).exists():
        link_guardian(student.pk, person.pk, member.pk, primary=row["primary"].lower() == "true")


def import_staff(row: dict[str, str]) -> None:
    person = create_person({"first_name": row["first_name"], "last_name": row["last_name"]})
    add_role(person.pk, PersonRole.Kind.STAFF)
    Employee.objects.create(person=person, code=row["employee_code"])


def import_opening(row: dict[str, str]) -> None:
    student = StudentProfile.objects.get(number=row["student_number"], is_void=False)
    amount = checked_paisa(int(row["paisa"]), positive=True)
    day = date.fromisoformat(row["date"])
    key = row["reference"]
    StudentProfile.objects.select_for_update().get(pk=student.pk)
    previous = OpeningBalance.objects.filter(reference=key).first()
    if previous:
        if (previous.student_id, previous.amount, previous.date) != (student.pk, amount, day):
            raise ValidationError(_("This opening reference already has different details."))
        return
    receivable = control_account("receivable", Account.Kind.ASSET)
    equity = Account.objects.get(
        code=row["equity_account"], kind=Account.Kind.EQUITY, is_void=False
    )
    entry = post_journal(
        [Posting(receivable.pk, debit=amount), Posting(equity.pk, credit=amount)],
        source="opening-fee",
        reference=uuid5(student.tenant_id, key),
        day=day,
    )
    OpeningBalance.objects.create(
        student=student, reference=key, amount=amount, date=day, entry=entry
    )
