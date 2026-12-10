from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import QuerySet, Sum
from shared.finance.models import Invoice, PaymentAllocation
from shared.finance.selectors import PostedInvoice, posted_invoice_details

from packs.school.fees.models import FeeBill


def monthly_fee_details(student_id: UUID, start: date, end: date) -> list[PostedInvoice]:
    invoice_ids = FeeBill.objects.filter(
        assignment__student_id=student_id, is_void=False
    ).values_list("invoice_id", flat=True)
    return posted_invoice_details(invoice_ids, start, end)


def due_bills(student_id: UUID | None = None) -> QuerySet[FeeBill]:
    rows = (
        FeeBill.objects.filter(
            is_void=False,
            invoice__is_void=False,
            assignment__is_void=False,
            invoice__status__in=[Invoice.Status.ISSUED, Invoice.Status.PARTIAL],
        )
        .select_related("invoice", "assignment__student__person")
        .order_by("invoice__due_on", "id")
    )
    return rows.filter(assignment__student_id=student_id) if student_id else rows


def class_collection() -> list[dict[str, Any]]:
    ids = FeeBill.objects.filter(is_void=False).values("invoice_id")
    return list(
        PaymentAllocation.objects.filter(is_void=False, invoice_id__in=ids)
        .values("invoice__feebill__run__structure__classroom__name")
        .annotate(collected=Sum("amount"))
        .order_by("invoice__feebill__run__structure__classroom__name")
    )
