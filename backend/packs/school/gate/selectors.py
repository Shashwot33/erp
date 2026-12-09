from datetime import datetime
from uuid import UUID

from django.db.models import Min, QuerySet
from kernel.accounts.models import User
from kernel.tenancy.models import FeatureFlag

from packs.school.gate.models import GateScan
from packs.school.students.models import GuardianLink


def gate_arrival(scan_id: UUID) -> tuple[UUID, datetime] | None:
    return (
        GateScan.objects.filter(pk=scan_id, direction=GateScan.Direction.IN, is_void=False)
        .values_list("student_id", "created_at")
        .first()
    )


def first_arrivals(
    start: datetime, end: datetime, now: datetime, student_id: UUID | None
) -> dict[UUID, datetime]:
    scans = GateScan.objects.filter(
        direction=GateScan.Direction.IN,
        created_at__gte=start,
        created_at__lt=end,
        created_at__lte=now,
        is_void=False,
    )
    if student_id is not None:
        scans = scans.filter(student_id=student_id)
    return dict(
        scans.values("student_id")
        .annotate(first=Min("created_at"))
        .values_list("student_id", "first")
    )


def enabled(code: str) -> bool:
    return FeatureFlag.objects.filter(code=code, enabled=True, is_void=False).exists()


def primary_guardians(actor: User, student_id: UUID) -> QuerySet[GuardianLink]:
    return GuardianLink.objects.filter(
        student_id=student_id,
        account=actor,
        is_primary=True,
        is_void=False,
        relation__is_void=False,
        relation__person__is_void=False,
    )
