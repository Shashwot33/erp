from uuid import UUID

from celery import shared_task
from kernel.tenancy.context import tenant_scope

from shared.notify.services import deliver


@shared_task(bind=True, max_retries=6)  # type: ignore[untyped-decorator]
def deliver_message(self: object, tenant: str, message: str) -> None:
    with tenant_scope(UUID(tenant)):
        done = deliver(UUID(message))
    if not done:
        raise self.retry(countdown=min(900, 30 * 2**self.request.retries))  # type: ignore[attr-defined]
