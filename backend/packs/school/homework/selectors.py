from django.db.models import BooleanField, Exists, F, OuterRef, Q, QuerySet, Subquery, Value
from django.utils import timezone
from kernel.accounts.models import User
from kernel.tenancy.models import FeatureFlag

from packs.school.academics.models import TeacherAssignment
from packs.school.homework.models import Homework, Submission
from packs.school.students.models import StudentProfile


def submission_files_enabled() -> bool:
    return FeatureFlag.objects.filter(
        code="school-homework-submission-files", enabled=True, is_void=False
    ).exists()


def with_submission(
    rows: QuerySet[Homework], student: StudentProfile, *, is_student: bool
) -> QuerySet[Homework]:
    submission = Submission.objects.filter(
        homework_id=OuterRef("pk"), student=student, is_void=False
    )
    return rows.annotate(
        submitted_at=Subquery(submission.values("created_at")[:1]),
        submitted_late=Subquery(submission.values("late")[:1]),
        can_submit=(
            ~Exists(submission) & (Q(allow_late=True) | Q(due_on__gte=timezone.localdate()))
        )
        if is_student
        else Value(False),
    ).annotate(
        can_submit_file=F("can_submit")
        if is_student and submission_files_enabled()
        else Value(False, output_field=BooleanField())
    )


def assigned_homework(user: User) -> QuerySet[Homework]:
    matching = TeacherAssignment.objects.filter(
        teacher=user,
        academic_year_id=OuterRef("year_id"),
        section_id=OuterRef("section_id"),
        subject_id=OuterRef("subject_id"),
        is_void=False,
    )
    return Homework.objects.filter(is_void=False).filter(Exists(matching))


def submissions_for(homework: Homework) -> QuerySet[Submission]:
    return (
        Submission.objects.filter(homework=homework, is_void=False)
        .select_related("student__person", "attachment")
        .order_by("created_at", "pk")
    )
