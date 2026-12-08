from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID

from django.db import connection, transaction


@dataclass
class RequestScope:
    tenant_id: UUID
    actor_id: UUID | None = None
    ip: str | None = None
    user_agent: str = ""


scope: ContextVar[RequestScope | None] = ContextVar("tenant_scope", default=None)


def tenant_id() -> UUID | None:
    active = scope.get()
    return active.tenant_id if active else None


@contextmanager
def tenant_scope(
    key: UUID, *, ip: str | None = None, user_agent: str = ""
) -> Iterator[RequestScope]:
    active = RequestScope(key, ip=ip, user_agent=user_agent[:512])
    token = scope.set(active)
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_setting('sansar.tenant_id', true)")
                previous = cursor.fetchone()
                cursor.execute("SELECT set_config('sansar.tenant_id', %s, true)", [str(key)])
            try:
                yield active
            finally:
                if not connection.needs_rollback:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "SELECT set_config('sansar.tenant_id', %s, true)",
                            [(previous[0] or "") if previous else ""],
                        )
    finally:
        scope.reset(token)
