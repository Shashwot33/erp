from uuid import UUID

from django.db.models import Q
from django.utils import timezone

from kernel.events.catalogue import EventKind
from kernel.events.models import OutboxEvent


def pending_event_ids(limit: int = 100) -> list[UUID]:
    return list(
        OutboxEvent.objects.filter(delivered_at__isnull=True, is_void=False)
        .filter(Q(retry_after__isnull=True) | Q(retry_after__lte=timezone.now()))
        .order_by("created_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )


def event_delivery_status(kind: EventKind, aggregate_ids: list[UUID]) -> str | None:
    event = (
        OutboxEvent.objects.filter(kind=kind.value, aggregate_id__in=aggregate_ids, is_void=False)
        .values_list("delivered_at", "retry_after")
        .first()
    )
    if event is None:
        return None
    delivered, retry = event
    if delivered is not None:
        return "processed"
    return "retrying" if retry is not None else "pending"
