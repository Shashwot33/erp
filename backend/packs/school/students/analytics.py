from django.db.models import Count
from django.db.models.functions import TruncMonth
from kernel.tenancy.models import FeatureFlag

from packs.school.attendance.models import AttendanceRecord
from packs.school.homework.models import Submission
from packs.school.portal.selectors import current_enrollment, homework_for, results_for
from packs.school.students.models import StudentProfile


def enabled() -> bool:
    return FeatureFlag.objects.filter(
        code="school-student-analytics", enabled=True, is_void=False
    ).exists()


def student_progress(student: StudentProfile) -> dict[str, object]:
    enrollment = current_enrollment(student)
    if enrollment is None:
        return {"attendance": [], "results": [], "homework_assigned": 0, "homework_submitted": 0}
    marks = (
        AttendanceRecord.objects.filter(enrollment=enrollment, period="", is_void=False)
        .annotate(month=TruncMonth("day"))
        .values("month", "status")
        .annotate(total=Count("pk"))
        .order_by("month", "status")
    )
    exams = results_for(student).filter(enrollment=enrollment).order_by("exam__published_on", "pk")
    assignments = homework_for(enrollment).order_by()
    submitted = Submission.objects.filter(
        student=student, homework__in=assignments.values("pk"), is_void=False
    ).count()
    return {
        "attendance": list(marks),
        "results": [
            {
                "id": row.pk,
                "name": row.exam.name,
                "published_on": row.exam.published_on,
                "score_basis_points": row.score,
            }
            for row in exams
        ],
        "homework_assigned": assignments.count(),
        "homework_submitted": submitted,
    }
