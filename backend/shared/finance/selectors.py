from datetime import date
from typing import Any, TypedDict
from uuid import UUID

from django.db.models import Prefetch, Q, QuerySet, Sum

from shared.finance.models import (
    Account,
    EmiPlan,
    Invoice,
    InvoiceLine,
    JournalEntry,
    JournalLine,
    Payment,
    PaymentAllocation,
)


class PostedInvoiceLine(TypedDict):
    item: str
    quantity: int
    unit_price_paisa: str
    discount_paisa: str
    tax_paisa: str
    total_paisa: str
    service_day: date | None
    prepaid_paisa: str


class PostedInvoice(TypedDict):
    invoice_id: UUID
    number: str
    issued_on: date
    due_on: date
    total_paisa: str
    paid_paisa: str
    due_paisa: str
    lines: list[PostedInvoiceLine]


def posted_invoice_details(
    invoice_ids: QuerySet[Any], start: date, end: date
) -> list[PostedInvoice]:
    invoices = (
        Invoice.objects.filter(
            pk__in=invoice_ids,
            is_void=False,
            status__in=[Invoice.Status.ISSUED, Invoice.Status.PARTIAL, Invoice.Status.PAID],
            issued_on__gte=start,
            issued_on__lt=end,
        )
        .annotate(paid_amount=Sum("allocations__amount", filter=Q(allocations__is_void=False)))
        .prefetch_related(
            Prefetch(
                "lines",
                queryset=InvoiceLine.objects.filter(is_void=False).order_by("created_at", "pk"),
            )
        )
        .order_by("issued_on", "number", "pk")
    )
    result: list[PostedInvoice] = []
    for invoice in invoices:
        if invoice.issued_on is None or invoice.number is None:
            continue
        paid = invoice.paid_amount or 0
        result.append(
            {
                "invoice_id": invoice.pk,
                "number": invoice.number,
                "issued_on": invoice.issued_on,
                "due_on": invoice.due_on,
                "total_paisa": str(invoice.total),
                "paid_paisa": str(paid),
                "due_paisa": str(invoice.total - paid),
                "lines": [
                    {
                        "item": line.description,
                        "quantity": line.quantity,
                        "unit_price_paisa": str(line.unit_price),
                        "discount_paisa": str(0 if line.transfer_account_id else line.discount),
                        "prepaid_paisa": str(line.discount if line.transfer_account_id else 0),
                        "service_day": line.service_day,
                        "tax_paisa": str(line.tax),
                        "total_paisa": str(
                            line.quantity * line.unit_price - line.discount + line.tax
                        ),
                    }
                    for line in invoice.lines.all()
                ],
            }
        )
    return result


def total_allocated_to(invoice_ids: QuerySet[Any]) -> int:
    return int(
        PaymentAllocation.objects.filter(
            invoice_id__in=invoice_ids, is_void=False, invoice__is_void=False
        ).aggregate(paid=Sum("amount"))["paid"]
        or 0
    )


def asset_debits_by_journal(journal_ids: list[UUID]) -> dict[UUID, tuple[UUID, int]]:
    return {
        journal_id: (account_id, amount)
        for journal_id, account_id, amount in JournalLine.objects.filter(
            entry_id__in=journal_ids, account__kind=Account.Kind.ASSET, debit__gt=0, is_void=False
        ).values_list("entry_id", "account_id", "debit")
    }


def day_book(start: date, end: date) -> QuerySet[JournalEntry]:
    return JournalEntry.objects.filter(date__range=(start, end)).order_by("date", "id")


def journal_export(start: date, end: date) -> QuerySet[JournalEntry]:
    return (
        JournalEntry.objects.filter(date__range=(start, end))
        .prefetch_related("lines__account")
        .order_by("date", "id")
    )


def ledger(start: date, end: date, account: UUID | None = None) -> QuerySet[JournalLine]:
    query = (
        JournalLine.objects.filter(entry__date__range=(start, end))
        .select_related("entry", "account")
        .order_by("entry__date", "entry_id", "id")
    )
    return query.filter(account_id=account) if account else query


def trial_balance(as_of: date) -> list[dict[str, Any]]:
    return list(
        JournalLine.objects.filter(entry__date__lte=as_of)
        .values("account_id", "account__code", "account__name")
        .annotate(debit_total=Sum("debit"), credit_total=Sum("credit"))
        .order_by("account__code")
    )


def collection_summary(start: date, end: date) -> list[dict[str, Any]]:
    return list(
        Payment.objects.filter(date__range=(start, end), is_void=False)
        .values("date", "method__kind")
        .annotate(total=Sum("amount"))
        .order_by("date", "method__kind")
    )


def receivables_ageing(as_of: date) -> list[dict[str, Any]]:
    rows = (
        Invoice.objects.filter(issued_on__lte=as_of, total__gt=0)
        .filter(Q(issued_entry__reversal__isnull=True) | Q(issued_entry__reversal__date__gt=as_of))
        .annotate(
            paid_to_date=Sum(
                "allocations__amount",
                filter=Q(allocations__entry__date__lte=as_of)
                & (
                    Q(allocations__entry__reversal__isnull=True)
                    | Q(allocations__entry__reversal__date__gt=as_of)
                ),
            )
        )
        .order_by("due_on", "id")
    )
    result = []
    for invoice in rows:
        outstanding = invoice.total - (invoice.paid_to_date or 0)
        if outstanding > 0:
            result.append(
                {
                    "invoice_id": invoice.pk,
                    "number": invoice.number,
                    "customer_id": invoice.customer_id,
                    "due_on": invoice.due_on,
                    "days_overdue": max(0, (as_of - invoice.due_on).days),
                    "outstanding": outstanding,
                }
            )
    return result


def accounts() -> QuerySet[Account]:
    return Account.objects.filter(is_void=False).order_by("code")


def emi_plans() -> QuerySet[EmiPlan]:
    return (
        EmiPlan.objects.filter(is_void=False)
        .select_related("invoice")
        .prefetch_related("installments")
        .order_by("-created_at", "id")
    )
