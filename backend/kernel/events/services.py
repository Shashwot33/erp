import logging
from collections.abc import Callable, Mapping
from datetime import timedelta
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from kernel.events.catalogue import EventKind, EventMessage
from kernel.events.models import OutboxEvent

logger = logging.getLogger(__name__)
EventHandler = Callable[[EventMessage], None]


def publish(kind: EventKind, aggregate_id: UUID) -> OutboxEvent:
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Outbox events must be published within a transaction.")
    event, _ = OutboxEvent.objects.get_or_create(kind=kind.value, aggregate_id=aggregate_id)
    return event


@transaction.atomic
def deliver(event_id: UUID, handlers: Mapping[tuple[str, int], EventHandler]) -> bool:
    event = (
        OutboxEvent.objects.select_for_update(skip_locked=True)
        .filter(pk=event_id, delivered_at__isnull=True, is_void=False)
        .first()
    )
    if event is None or (event.retry_after and event.retry_after > timezone.now()):
        return False

    try:
        with transaction.atomic():
            handlers[event.kind, event.schema_version](EventMessage(event.pk, event.aggregate_id))
    except Exception:
        logger.exception(
            "Outbox delivery failed for %s (%s v%s)", event.pk, event.kind, event.schema_version
        )
        event.retry_after = timezone.now() + timedelta(minutes=5)
        event.save()
        return False

    event.delivered_at = timezone.now()
    event.retry_after = None
    event.save()
    return True
