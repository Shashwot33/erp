from uuid import UUID

from celery import shared_task
from django.db import OperationalError
from kernel.tenancy.context import tenant_scope

from packs.school.fees.services import generate_fees


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True)  # type: ignore[untyped-decorator]
def generate_fee_run(tenant: str, run: str) -> int:
    with tenant_scope(UUID(tenant)):
        return generate_fees(UUID(run)).count
