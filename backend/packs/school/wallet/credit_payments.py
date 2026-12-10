from datetime import timedelta
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import FeatureFlag, Tenant
from shared.finance.credit_gateways import (
    CreditGateway,
    EsewaCreditGateway,
    GatewayUnavailable,
    KhaltiCreditGateway,
)
from shared.finance.models import Account, Invoice, PaymentMethod
from shared.finance.services import Allocation, invoice_paid, record_payment

from packs.school.wallet.models import WalletCreditBill, WalletCreditCheckout

PROVIDERS = ("esewa", "khalti")
FEATURE = "school-wallet-credit-online"


def provider_for(provider: str) -> tuple[CreditGateway, str, UUID]:
    key = tenant_id()
    if key is None:
        raise GatewayUnavailable
    tenant = Tenant.objects.get(pk=key)
    tenant_config = settings.WALLET_CREDIT_GATEWAYS.get(tenant.slug, {})
    spec = tenant_config.get(provider, {})
    origin = tenant_config.get("origin", "")
    secret = spec.get("secret", "")
    parsed = urlsplit(origin)
    if (
        provider not in PROVIDERS
        or parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or not secret
        or spec.get("mode") not in ("sandbox", "live")
    ):
        raise GatewayUnavailable
    try:
        method_id = UUID(spec.get("method_id", ""))
    except (ValueError, TypeError) as exc:
        raise GatewayUnavailable from exc
    sandbox = spec["mode"] == "sandbox"
    if sandbox and not settings.DEBUG:
        raise GatewayUnavailable
    origin = origin.rstrip("/")
    if provider == "khalti":
        return KhaltiCreditGateway(secret, origin, sandbox), origin, method_id
    product = spec.get("product_code", "")
    if not product:
        raise GatewayUnavailable
    return EsewaCreditGateway(product, secret, sandbox), origin, method_id


def gateway_enabled() -> bool:
    return FeatureFlag.objects.filter(code=FEATURE, enabled=True, is_void=False).exists()


def payment_method(provider: str, method_id: UUID) -> PaymentMethod:
    method = PaymentMethod.objects.filter(
        pk=method_id,
        kind=provider,
        asset_account__kind=Account.Kind.ASSET,
        asset_account__is_void=False,
        is_void=False,
    ).first()
    if method is None:
        raise GatewayUnavailable
    return method


def available_providers() -> list[str]:
    if not gateway_enabled():
        return []
    result = []
    for provider in PROVIDERS:
        try:
            _, _, method_id = provider_for(provider)
            payment_method(provider, method_id)
        except GatewayUnavailable:
            continue
        result.append(provider)
    return result


@transaction.atomic
def start_credit_checkout(bill: WalletCreditBill, provider: str) -> WalletCreditCheckout:
    if not gateway_enabled():
        raise ValidationError(_("Online wallet invoice payments are disabled."))
    invoice = Invoice.objects.select_for_update().get(pk=bill.invoice_id, is_void=False)
    prior = WalletCreditCheckout.objects.filter(bill=bill, status="pending", is_void=False).first()
    if prior is not None:
        if prior.provider != provider:
            raise ValidationError(
                _("Wait for the current payment attempt to finish before switching providers.")
            )
        return prior
    amount = invoice.total - invoice_paid(invoice)
    if amount <= 0 or invoice.status not in (Invoice.Status.ISSUED, Invoice.Status.PARTIAL):
        raise ValidationError(_("This invoice has no balance due."))
    adapter, origin, method_id = provider_for(provider)
    method = payment_method(provider, method_id)
    key = uuid4()
    handoff = adapter.initiate(str(key), amount, f"{origin}/family/wallet/payment/{key}")
    return WalletCreditCheckout.objects.create(
        id=key,
        bill=bill,
        method=method,
        provider=provider,
        reference=handoff.reference,
        handoff_url=handoff.url,
        handoff_fields=handoff.fields,
        amount=amount,
        next_check=timezone.now() + timedelta(minutes=5),
    )


@transaction.atomic
def confirm_credit_checkout(checkout_id: UUID, *, scheduled: bool = False) -> WalletCreditCheckout:
    attempt = (
        WalletCreditCheckout.objects.select_for_update(of=("self",))
        .select_related("bill")
        .get(pk=checkout_id, is_void=False)
    )
    now = timezone.now()
    if attempt.status != "pending" or (scheduled and attempt.next_check > now):
        return attempt
    adapter, _, _ = provider_for(attempt.provider)
    receipt = adapter.verify(attempt.reference, attempt.amount)
    attempt.next_check = now + timedelta(minutes=5)
    if receipt.status == "closed" or (
        receipt.status == "missing" and now >= attempt.created_at + timedelta(minutes=30)
    ):
        attempt.status = "closed"
    elif receipt.status == "paid":
        if receipt.amount != attempt.amount or not receipt.transaction_id:
            raise GatewayUnavailable
        invoice = Invoice.objects.select_for_update().get(pk=attempt.bill.invoice_id)
        due = invoice.total - invoice_paid(invoice) if not invoice.is_void else 0
        allocated = min(attempt.amount, due)
        attempt.payment = record_payment(
            customer_id=invoice.customer_id,
            method_id=attempt.method_id,
            amount=attempt.amount,
            key=f"wallet-gateway:{attempt.provider}:{sha256(receipt.transaction_id.encode()).hexdigest()}",
            allocations=[Allocation(invoice.pk, allocated)] if allocated else [],
        )
        attempt.provider_transaction = receipt.transaction_id
        attempt.status = "paid"
    attempt.save()
    return attempt
