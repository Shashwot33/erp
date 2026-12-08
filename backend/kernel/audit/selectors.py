from datetime import datetime
from uuid import UUID

from django.db.models import QuerySet

from kernel.audit.models import AuditEvent


def events(
    *,
    action: str | None = None,
    object_type: str | None = None,
    object_id: UUID | None = None,
    actor: UUID | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> QuerySet[AuditEvent]:
    query = AuditEvent.objects.order_by("-created_at", "-id")
    if action:
        query = query.filter(action=action)
    if object_type:
        query = query.filter(object_type=object_type)
    if object_id:
        query = query.filter(object_id=object_id)
    if actor:
        query = query.filter(created_by_id=actor)
    if since:
        query = query.filter(created_at__gte=since)
    if until:
        query = query.filter(created_at__lte=until)
    return query
