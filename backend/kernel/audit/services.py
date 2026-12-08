from typing import Any
from uuid import UUID

from kernel.audit.models import AuditEvent
from kernel.tenancy.context import scope


def record(
    action: str,
    object_type: str,
    object_id: UUID | None = None,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    active = scope.get()
    if active is None:
        return
    AuditEvent.objects.create(
        action=action,
        object_type=object_type,
        object_id=object_id,
        before=before or {},
        after=after or {},
        ip=active.ip,
        user_agent=active.user_agent,
    )
