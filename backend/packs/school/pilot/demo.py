from datetime import date, time, timedelta
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.demo import (
    DEMO_EMAIL_DOMAIN,
    DEMO_PLAN,
    DEMO_SLUG,
    available,
    eligible,
    enabled,
)
from kernel.accounts.models import Membership, User
from kernel.accounts.services import set_actor
from kernel.people.services import create_person
from kernel.rbac.models import Role, UserRole
from kernel.rbac.services import assign_role, seed_default_roles
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant, TenantSetting
from rest_framework.exceptions import NotFound
from shared.finance.models import Account, ChargeItem
from shared.finance.services import create_fiscal_year
from shared.hr.models import Employee

from packs.school.academics.services import (
    assign_teacher,
    configure_slot,
    configure_subject,
    create_class,
    create_year,
)
from packs.school.exams.setup import configure_exam, configure_policy
from packs.school.fees.services import (
    FeePrice,
    assign_structure,
    configure_structure,
    generate_fees,
    prepare_run,
)
from packs.school.homework.models import Homework
from packs.school.students.models import StudentProfile
from packs.school.students.services import link_guardian, register_student

DEMO_ENTRY_ROLES = (
    "parent",
    "student",
    "teacher",
    "admin",
    "owner",
    "super_admin",
    "principal",
    "accountant",
    "coordinator",
    "canteen_vendor",
    "gate_operator",
    "nurse",
    "receptionist",
)


def demo_user(role: str) -> User:
    if not available():
        raise NotFound()
    assignment = (
        UserRole.objects.select_related("membership__user")
        .filter(
            membership__user__email=f"{role}@{DEMO_EMAIL_DOMAIN}",
            membership__is_void=False,
            role__code=role,
            role__is_system=True,
            role__is_void=False,
            is_void=False,
        )
        .first()
    )
    if assignment is None or not eligible(assignment.membership.user):
        raise NotFound()
    return assignment.membership.user


def seed_members() -> dict[str, Membership]:
    seed_default_roles()
    members = {}
    for role in DEMO_ENTRY_ROLES:
        email = f"{role}@{DEMO_EMAIL_DOMAIN}"
        user = User.objects.filter(email=email).first()
        if user is None:
            user = User.objects.create_user(email)
            member = Membership.objects.create(
                user=user, display_name=f"Demo {role.replace('_', ' ')}"
            )
        else:
            existing = Membership.objects.filter(user=user, is_void=False).first()
            if existing is None or not eligible(user):
                raise ValidationError(_("A reserved demo account already exists."))
            member = existing
        assign_role(member.pk, Role.objects.get(code=role, is_system=True).pk)
        members[role] = member
    return members


def seed_fees(year_id: UUID, room_id: UUID, students: list[StudentProfile], today: date) -> None:
    create_fiscal_year("EXAMPLE", date(today.year, 1, 1), date(today.year, 12, 31))
    for key, name, kind in (
        ("receivable", "Receivables", Account.Kind.ASSET),
        ("advances", "Advances", Account.Kind.LIABILITY),
    ):
        Account.objects.create(code=key, name=name, kind=kind)
        TenantSetting.objects.create(key=f"finance-{key}", value=key)
    income = Account.objects.create(
        code="tuition", name="EXAMPLE tuition", kind=Account.Kind.INCOME
    )
    charge = ChargeItem.objects.create(
        name="EXAMPLE tuition", income_account=income, default_price=100000
    )
    structure = configure_structure(
        year_id=year_id,
        classroom_id=room_id,
        name="EXAMPLE school fees",
        lines=[FeePrice(charge.pk, 100000)],
    )
    for student in students:
        assign_structure(
            structure_id=structure.pk, student_id=student.pk, overrides={}, scholarship=False
        )
    run = prepare_run(
        structure_id=structure.pk, period="example", due_on=today + timedelta(days=10)
    )
    generate_fees(run.pk)


@transaction.atomic
def seed_demo_school() -> Tenant:
    if not enabled():
        raise ValidationError(_("Enable the local demo role switcher before seeding."))
    tenant, _created = Tenant.objects.select_for_update().get_or_create(
        slug=DEMO_SLUG, defaults={"name": "ShikshaOS Demo School", "plan": DEMO_PLAN}
    )
    if tenant.plan != DEMO_PLAN or tenant.status != Tenant.Status.ACTIVE:
        raise ValidationError(_("The reserved slug is occupied by a different school."))
    with tenant_scope(tenant.pk):
        members = seed_members()
        set_actor(members["admin"].user)
        if not Employee.objects.filter(code="demo-teacher").exists():
            person = create_person({"first_name": "Demo", "last_name": "Teacher"})
            Employee.objects.create(
                person=person, code="demo-teacher", membership=members["teacher"]
            )
        if TenantSetting.objects.filter(key="demo-fixture", value=True, is_void=False).exists():
            return tenant
        today = timezone.localdate()
        year = create_year(
            name="EXAMPLE academic year",
            starts_on=today - timedelta(days=90),
            ends_on=today + timedelta(days=180),
            calendar="AD",
            active=True,
        )
        room = create_class(program="EXAMPLE", name="Grade 7", order=7, sections=["A", "B"])
        sections = list(room.sections.order_by("name"))
        subject = configure_subject(room.pk, "Mathematics", "demo-maths")
        guardian = create_person({"first_name": "Demo", "last_name": "Guardian"})
        students = []
        for number in range(1, 31):
            section = sections[0 if number <= 15 else 1]
            student = register_student(
                {"first_name": "Demo", "last_name": f"Student {number:02}"},
                year_id=year.pk,
                section_id=section.pk,
                number=f"DEMO-{number:03}",
            )
            if number == 1:
                student.account = members["student"].user
                student.save()
            if number <= 2:
                link_guardian(student.pk, guardian.pk, members["parent"].pk, primary=True)
            students.append(student)
        policy = configure_policy(
            code="demo-grading",
            name="EXAMPLE grading",
            bands=[{"minimum": 0, "maximum": 10000, "grade": "E", "points": 0}],
            score_mode="percentage",
            rank_method="dense",
            required_subjects=[],
            grace_basis_points=0,
            grace_subject_limit=0,
            require_component_pass=False,
        )
        for index, section in enumerate(sections):
            teacher = assign_teacher(
                member_id=members["teacher"].pk,
                year_id=year.pk,
                section_id=section.pk,
                subject_id=subject.pk,
            )
            configure_slot(teacher.pk, index, time(10), time(11))
            due = today + timedelta(days=7)
            Homework.objects.create(
                year=year,
                section=section,
                subject=subject,
                title="EXAMPLE practice",
                instructions="Add three pairs of whole numbers.",
                due_on=due,
            )
            configure_exam(
                year_id=year.pk,
                section_id=section.pk,
                policy_id=policy.pk,
                name="EXAMPLE mathematics quiz",
                term="EXAMPLE term",
                starts_on=due,
                ends_on=due,
                subjects=[
                    {
                        "subject_id": subject.pk,
                        "exam_date": due,
                        "starts_at": time(10),
                        "pass_basis_points": 0,
                        "components": [
                            {
                                "code": "example-quiz",
                                "name": "EXAMPLE quiz",
                                "full_marks": 100,
                                "pass_marks": 0,
                                "weight": 10000,
                            }
                        ],
                    }
                ],
                supplementary_id=None,
            )
        seed_fees(year.pk, room.pk, students, today)
        TenantSetting.objects.create(key="demo-fixture", value=True)
    return tenant
