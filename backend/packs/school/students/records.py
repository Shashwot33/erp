from typing import Any

from kernel.accounts.models import User
from kernel.audit.models import AuditEvent
from kernel.rbac.services import has_permission
from kernel.tenancy.models import FeatureFlag

from packs.school.portal.selectors import (
    current_enrollment,
    month_attendance,
    outstanding_balance,
    results_for,
)
from packs.school.students.models import StudentProfile


def student_record(user: User, student: StudentProfile) -> dict[str, Any]:
    disabled = set(
        FeatureFlag.objects.filter(is_void=False, enabled=False).values_list("code", flat=True)
    )
    enrollment = current_enrollment(student)
    history: list[dict[str, Any]] = []
    if has_permission(user, "audit.read"):
        history = [
            {"action": item.action, "at": item.created_at}
            for item in AuditEvent.objects.filter(
                object_type="school_students.studentprofile",
                object_id=student.pk,
                action__in=("create", "update", "void"),
            ).order_by("-created_at", "-pk")[:25]
        ]
    published = results_for(student)
    if not has_permission(user, "school.students.manage") and not (
        student.account_id == user.pk
        or student.guardians.filter(
            account=user,
            is_void=False,
            relation__is_void=False,
        ).exists()
    ):
        published = published.filter(enrollment=enrollment)
    return {
        "academic_year": enrollment.academic_year.name if enrollment else None,
        "section": enrollment.section.name if enrollment else None,
        "class_name": enrollment.section.classroom.name if enrollment else None,
        "attendance": month_attendance(enrollment) if "attendance" not in disabled else None,
        "fee_balance_paisa": str(outstanding_balance(student))
        if "fees" not in disabled and has_permission(user, "school.fees.read")
        else None,
        "results": [
            {
                "name": result.exam.name,
                "score_basis_points": result.score,
                "published_on": result.exam.published_on,
            }
            for result in published[:10]
        ]
        if "exams" not in disabled
        else [],
        "history": history,
    }
