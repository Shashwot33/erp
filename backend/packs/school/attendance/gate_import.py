from datetime import datetime, time, timedelta
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from kernel.events.catalogue import EventMessage
from kernel.tenancy.models import FeatureFlag, TenantSetting

from packs.school.attendance.models import AttendanceRecord, StudentLeave
from packs.school.gate.selectors import first_arrivals, gate_arrival
from packs.school.students.models import Enrollment, StudentProfile

SETTING = "school-gate-attendance"


@transaction.atomic
def import_gate_arrivals(now: datetime, *, student_id: UUID | None = None) -> int:
    if not FeatureFlag.objects.filter(code=SETTING, enabled=True, is_void=False).exists():
        return 0
    policy = TenantSetting.objects.filter(key=SETTING, is_void=False).first()
    if policy is None or not isinstance(policy.value, dict):
        return 0
    value = policy.value.get("cutoff")
    if not isinstance(value, str):
        return 0
    try:
        cutoff = time.fromisoformat(value)
    except ValueError:
        return 0
    if cutoff.tzinfo is not None:
        return 0
    tz = timezone.get_default_timezone()
    day = timezone.localtime(now, tz).date()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min), tz)
    arrivals = first_arrivals(start, end, now, student_id)
    enrollments = (
        Enrollment.objects.select_for_update(of=("self",))
        .filter(
            student_id__in=arrivals,
            academic_year__active=True,
            academic_year__is_void=False,
            academic_year__starts_on__lte=day,
            academic_year__ends_on__gte=day,
            student__status=StudentProfile.Status.ACTIVE,
            student__is_void=False,
            is_void=False,
        )
        .order_by("pk")
    )
    excused = set(
        StudentLeave.objects.filter(
            enrollment__in=[row.pk for row in enrollments],
            starts_on__lte=day,
            ends_on__gte=day,
            is_void=False,
            approval__is_void=False,
            approval__status="approved",
        ).values_list("enrollment_id", flat=True)
    )
    count = 0
    for enrollment in enrollments:
        if enrollment.pk in excused:
            continue
        seen = timezone.localtime(arrivals[enrollment.student_id], tz).time()
        result = AttendanceRecord.Status.PRESENT if seen <= cutoff else AttendanceRecord.Status.LATE
        _, created = AttendanceRecord.objects.get_or_create(
            enrollment=enrollment,
            day=day,
            period="",
            is_void=False,
            defaults={"status": result, "source": "gate"},
        )
        count += int(created)
    return count


def project_gate_scan(event: EventMessage) -> None:
    arrival = gate_arrival(event.aggregate_id)
    if arrival is not None:
        student_id, scanned_at = arrival
        import_gate_arrivals(scanned_at, student_id=student_id)
