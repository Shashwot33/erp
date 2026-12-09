from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone
from kernel.people.models import Person, PersonContact
from shared.hr.models import Contract, Employee

from packs.school.students.models import GuardianLink, StudentProfile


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
