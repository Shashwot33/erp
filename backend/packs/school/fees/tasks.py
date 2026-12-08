from uuid import UUID

from celery import shared_task
from django.db import OperationalError
from django.utils import timezone
from kernel.i18n.calendars import convert_date
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant

from packs.school.fees import services


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True)  # type: ignore[untyped-decorator]
def generate_fee_run(tenant: str, run: str) -> int:
    with tenant_scope(UUID(tenant)):
        return services.generate_fees(UUID(run)).count


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True)  # type: ignore[untyped-decorator]
def process_monthly_billing(tenant: str, run: str) -> int:
    with tenant_scope(UUID(tenant)):
        return services.process_bs_monthly_billing(UUID(run)).count


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True)  # type: ignore[untyped-decorator]
def request_monthly_billing(tenant: str) -> str | None:
    with tenant_scope(UUID(tenant)):
        bs_today = convert_date(timezone.localdate().isoformat(), "AD").bs
        if not bs_today.endswith("-01"):
            return None
        period = bs_today[:7]
        run = services.request_bs_monthly_billing(
            period=period,
            due_days_after_issue=services.monthly_billing_due_days(),
            dry_run=False,
            key=f"automatic-{period}",
        )
        if run.status == "pending":
            process_monthly_billing.delay(tenant, str(run.pk))
        return str(run.pk)


@shared_task  # type: ignore[untyped-decorator]
def schedule_monthly_billing() -> None:
    tenants = Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True)
    for key in tenants.iterator():
        request_monthly_billing.delay(str(key))
