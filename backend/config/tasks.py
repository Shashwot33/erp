from uuid import UUID

from celery import shared_task
from kernel.events.catalogue import EventKind
from kernel.events.selectors import pending_event_ids
from kernel.events.services import deliver
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.attendance.gate_import import project_gate_scan
from packs.school.students.onboarding import project_admitted_student

OUTBOX_HANDLERS = {
    (EventKind.GATE_SCANNED.value, 1): project_gate_scan,
    (EventKind.STUDENT_ADMITTED.value, 1): project_admitted_student,
}


@shared_task  # type: ignore[untyped-decorator]
def drain_outbox(tenant: str) -> int:
    key = UUID(tenant)
    with tenant_scope(key):
        event_ids = pending_event_ids()
    delivered = 0
    for event_id in event_ids:
        with tenant_scope(key):
            delivered += int(deliver(event_id, OUTBOX_HANDLERS))
    return delivered


@shared_task  # type: ignore[untyped-decorator]
def schedule_outbox() -> None:
    tenants = Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True)
    for key in tenants.iterator():
        drain_outbox.delay(str(key))


@shared_task  # type: ignore[untyped-decorator]
def ping() -> str:
    return "pong"
