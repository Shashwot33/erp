import logging
from datetime import timedelta
from uuid import UUID

from celery import shared_task
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.finance.credit_gateways import GatewayUnavailable

from packs.school.wallet.credit_payments import confirm_credit_checkout
from packs.school.wallet.models import WalletCreditCheckout

logger = logging.getLogger(__name__)


@shared_task  # type: ignore[untyped-decorator]
def check_credit_payments(tenant: str) -> None:
    key = UUID(tenant)
    with tenant_scope(key):
        due = list(
            WalletCreditCheckout.objects.filter(
                status="pending", next_check__lte=timezone.now(), is_void=False
            )
            .order_by("next_check", "pk")
            .values_list("pk", flat=True)[:25]
        )
    for checkout_id in due:
        with tenant_scope(key):
            try:
                confirm_credit_checkout(checkout_id, scheduled=True)
            except (GatewayUnavailable, ValidationError, IntegrityError):
                logger.warning("Credit checkout %s needs reconciliation", checkout_id)
                attempt = WalletCreditCheckout.objects.select_for_update().get(pk=checkout_id)
                if attempt.status == "pending":
                    attempt.next_check = timezone.now() + timedelta(minutes=5)
                    attempt.save()


@shared_task  # type: ignore[untyped-decorator]
def schedule_credit_payment_checks() -> None:
    for key in (
        Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True).iterator()
    ):
        check_credit_payments.delay(str(key))
