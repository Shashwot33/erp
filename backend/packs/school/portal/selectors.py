from datetime import datetime, time
from typing import Any
from uuid import UUID

from django.db.models import Count, Q, QuerySet
from django.utils import timezone
from kernel.accounts.models import Membership, User
from shared.finance.models import Payment
from shared.finance.services import invoice_paid

from packs.school.academics.models import TeacherAssignment
from packs.school.attendance.models import AttendanceRecord
from packs.school.exams.models import ExamSubject, Result
from packs.school.fees.selectors import due_bills
from packs.school.gate.selectors import enabled as gate_feature_enabled
from packs.school.gate.selectors import first_arrivals
from packs.school.homework.models import Homework
from packs.school.notices.models import Notice
from packs.school.portal.models import Thread
from packs.school.students.models import Enrollment, StudentProfile


def children(user: User) -> QuerySet[StudentProfile]:
    return (
        StudentProfile.objects.filter(is_void=False)
        .filter(
            Q(account=user)
            | Q(
                guardians__account=user,
                guardians__is_void=False,
                guardians__relation__is_void=False,
            )
        )
        .select_related("person")
        .distinct()
        .order_by("person__first_name", "id")
    )


def child(user: User, key: UUID) -> StudentProfile:
    return children(user).get(pk=key)


def current_enrollment(student: StudentProfile) -> Enrollment | None:
    return (
        Enrollment.objects.filter(
            student=student,
            is_void=False,
            academic_year__active=True,
        )
        .select_related("academic_year", "section__classroom")
        .first()
    )


def notices_for(enrollment: Enrollment) -> QuerySet[Notice]:
    return Notice.objects.filter(
        Q(section_id=enrollment.section_id) | Q(section__isnull=True),
        year_id=enrollment.academic_year_id,
        published_on__lte=timezone.localdate(),
        is_void=False,
    ).order_by("-published_on", "-created_at", "id")


def homework_for(enrollment: Enrollment) -> QuerySet[Homework]:
    return (
        Homework.objects.filter(
            section_id=enrollment.section_id,
            year_id=enrollment.academic_year_id,
            is_void=False,
        )
        .select_related("subject")
        .order_by("due_on", "id")
    )


def payments_for(student: StudentProfile) -> QuerySet[Payment]:
    return (
        Payment.objects.filter(customer_id=student.person_id, is_void=False)
        .select_related("method")
        .order_by("-date", "-created_at")
    )


def results_for(student: StudentProfile) -> QuerySet[Result]:
    return (
        Result.objects.filter(
            enrollment__student=student,
            enrollment__is_void=False,
            is_void=False,
            exam__is_void=False,
            exam__published_on__lte=timezone.localdate(),
        )
        .select_related("exam", "rank")
        .order_by("-exam__published_on", "id")
    )


def teachers_for(student: StudentProfile) -> QuerySet[Membership]:
    enrollment = current_enrollment(student)
    if not enrollment:
        return Membership.objects.none()
    assignments = TeacherAssignment.objects.filter(
        section_id=enrollment.section_id,
        academic_year_id=enrollment.academic_year_id,
        is_void=False,
    ).values("teacher_id")
    return Membership.objects.filter(user_id__in=assignments, is_void=False).order_by(
        "display_name"
    )


def threads_for(user: User) -> QuerySet[Thread]:
    guardian = Q(guardian=user, student_id__in=children(user).values("pk"))
    assigned = TeacherAssignment.objects.filter(
        teacher=user, is_void=False, academic_year__active=True
    )
    enrolled = Enrollment.objects.filter(
        section_id__in=assigned.values("section_id"), academic_year__active=True, is_void=False
    ).values("student_id")
    teacher = Q(teacher=user, student_id__in=enrolled)
    return (
        Thread.objects.filter(guardian | teacher, is_void=False)
        .select_related("student__person")
        .order_by("-updated_at")
    )


def outstanding_balance(student: StudentProfile) -> int:
    return sum(bill.invoice.total - invoice_paid(bill.invoice) for bill in due_bills(student.pk))


def month_attendance(enrollment: Enrollment | None) -> dict[str, int]:
    if enrollment is None:
        return {}
    today = timezone.localdate()
    return {
        row["status"]: row["total"]
        for row in AttendanceRecord.objects.filter(
            enrollment=enrollment,
            day__year=today.year,
            day__month=today.month,
            period="",
            is_void=False,
        )
        .values("status")
        .annotate(total=Count("pk"))
    }


def dashboard(student: StudentProfile) -> dict[str, Any]:
    enrollment = current_enrollment(student)
    today = timezone.localdate()
    due = outstanding_balance(student)
    counts = month_attendance(enrollment)
    notices: list[dict[str, Any]] = []
    exams: list[dict[str, Any]] = []
    attendance_today = None
    homework_due = 0
    if enrollment:
        attendance_today = (
            AttendanceRecord.objects.filter(
                enrollment=enrollment, day=today, period="", is_void=False
            )
            .values_list("status", flat=True)
            .first()
        )
        homework_due = homework_for(enrollment).filter(due_on=today).count()
        notices = [
            dict(row)
            for row in notices_for(enrollment).values("id", "title", "body", "published_on")[:5]
        ]
        exams = [
            dict(row)
            for row in ExamSubject.objects.filter(
                exam__section_id=enrollment.section_id,
                exam__term__academic_year_id=enrollment.academic_year_id,
                exam_date__gte=today,
                exam__is_void=False,
                is_void=False,
            )
            .order_by("exam_date", "starts_at")
            .values("subject__name", "exam_date", "starts_at")[:8]
        ]
    now = timezone.now()
    start = timezone.make_aware(datetime.combine(today, time.min))
    arrival = (
        first_arrivals(start, now, now, student.pk).get(student.pk)
        if gate_feature_enabled("school-gate-attendance")
        else None
    )
    return {
        "balance": due,
        "attendance": counts,
        "notices": notices,
        "exams": exams,
        "enrollment_id": enrollment.pk if enrollment else None,
        "today": {"attendance": attendance_today, "arrival": arrival, "homework_due": homework_due},
    }
