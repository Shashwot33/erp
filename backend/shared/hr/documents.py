from uuid import UUID

from celery import shared_task
from django.db import transaction
from kernel.accounts.models import Membership, User
from kernel.files.models import FileAsset
from kernel.files.pdf import pdf_asset
from kernel.i18n.numbers import Money
from kernel.tenancy.context import tenant_id, tenant_scope

from shared.hr.models import Payslip

LABELS = {
    "en": {
        "title": "Payslip",
        "month": "Month",
        "gross": "Gross pay",
        "deductions": "Deductions",
        "net": "Net pay",
    },
    "ne": {
        "title": "तलब विवरण",
        "month": "महिना",
        "gross": "कुल तलब",
        "deductions": "कटौती",
        "net": "खुद तलब",
    },
}


def payslip_key(payslip_id: UUID, language: str) -> str:
    return f"tenants/{tenant_id()}/payroll/{payslip_id}/{language}.pdf"


@transaction.atomic
def render_payslip(payslip_id: UUID, language: str, owner: User) -> FileAsset:
    row = (
        Payslip.objects.select_for_update()
        .select_related("employee__person")
        .get(pk=payslip_id, status=Payslip.Status.LOCKED, is_void=False)
    )
    person = row.employee.person
    nepali = language == "ne"
    return pdf_asset(
        owner=owner,
        key=payslip_key(row.pk, language),
        name=f"payslip-{row.employee.code}-{row.month:%Y-%m}.pdf",
        template="hr/payslip.html",
        context={
            "lang": language,
            "labels": LABELS[language],
            "month": row.month,
            "name": f"{person.first_name} {person.last_name}",
            "code": row.employee.code,
            "gross": Money(row.gross).format(nepali=nepali),
            "deductions": Money(row.deductions).format(nepali=nepali),
            "net": Money(row.net).format(nepali=nepali),
        },
    )


@shared_task  # type: ignore[untyped-decorator]
def generate_payroll_pdf(tenant: str, actor: str, payslip: str, language: str) -> str:
    with tenant_scope(UUID(tenant)) as active:
        user = Membership.objects.select_related("user").get(user_id=actor, is_void=False).user
        active.actor_id = user.pk
        return str(render_payslip(UUID(payslip), language, user).pk)
