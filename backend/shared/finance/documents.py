from hashlib import sha256
from typing import Any
from uuid import UUID

from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.db import transaction
from django.template.loader import render_to_string
from django.utils.translation import override
from kernel.accounts.models import User
from kernel.audit.services import record
from kernel.files.models import FileAsset
from kernel.i18n.numbers import Money
from kernel.tenancy.context import tenant_id

from shared.finance.models import Invoice, Payment

LABELS = {
    "en": {
        "invoice": "Invoice",
        "receipt": "Receipt",
        "number": "Number",
        "date": "Date",
        "customer": "Customer",
        "description": "Description",
        "amount": "Amount",
        "total": "Total",
    },
    "ne": {
        "invoice": "बिजक",
        "receipt": "रसिद",
        "number": "नम्बर",
        "date": "मिति",
        "customer": "ग्राहक",
        "description": "विवरण",
        "amount": "रकम",
        "total": "जम्मा",
    },
}


def document_key(kind: str, record_id: UUID, language: str) -> str:
    if kind not in ("invoice", "receipt") or language not in LABELS:
        raise ValueError("Unsupported finance document type or language.")
    return f"tenants/{tenant_id()}/finance/{kind}/{record_id}/{language}.pdf"


def context_for(kind: str, record_id: UUID, language: str) -> dict[str, Any]:
    locale = LABELS[language]
    is_nepali = language == "ne"
    if kind == "invoice":
        invoice = Invoice.objects.get(pk=record_id, issued_on__isnull=False)
        number, day, person, total = (
            invoice.number,
            invoice.issued_on,
            invoice.customer,
            invoice.total,
        )
        rows = [
            (
                (
                    f"{line.service_day.isoformat()} · {line.description} · "
                    f"{line.quantity} × {Money(line.unit_price).format(nepali=is_nepali)}"
                    if line.service_day is not None
                    else line.description
                ),
                Money(line.quantity * line.unit_price - line.discount + line.tax).format(
                    nepali=is_nepali
                ),
            )
            for line in invoice.lines.filter(is_void=False)
        ]
    else:
        payment = Payment.objects.get(pk=record_id, is_void=False)
        number, day, person, total = (
            payment.receipt_number,
            payment.date,
            payment.customer,
            payment.amount,
        )
        rows = [(payment.method.label, Money(total).format(nepali=is_nepali))]
    return {
        "labels": locale,
        "title": locale[kind],
        "number": number,
        "date": day,
        "customer": f"{person.first_name} {person.last_name}",
        "rows": rows,
        "total": Money(total).format(nepali=is_nepali),
        "language": language,
    }


@transaction.atomic
def render_document(kind: str, record_id: UUID, language: str, owner: User) -> FileAsset:
    from weasyprint import HTML  # type: ignore[import-untyped]

    key = document_key(kind, record_id, language)
    if kind == "invoice":
        Invoice.objects.select_for_update().get(pk=record_id, issued_on__isnull=False)
    else:
        Payment.objects.select_for_update().get(pk=record_id, is_void=False)
    existing = FileAsset.objects.filter(key=key, is_void=False).first()
    if existing:
        return existing
    with override(language):
        context = context_for(kind, record_id, language)
        html = render_to_string("finance/document.html", context)
    pdf = HTML(string=html).write_pdf()
    storage = storages["default"]
    if storage.exists(key):
        with storage.open(key) as previous:
            pdf = previous.read()
    else:
        storage.save(key, ContentFile(pdf))
    return FileAsset.objects.create(
        key=key,
        owner=owner,
        name=f"{context['number']}.pdf",
        mime="application/pdf",
        size=len(pdf),
        checksum=sha256(pdf).hexdigest(),
        scan_status=FileAsset.ScanStatus.CLEAN,
    )


def read_document(kind: str, record_id: UUID, language: str) -> str | None:
    asset = FileAsset.objects.filter(
        key=document_key(kind, record_id, language),
        is_void=False,
        scan_status=FileAsset.ScanStatus.CLEAN,
    ).first()
    if not asset:
        return None
    record("read_sensitive", "files.fileasset", asset.pk)
    return storages["downloads"].url(asset.key)
