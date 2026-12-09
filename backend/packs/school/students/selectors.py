from django.db.models import Exists, OuterRef, Q, QuerySet
from kernel.accounts.models import User
from kernel.rbac.services import has_permission

from packs.school.academics.models import TeacherAssignment
from packs.school.students.models import Enrollment, StudentProfile


def visible_students(user: User) -> QuerySet[StudentProfile]:
    query = StudentProfile.objects.filter(is_void=False).select_related("person", "person__mailbox")
    if has_permission(user, "school.students.manage"):
        return query
    assignments = TeacherAssignment.objects.filter(
        teacher=user,
        section_id=OuterRef("section_id"),
        is_void=False,
        academic_year_id=OuterRef("academic_year_id"),
        academic_year__active=True,
    )
    taught = (
        Enrollment.objects.filter(is_void=False).filter(Exists(assignments)).values("student_id")
    )
    return query.filter(
        Q(account=user) | Q(guardians__account=user, guardians__is_void=False) | Q(pk__in=taught)
    ).distinct()


def student_list(
    user: User, *, term: str = "", status: str = "", section: str = ""
) -> QuerySet[StudentProfile]:
    query = visible_students(user)
    if term:
        query = query.filter(
            Q(number__icontains=term)
            | Q(person__first_name__icontains=term)
            | Q(person__last_name__icontains=term)
        )
    if status:
        query = query.filter(status=status)
    if section:
        query = query.filter(enrollments__section_id=section, enrollments__is_void=False)
    return query.distinct().order_by("person__last_name", "person__first_name", "id")
