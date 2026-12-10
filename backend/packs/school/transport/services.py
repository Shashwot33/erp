from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from kernel.people.selectors import address_wards, normalized_name
from kernel.tenancy.models import TenantSetting

from packs.school.students.models import StudentProfile
from packs.school.transport.models import Bus, Rider, RiderProposal, Trip
from packs.school.transport.selectors import active_trip, enabled, operational_buses

PROPOSAL_SETTINGS = "school-transport-admission-stops"


@transaction.atomic
def propose_admission_rider(student_id: UUID, person_id: UUID) -> None:
    if not enabled():
        return
    StudentProfile.objects.select_for_update().get(
        pk=student_id, is_void=False, person_id=person_id
    )
    if Rider.objects.filter(student_id=student_id, is_void=False).exists():
        return
    routes = (
        TenantSetting.objects.filter(key=PROPOSAL_SETTINGS, is_void=False)
        .values_list("value", flat=True)
        .first()
    )
    if not isinstance(routes, list):
        return
    wards = {
        (district, normalized_name(palika), ward)
        for district, palika, ward in address_wards(person_id)
    }
    matches = set()
    for route in routes:
        if not isinstance(route, dict):
            continue
        district, palika, ward = (
            route.get("district_id"),
            route.get("municipality"),
            route.get("ward"),
        )
        bus_code, stop = route.get("bus_code"), route.get("stop")
        if (
            type(district) is int
            and isinstance(palika, str)
            and type(ward) is int
            and isinstance(bus_code, str)
            and isinstance(stop, str)
            and 0 < len(stop.strip()) <= 120
            and (district, normalized_name(palika), ward) in wards
        ):
            matches.add((bus_code, stop.strip()))
    if len(matches) == 1:
        code, stop = matches.pop()
        bus = Bus.objects.filter(code=code, is_void=False).first()
        if bus is not None:
            RiderProposal.objects.get_or_create(
                student_id=student_id, defaults={"bus": bus, "stop": stop}
            )


@transaction.atomic
def register_bus(code: str, name: str, operator_id: UUID) -> Bus:
    operator = Membership.objects.get(pk=operator_id, is_void=False, user__is_active=True)
    bus, created = Bus.objects.get_or_create(
        code=code, defaults={"name": name, "operator": operator}
    )
    if not created and (bus.is_void or bus.name != name or bus.operator_id != operator.pk):
        raise ValidationError(_("This bus code is already in use."))
    return bus


@transaction.atomic
def assign_rider(bus_id: UUID, student_id: UUID, stop: str) -> Rider:
    student = StudentProfile.objects.select_for_update().get(
        pk=student_id, is_void=False, status=StudentProfile.Status.ACTIVE
    )
    bus = Bus.objects.get(pk=bus_id, is_void=False)
    rider, created = Rider.objects.get_or_create(
        student=student, defaults={"bus": bus, "stop": stop}
    )
    if rider.is_void:
        raise ValidationError(_("This rider assignment has been closed."))
    if not created and (rider.bus_id != bus.pk or rider.stop != stop):
        rider.bus = bus
        rider.stop = stop
        rider.save()
    return rider


@transaction.atomic
def start_trip(actor: User, bus_id: UUID) -> Trip:
    bus = operational_buses(actor).select_for_update(of=("self",)).get(pk=bus_id)
    trip = active_trip(bus).first()
    if trip is None:
        trip = Trip.objects.create(bus=bus, started_at=timezone.now())
    return trip


@transaction.atomic
def finish_trip(actor: User, trip_id: UUID) -> None:
    trip = Trip.objects.select_for_update().get(
        pk=trip_id, bus_id__in=operational_buses(actor).values("pk"), is_void=False
    )
    if trip.ended_at is None:
        trip.ended_at = timezone.now()
        trip.latitude = None
        trip.longitude = None
        trip.seen_at = None
        trip.save()


@transaction.atomic
def report_position(
    actor: User, trip_id: UUID, *, latitude: Decimal, longitude: Decimal, captured_at: datetime
) -> Trip:
    trip = Trip.objects.select_for_update().get(
        pk=trip_id,
        bus_id__in=operational_buses(actor).values("pk"),
        ended_at__isnull=True,
        is_void=False,
    )
    if trip.seen_at == captured_at and trip.latitude == latitude and trip.longitude == longitude:
        return trip
    if (
        captured_at < trip.started_at
        or captured_at > timezone.now() + timedelta(seconds=30)
        or (trip.seen_at is not None and captured_at <= trip.seen_at)
    ):
        raise ValidationError(_("Send a newer position captured during this trip."))
    trip.latitude = latitude
    trip.longitude = longitude
    trip.seen_at = captured_at
    trip.save()
    return trip
