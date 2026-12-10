from uuid import UUID

from django.db.models import QuerySet
from kernel.accounts.models import User
from kernel.rbac.services import has_permission
from kernel.tenancy.models import FeatureFlag

from packs.school.students.models import StudentProfile
from packs.school.transport.models import Bus, Rider, RiderProposal, Trip


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="school-transport", enabled=True, is_void=False).exists()


def pending_proposal(student_id: UUID) -> dict[str, str] | None:
    if not enabled() or Rider.objects.filter(student_id=student_id, is_void=False).exists():
        return None
    proposal = (
        RiderProposal.objects.filter(student_id=student_id, is_void=False, bus__is_void=False)
        .values_list("bus__name", "stop")
        .first()
    )
    return {"bus": proposal[0], "stop": proposal[1]} if proposal else None


def operational_buses(actor: User) -> QuerySet[Bus]:
    rows = Bus.objects.filter(is_void=False)
    if not has_permission(actor, "school.transport.manage"):
        rows = rows.filter(operator__user=actor, operator__is_void=False)
    return rows


def rider_for(student: StudentProfile) -> Rider | None:
    return (
        Rider.objects.filter(student=student, is_void=False, bus__is_void=False)
        .select_related("bus")
        .first()
    )


def active_trip(bus: Bus) -> QuerySet[Trip]:
    return Trip.objects.filter(bus=bus, ended_at__isnull=True, is_void=False)
