from datetime import date
from typing import TypedDict
from uuid import UUID

from django.utils import timezone
from kernel.i18n.calendars import convert_date

from packs.school.shop.models import PurchaseLine
from packs.school.students.models import StudentProfile


class StatementLine(TypedDict):
    date: date
    shop: str
    item: str
    quantity: int
    unit_price_paisa: str
    total_paisa: str


class CreditStatementLine(StatementLine):
    credit_paisa: str
    prepaid_paisa: str


class WalletStatement(TypedDict):
    month_bs: str
    starts_on: date
    ends_before: date
    total_paisa: str
    lines: list[StatementLine]
    credit_lines: list[CreditStatementLine]
    credit_total_paisa: str


def month_bounds(day: date) -> tuple[str, date, date]:
    period = convert_date(day.isoformat(), "AD").bs[:7]
    year, month = map(int, period.split("-"))
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    start = convert_date(f"{period}-01", "BS").ad
    end = convert_date(f"{next_year:04d}-{next_month:02d}-01", "BS").ad
    return period, start, end


def credit_purchase_items(purchase_ids: list[UUID]) -> list[tuple[UUID, str, int, int, int]]:
    return list(
        PurchaseLine.objects.filter(
            purchase__wallet_transaction_id__in=purchase_ids,
            credit_paisa__gt=0,
            purchase__is_void=False,
            is_void=False,
        )
        .order_by("purchase_id", "pk")
        .values_list(
            "purchase__wallet_transaction_id",
            "item_name",
            "quantity",
            "unit_price_paisa",
            "credit_paisa",
        )
    )


def wallet_statement(student: StudentProfile, day: date | None = None) -> WalletStatement:
    period, start, end = month_bounds(day or timezone.localdate())
    rows = (
        PurchaseLine.objects.filter(
            purchase__wallet_transaction__wallet__student=student,
            purchase__wallet_transaction__journal__date__gte=start,
            purchase__wallet_transaction__journal__date__lt=end,
            purchase__is_void=False,
            is_void=False,
        )
        .order_by(
            "purchase__shop__name",
            "purchase__wallet_transaction__journal__date",
            "purchase_id",
            "pk",
        )
        .values(
            "purchase__wallet_transaction__journal__date",
            "purchase__shop__name",
            "item_name",
            "quantity",
            "unit_price_paisa",
            "credit_paisa",
        )
    )
    lines: list[StatementLine] = []
    credit_lines: list[CreditStatementLine] = []
    total = 0
    credit_total = 0
    for row in rows:
        amount = row["unit_price_paisa"] * row["quantity"]
        credit = row["credit_paisa"]
        prepaid = amount - credit
        total += prepaid
        line: StatementLine = {
            "date": row["purchase__wallet_transaction__journal__date"],
            "shop": row["purchase__shop__name"],
            "item": row["item_name"],
            "quantity": row["quantity"],
            "unit_price_paisa": str(row["unit_price_paisa"]),
            "total_paisa": str(amount),
        }
        if credit:
            credit_total += credit
            credit_lines.append(
                {**line, "credit_paisa": str(credit), "prepaid_paisa": str(prepaid)}
            )
        else:
            lines.append(line)
    return {
        "month_bs": period,
        "starts_on": start,
        "ends_before": end,
        "total_paisa": str(total),
        "lines": lines,
        "credit_lines": credit_lines,
        "credit_total_paisa": str(credit_total),
    }
