from django.db.models import BooleanField, Exists, F, OuterRef, Q, QuerySet, Subquery, Value
from django.utils import timezone
from kernel.accounts.models import User
from kernel.tenancy.models import FeatureFlag

from packs.school.academics.models import TeacherAssignment
from packs.school.homework.models import Homework, Submission
from packs.school.students.models import Enrollment, StudentProfile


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
        paper_received_on=Subquery(submission.values("paper_received_on")[:1]),
        marks=Subquery(submission.values("marks")[:1]),
        max_marks=Subquery(submission.values("max_marks")[:1]),
        feedback=Subquery(submission.values("feedback")[:1]),
        reviewed_at=Subquery(submission.values("reviewed_at")[:1]),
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


def eligible_students(homework: Homework) -> QuerySet[StudentProfile]:
    enrolled = Enrollment.objects.filter(
        student_id=OuterRef("pk"),
        academic_year_id=homework.year_id,
        academic_year__active=True,
        academic_year__is_void=False,
        section_id=homework.section_id,
        section__is_void=False,
        is_void=False,
    )
    return StudentProfile.objects.filter(
        Exists(enrolled), is_void=False, status=StudentProfile.Status.ACTIVE
    )


def waiting_for_submission(homework: Homework) -> QuerySet[StudentProfile]:
    submitted = Submission.objects.filter(
        homework=homework, student_id=OuterRef("pk"), is_void=False
    )
    return (
        eligible_students(homework)
        .filter(~Exists(submitted))
        .select_related("person")
        .order_by("number", "pk")
    )
