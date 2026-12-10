from collections import defaultdict
from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _
from shared.finance.selectors import asset_debits_by_journal
from shared.finance.services import ReceivableLineInput, draft_receivable_invoice, issue_invoice

from packs.school.shop.statements import credit_purchase_items
from packs.school.wallet.models import (
    Wallet,
    WalletCreditBill,
    WalletCreditBillPurchase,
    WalletTransaction,
)


def unbilled_credit(cutoff: date) -> QuerySet[WalletTransaction]:
    posted_bills = WalletCreditBillPurchase.objects.filter(
        purchase_id=OuterRef("pk"),
        is_void=False,
        bill__is_void=False,
        bill__invoice__is_void=False,
    )
    return WalletTransaction.objects.filter(
        credit_paisa__gt=0, journal__date__lt=cutoff, is_void=False
    ).filter(~Exists(posted_bills))


def billing_identity(purchase: WalletTransaction) -> tuple[UUID, UUID]:
    if purchase.credit_payer_id is not None and purchase.credit_customer_id is not None:
        return purchase.credit_payer_id, purchase.credit_customer_id
    guardian = purchase.credit_guardian
    if guardian is None or guardian.account_id is None:
        raise ValidationError(_("A wallet credit purchase is missing its billing guardian."))
    return guardian.account_id, guardian.relation.person_id


@transaction.atomic
def bill_closed_wallet_credit(period: str, cutoff: date, due_on: date, *, dry_run: bool) -> int:
    eligible = unbilled_credit(cutoff)
    if dry_run:
        preview_rows = eligible.select_related("credit_guardian__relation").iterator()
        return len({(row.wallet_id, *billing_identity(row)) for row in preview_rows})
    wallet_ids = list(eligible.values_list("wallet_id", flat=True).distinct())
    count = 0
    for wallet in Wallet.objects.select_for_update().filter(pk__in=wallet_ids).order_by("pk"):
        groups: dict[tuple[UUID, UUID], list[WalletTransaction]] = defaultdict(list)
        rows = (
            unbilled_credit(cutoff)
            .filter(wallet=wallet)
            .select_related("journal", "credit_guardian__relation")
            .order_by("journal__date", "pk")
        )
        for row in rows:
            groups[billing_identity(row)].append(row)
        for (payer_id, customer_id), purchases in groups.items():
            issue_wallet_credit_bill(wallet, period, due_on, payer_id, customer_id, purchases)
            count += 1
    return count


def issue_wallet_credit_bill(
    wallet: Wallet,
    period: str,
    due_on: date,
    payer_id: UUID,
    customer_id: UUID,
    purchases: list[WalletTransaction],
) -> None:
    incoming = {row.pk: row for row in purchases}
    asset_lines = asset_debits_by_journal([row.journal_id for row in purchases])
    lines: list[ReceivableLineInput] = []
    allocated: dict[UUID, int] = defaultdict(int)
    for key, item, quantity, price, credit in credit_purchase_items(list(incoming)):
        purchase = incoming[key]
        source = asset_lines.get(purchase.journal_id)
        if source is None or source[1] != purchase.credit_paisa:
            raise ValidationError(_("A wallet purchase is missing its original receivable."))
        allocated[key] += credit
        lines.append(
            ReceivableLineInput(item, purchase.journal.date, quantity, price, credit, source[0])
        )
    if any(allocated[row.pk] != row.credit_paisa for row in purchases):
        raise ValidationError(_("Wallet purchase lines do not match the recorded credit."))
    invoice = draft_receivable_invoice(customer_id, max(due_on, timezone.localdate()), lines)
    issue_invoice(invoice.pk)
    bill = WalletCreditBill.objects.create(
        wallet=wallet, invoice=invoice, payer_id=payer_id, period=period
    )
    for purchase in purchases:
        WalletCreditBillPurchase.objects.create(bill=bill, purchase=purchase)
