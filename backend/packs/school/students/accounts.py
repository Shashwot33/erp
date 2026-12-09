import re
from typing import TypedDict

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from kernel.people.models import PersonContact
from kernel.people.services import add_contact, create_person
from kernel.rbac.models import Role
from kernel.rbac.services import assign_role

from packs.school.identity.models import Mailbox
from packs.school.students.models import StudentProfile
from packs.school.students.services import link_guardian


class GuardianDetails(TypedDict):
    first_name: str
    last_name: str
    email: str
    phone: str


def ensure_account(display_name: str, email: str, phone: str, role: str) -> Membership:
    email, phone = email.strip().lower(), phone.strip()
    if email:
        validate_email(email)
    if phone and not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        raise ValidationError(_("Use an international phone number beginning with +."))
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


@transaction.atomic
def attach_student(student: StudentProfile, *, email: str = "", phone: str = "") -> None:
    if not email and not phone:
        email = (
            Mailbox.objects.filter(person=student.person, is_void=False)
            .values_list("address", flat=True)
            .first()
            or ""
        )
    if not email and not phone:
        return
    member = ensure_account(
        f"{student.person.first_name} {student.person.last_name}", email, phone, "student"
    )
    if (
        StudentProfile.objects.filter(account_id=member.user_id, is_void=False)
        .exclude(pk=student.pk)
        .exists()
    ):
        raise ValidationError(_("This account is already linked to another student."))
    if student.account_id and student.account_id != member.user_id:
        raise ValidationError(_("This student already has an account."))
    if not student.account_id:
        student.account = member.user
        student.save()


@transaction.atomic
def attach_guardian(
    student: StudentProfile, data: GuardianDetails, *, primary: bool = True
) -> None:
    email, phone = data["email"].strip().lower(), data["phone"].strip()
    if not (email or phone):
        raise ValidationError(_("A guardian requires a phone number or email."))
    member = ensure_account(f"{data['first_name']} {data['last_name']}", email, phone, "parent")
    if student.guardians.filter(account=member.user, is_void=False).exists():
        return
    filters = {"phone": phone} if phone else {"email": email}
    previous = (
        PersonContact.objects.filter(is_void=False, **filters).select_related("person").first()
    )
    if previous is None:
        person = create_person({"first_name": data["first_name"], "last_name": data["last_name"]})
        add_contact(person.pk, phone=phone, email=email, whatsapp=False)
    else:
        person = previous.person
    link_guardian(student.pk, person.pk, member.pk, primary=primary)
