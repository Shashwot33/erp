from collections.abc import Mapping

from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone
from kernel.people.models import Person, PersonContact
from shared.hr.models import AttendanceLog, Contract, Employee, Payslip, StaffQualification

from packs.school.academics.models import TeacherAssignment
from packs.school.students.models import DirectoryLink, GuardianLink, StudentProfile


def people(kind: str, search: str) -> QuerySet[Person]:
    contacts = PersonContact.objects.filter(is_void=False).order_by("pk")
    staff = Employee.objects.filter(person_id=OuterRef("pk"), is_void=False)
    guardians = GuardianLink.objects.filter(
        relation__person_id=OuterRef("pk"),
        relation__is_void=False,
        student__is_void=False,
        is_void=False,
    )
    students = StudentProfile.objects.filter(person_id=OuterRef("pk"), is_void=False)
    match = {"staff": staff, "guardian": guardians, "student": students}[kind]
    rows = Person.objects.filter(is_void=False).filter(Exists(match))
    if search:
        rows = rows.filter(
            Q(code__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(first_name_ne__icontains=search)
            | Q(last_name_ne__icontains=search)
            | Exists(
                contacts.filter(person_id=OuterRef("pk")).filter(
                    Q(phone__icontains=search) | Q(email__icontains=search)
                )
            )
        )
    return rows.order_by("last_name", "first_name", "pk")


def detail(person: Person, kind: str) -> dict[str, object]:
    data: dict[str, object] = {
        "id": person.pk,
        "code": person.code,
        "first_name": person.first_name,
        "last_name": person.last_name,
        "links": directory_links(person, kind),
        "contacts": [
            {"phone": item.phone, "email": item.email}
            for item in person.contacts.filter(is_void=False).order_by("pk")
        ],
    }
    if kind == "guardian":
        children = (
            GuardianLink.objects.filter(
                relation__person=person,
                relation__is_void=False,
                student__is_void=False,
                is_void=False,
            )
            .values(
                "student_id",
                "student__number",
                "student__person__first_name",
                "student__person__last_name",
            )
            .distinct()
            .order_by("student__number")
        )
        data["children"] = [
            {
                "id": row["student_id"],
                "number": row["student__number"],
                "first_name": row["student__person__first_name"],
                "last_name": row["student__person__last_name"],
            }
            for row in children
        ]
    elif kind == "staff":
        members = Employee.objects.filter(
            person=person,
            is_void=False,
            membership__is_void=False,
            membership__user__is_active=True,
        ).values("membership__user_id")
        data["staff_account_linked"] = members.exists()
        assignments = TeacherAssignment.objects.filter(
            teacher_id__in=members,
            is_void=False,
            academic_year__is_void=False,
            section__is_void=False,
            section__classroom__is_void=False,
            subject__is_void=False,
        ).order_by(
            "-academic_year__starts_on",
            "section__classroom__name",
            "section__name",
            "subject__name",
            "pk",
        )
        data["teaching_assignments"] = [
            {
                "id": item.pk,
                "year": item.academic_year.name,
                "classroom": item.section.classroom.name,
                "section": item.section.name,
                "subject": item.subject.name,
            }
            for item in assignments.select_related("academic_year", "section__classroom", "subject")
        ]
        data["qualifications"] = list(
            StaffQualification.objects.filter(
                employee__person=person, employee__is_void=False, is_void=False
            )
            .order_by("-awarded_on", "title", "pk")
            .values("id", "title", "institution", "awarded_on")
        )
        today = timezone.localdate()
        contract = (
            Contract.objects.filter(
                employee__person=person,
                employee__is_void=False,
                is_void=False,
                starts_on__lte=today,
            )
            .filter(Q(ends_on__isnull=True) | Q(ends_on__gte=today))
            .order_by("-starts_on", "pk")
            .first()
        )
        if contract:
            data["contract"] = {
                "title": contract.title,
                "starts_on": contract.starts_on,
                "ends_on": contract.ends_on,
            }
    return data


def staff_attendance(person: Person) -> list[Mapping[str, object]]:
    return list(
        AttendanceLog.objects.filter(
            employee__person=person, employee__is_void=False, is_void=False
        )
        .order_by("-recorded_at", "pk")
        .values("id", "recorded_at", "direction")[:20]
    )


def staff_payroll(person: Person) -> Mapping[str, object] | None:
    return (
        Payslip.objects.filter(
            employee__person=person,
            employee__is_void=False,
            is_void=False,
            status=Payslip.Status.LOCKED,
        )
        .order_by("-month", "pk")
        .values("month", "gross", "deductions", "net")
        .first()
    )


def without_secondaries(rows: QuerySet[Person], kind: str) -> QuerySet[Person]:
    links = DirectoryLink.objects.filter(
        kind=kind,
        source_id=OuterRef("pk"),
        is_void=False,
        primary_id__in=people(kind, "").values("pk"),
    )
    return rows.filter(~Exists(links))


def directory_links(person: Person, kind: str) -> list[dict[str, object]]:
    links = (
        DirectoryLink.objects.filter(kind=kind, is_void=False)
        .filter(Q(primary=person) | Q(source=person))
        .select_related("source", "primary")
        .order_by("pk")
    )
    return [
        {
            "id": link.pk,
            "primary_id": link.primary_id,
            "source_id": link.source_id,
            "primary_code": link.primary.code,
            "source_code": link.source.code,
        }
        for link in links
    ]
