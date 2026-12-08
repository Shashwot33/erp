from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet, Sum

from shared.finance.models import Account, EmiPlan, Invoice, JournalEntry, JournalLine, Payment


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
