from typing import Any, cast
from uuid import UUID

from django.db import transaction
from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from kernel.tenancy.context import tenant_id
from rest_framework import generics, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.finance import selectors, services
from shared.finance.documents import read_document
from shared.finance.models import Account, ChargeItem, DiscountRule, Invoice, Payment
from shared.finance.serializers import (
    AccountOutput,
    AllocationInput,
    AsOf,
    ChargeOutput,
    DateRange,
    EntryOutput,
    FiscalInput,
    FiscalOutput,
    InvoiceInput,
    InvoiceOutput,
    JournalLineOutput,
    LedgerRange,
    PaymentInput,
    PaymentOutput,
    RefundInput,
    ReportOutput,
)
from shared.finance.tasks import generate_finance_pdf
from shared.workflow.services import WorkflowApproval, start_workflow


class Accounts(generics.ListAPIView[Account]):
    permission_classes = [RequiresPermission]
    permission_code = "finance.read"
    serializer_class = AccountOutput

    def get_queryset(self) -> QuerySet[Account]:
        return selectors.accounts()


class Charges(generics.ListAPIView[ChargeItem]):
    permission_classes = [RequiresPermission]
    permission_code = "finance.read"
    serializer_class = ChargeOutput

    def get_queryset(self) -> QuerySet[ChargeItem]:
        return ChargeItem.objects.filter(is_void=False).order_by("name", "id")


class Invoices(generics.ListCreateAPIView[Invoice]):
    permission_classes = [RequiresPermission]
    serializer_class = InvoiceOutput

    @property
    def permission_code(self) -> str:
        return "finance.write" if self.request.method == "POST" else "finance.read"

    def get_queryset(self) -> QuerySet[Invoice]:
        return Invoice.objects.filter(is_void=False).order_by("-created_at", "id")

    @extend_schema(request=InvoiceInput, responses={201: InvoiceOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = data_for(InvoiceInput, request)
        lines = [services.LineInput(**line) for line in data.pop("lines")]
        invoice = services.draft_invoice(**data, lines=lines, approval_hook=WorkflowApproval())
        return Response(InvoiceOutput(invoice).data, status=status.HTTP_201_CREATED)


class InvoiceDetail(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.read"

    @extend_schema(responses=InvoiceOutput)
    def get(self, request: Request, invoice_id: UUID) -> Response:
        invoice = Invoice.objects.get(pk=invoice_id)
        record("read_sensitive", "finance.invoice", invoice.pk)
        return Response(InvoiceOutput(invoice).data)


class IssueInvoice(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.write"

    @extend_schema(request=None, responses=InvoiceOutput)
    def post(self, request: Request, invoice_id: UUID) -> Response:
        return Response(InvoiceOutput(services.issue_invoice(invoice_id)).data)


class VoidInvoice(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.reverse"

    @extend_schema(request=None, responses=InvoiceOutput)
    def post(self, request: Request, invoice_id: UUID) -> Response:
        return Response(InvoiceOutput(services.void_invoice(invoice_id)).data)


class Payments(generics.ListCreateAPIView[Payment]):
    permission_classes = [RequiresPermission]
    serializer_class = PaymentOutput

    @property
    def permission_code(self) -> str:
        return "finance.write" if self.request.method == "POST" else "finance.read"

    def get_queryset(self) -> QuerySet[Payment]:
        return Payment.objects.filter(is_void=False).order_by("-date", "-created_at", "id")

    @extend_schema(
        parameters=[OpenApiParameter("Idempotency-Key", str, location="header", required=True)],
        request=PaymentInput,
        responses={201: PaymentOutput},
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = data_for(PaymentInput, request)
        allocations = [services.Allocation(**item) for item in data.pop("allocations")]
        payment = services.record_payment(
            **data,
            key=request.headers.get("Idempotency-Key", ""),
            allocations=allocations,
        )
        return Response(PaymentOutput(payment).data, status=status.HTTP_201_CREATED)


class AllocateCredit(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.write"

    @extend_schema(request=AllocationInput, responses={201: {"type": "object"}})
    def post(self, request: Request, payment_id: UUID) -> Response:
        allocation = services.allocate_credit(payment_id, **data_for(AllocationInput, request))
        return Response({"id": allocation.pk, "amount": allocation.amount}, status=201)


class RefundCredit(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.reverse"

    @extend_schema(request=RefundInput, responses={201: {"type": "object"}})
    def post(self, request: Request, payment_id: UUID) -> Response:
        refund = services.refund_credit(payment_id, **data_for(RefundInput, request))
        return Response({"id": refund.pk, "amount": refund.amount}, status=201)


class FiscalYears(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.configure"

    @extend_schema(request=FiscalInput, responses={201: FiscalOutput})
    def post(self, request: Request) -> Response:
        year = services.create_fiscal_year(**data_for(FiscalInput, request))
        return Response(FiscalOutput(year).data, status=201)


class FinanceReports(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.read"
    report: str = ""

    @extend_schema(request=DateRange, responses=ReportOutput)
    def post(self, request: Request) -> Response:
        if self.report == "ageing":
            rows: Any = selectors.receivables_ageing(**data_for(AsOf, request))
        elif self.report == "trial":
            rows = selectors.trial_balance(**data_for(AsOf, request))
        elif self.report == "ledger":
            rows = JournalLineOutput(
                selectors.ledger(**data_for(LedgerRange, request)), many=True
            ).data
        elif self.report == "collections":
            rows = selectors.collection_summary(**data_for(DateRange, request))
        else:
            rows = EntryOutput(selectors.day_book(**data_for(DateRange, request)), many=True).data
        record("read_sensitive", "finance.report", after={"report": self.report})
        return Response({"results": rows})


class AgeingReport(FinanceReports):
    @extend_schema(request=AsOf, responses=ReportOutput)
    def post(self, request: Request) -> Response:
        return super().post(request)


class LedgerReport(FinanceReports):
    @extend_schema(request=LedgerRange, responses=ReportOutput)
    def post(self, request: Request) -> Response:
        return super().post(request)


class PdfInput(InputSerializer):
    language = serializers.ChoiceField(choices=["en", "ne"], default="en")


class ApprovalOutput(InputSerializer):
    id = serializers.UUIDField()
    status = serializers.CharField()


class DiscountApproval(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.write"

    @extend_schema(request=None, responses={202: ApprovalOutput})
    def post(self, request: Request, rule_id: UUID) -> Response:
        rule = DiscountRule.objects.get(pk=rule_id, is_void=False, requires_approval=True)
        instance = start_workflow("discount-approval", rule, cast(User, request.user))
        return Response({"id": instance.pk, "status": instance.status}, status=202)


class PdfOutput(InputSerializer):
    url = serializers.URLField(required=False)


class FinancePdf(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "finance.read"
    kind = "invoice"

    @extend_schema(request=PdfInput, responses={200: PdfOutput, 202: None})
    def post(self, request: Request, record_id: UUID) -> Response:
        language = data_for(PdfInput, request)["language"]
        if self.kind == "invoice":
            Invoice.objects.get(pk=record_id, issued_on__isnull=False)
        else:
            Payment.objects.get(pk=record_id, is_void=False)
        url = read_document(self.kind, record_id, language)
        if url is not None:
            return Response({"url": url})
        actor = cast(User, request.user)
        tenant = tenant_id()
        transaction.on_commit(
            lambda: generate_finance_pdf.delay(
                str(tenant), str(actor.pk), self.kind, str(record_id), language
            )
        )
        return Response(status=status.HTTP_202_ACCEPTED)
