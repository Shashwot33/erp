from uuid import UUID

from django.db.models import Q
from django.utils import timezone

from kernel.events.models import OutboxEvent


def pending_event_ids(limit: int = 100) -> list[UUID]:
    return list(
        OutboxEvent.objects.filter(delivered_at__isnull=True, is_void=False)
        .filter(Q(retry_after__isnull=True) | Q(retry_after__lte=timezone.now()))
        .order_by("created_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
