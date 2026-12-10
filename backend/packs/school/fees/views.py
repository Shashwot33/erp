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
from kernel.rbac.services import has_permission
from kernel.tenancy.context import tenant_id
from rest_framework import generics, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from shared.finance.models import Invoice, PaymentMethod
from shared.finance.services import invoice_paid

from packs.school.academics.views import IdOutput
from packs.school.fees import selectors, services
from packs.school.fees.models import FeeBill, FeeLine, MonthlyBillingRun
from packs.school.fees.tasks import generate_fee_run, process_monthly_billing
from packs.school.students.models import StudentProfile
from packs.school.students.selectors import visible_students
from packs.school.wallet.models import WalletCreditBill
from packs.school.wallet.selectors import wallet_credit_bills


class AssignInput(InputSerializer):
    structure_id = serializers.UUIDField()
    student_id = serializers.UUIDField()
    overrides = serializers.DictField(child=serializers.IntegerField(min_value=0), default=dict)
    scholarship = serializers.BooleanField(default=False)


class FeePriceInput(InputSerializer):
    charge_id = serializers.UUIDField()
    amount = serializers.IntegerField(min_value=0, max_value=2**63 - 1)
    discount_id = serializers.UUIDField(required=False)
    frequency = serializers.ChoiceField(
        choices=FeeLine.Frequency.choices,
        default=FeeLine.Frequency.MONTHLY,
    )


class StructureInput(InputSerializer):
    year_id = serializers.UUIDField()
    classroom_id = serializers.UUIDField()
    name = serializers.CharField(max_length=100)
    lines = FeePriceInput(many=True, min_length=1, max_length=100)  # type: ignore[call-arg]


class ConfigureStructure(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.manage"

    @extend_schema(request=StructureInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        data = data_for(StructureInput, request)
        lines = [services.FeePrice(**line) for line in data.pop("lines")]
        structure = services.configure_structure(**data, lines=lines)
        return Response({"id": structure.pk}, status=201)


class Assign(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.manage"

    @extend_schema(request=AssignInput, responses=IdOutput)
    def post(self, request: Request) -> Response:
        return Response({"id": services.assign_structure(**data_for(AssignInput, request)).pk})


class RunInput(InputSerializer):
    structure_id = serializers.UUIDField()
    period = serializers.SlugField(max_length=40)
    due_on = serializers.DateField()


class RunOutput(IdOutput):
    status = serializers.CharField()
    count = serializers.IntegerField()


class Generate(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.manage"

    @extend_schema(request=RunInput, responses={202: RunOutput})
    def post(self, request: Request) -> Response:
        run = services.prepare_run(**data_for(RunInput, request))
        tenant = tenant_id()
        if run.status != "done":
            transaction.on_commit(lambda: generate_fee_run.delay(str(tenant), str(run.pk)))
        return Response({"id": run.pk, "status": run.status, "count": run.count}, status=202)


class BillOutput(serializers.ModelSerializer[FeeBill]):
    student = serializers.CharField(source="assignment.student.person.first_name")
    surname = serializers.CharField(source="assignment.student.person.last_name")
    customer_id = serializers.UUIDField(source="invoice.customer_id")
    number = serializers.CharField(source="invoice.number")
    due_on = serializers.DateField(source="invoice.due_on")
    due = serializers.SerializerMethodField()

    def get_due(self, obj: FeeBill) -> int:
        return obj.invoice.total - invoice_paid(obj.invoice)

    class Meta:
        model = FeeBill
        fields = (
            "id",
            "invoice_id",
            "customer_id",
            "number",
            "student",
            "surname",
            "due_on",
            "due",
        )


class Bills(generics.ListAPIView[FeeBill]):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.read"
    serializer_class = BillOutput

    def get_queryset(self) -> QuerySet[FeeBill]:
        if getattr(self, "swagger_fake_view", False):
            return FeeBill.objects.none()
        user = cast(User, self.request.user)
        students = (
            StudentProfile.objects.filter(is_void=False)
            if has_permission(user, "school.fees.collect")
            else visible_students(user)
        )
        search = self.request.query_params.get("q", "")[:100]
        if search:
            from django.db.models import Q

            students = students.filter(
                Q(number__icontains=search)
                | Q(person__first_name__icontains=search)
                | Q(person__last_name__icontains=search)
            )
        return selectors.due_bills().filter(assignment__student_id__in=students.values("pk"))

    @extend_schema(parameters=[OpenApiParameter("q", str)])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "school_fees.feebill")
        return super().get(request, *args, **kwargs)


class CreditCollectionBillOutput(serializers.ModelSerializer[WalletCreditBill]):
    id = serializers.UUIDField()
    invoice_id = serializers.UUIDField()
    customer_id = serializers.UUIDField(source="invoice.customer_id")
    number = serializers.CharField(source="invoice.number")
    student = serializers.CharField(source="wallet.student.person.first_name")
    surname = serializers.CharField(source="wallet.student.person.last_name")
    due_on = serializers.DateField(source="invoice.due_on")
    due = serializers.SerializerMethodField()

    def get_due(self, bill: WalletCreditBill) -> str:
        return str(bill.invoice.total - invoice_paid(bill.invoice))

    class Meta:
        model = WalletCreditBill
        fields = (
            "id",
            "invoice_id",
            "customer_id",
            "number",
            "student",
            "surname",
            "due_on",
            "due",
        )


class CreditCollectionBills(generics.ListAPIView[WalletCreditBill]):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.collect"
    serializer_class = CreditCollectionBillOutput

    def get_queryset(self) -> QuerySet[WalletCreditBill]:
        if getattr(self, "swagger_fake_view", False):
            return WalletCreditBill.objects.none()
        bills = wallet_credit_bills().filter(
            invoice__status__in=[Invoice.Status.ISSUED, Invoice.Status.PARTIAL]
        )
        search = self.request.query_params.get("q", "")[:100]
        if search:
            from django.db.models import Q

            bills = bills.filter(
                Q(wallet__student__number__icontains=search)
                | Q(wallet__student__person__first_name__icontains=search)
                | Q(wallet__student__person__last_name__icontains=search)
                | Q(invoice__number__icontains=search)
            )
        return bills

    @extend_schema(parameters=[OpenApiParameter("q", str)])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "school_wallet.credit_bills")
        return super().get(request, *args, **kwargs)


class CheckoutInput(InputSerializer):
    method_id = serializers.UUIDField()


class CheckoutOutput(IdOutput):
    amount = serializers.IntegerField()
    reference = serializers.CharField()


class Checkout(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.pay"

    @extend_schema(request=CheckoutInput, responses={201: CheckoutOutput})
    def post(self, request: Request, bill_id: UUID) -> Response:
        checkout = services.start_checkout(
            cast(User, request.user),
            bill_id,
            **data_for(CheckoutInput, request),
        )
        return Response(
            {"id": checkout.pk, "reference": checkout.reference, "amount": checkout.amount},
            status=201,
        )


class MethodOutput(serializers.ModelSerializer[PaymentMethod]):
    class Meta:
        model = PaymentMethod
        fields = ("id", "kind", "label")


class Methods(generics.ListAPIView[PaymentMethod]):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.pay"
    serializer_class = MethodOutput

    def get_queryset(self) -> QuerySet[PaymentMethod]:
        return PaymentMethod.objects.filter(is_void=False).order_by("label", "id")


class CollectionsOutput(InputSerializer):
    results = serializers.ListField(child=serializers.DictField())


class Collections(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.manage"

    @extend_schema(responses=CollectionsOutput)
    def get(self, request: Request) -> Response:
        return Response({"results": selectors.class_collection()})


class MonthlyBillingSettingsInput(InputSerializer):
    due_days_after_issue = serializers.IntegerField(min_value=0, max_value=90)


class MonthlyBillingInput(InputSerializer):
    period = serializers.RegexField(r"^[0-9]{4}-[0-9]{2}$")
    dry_run = serializers.BooleanField(default=False)
    idempotency_key = serializers.CharField(max_length=128)


class MonthlyBillingOutput(serializers.ModelSerializer[MonthlyBillingRun]):
    class Meta:
        model = MonthlyBillingRun
        fields = ("id", "period", "due_on", "dry_run", "status", "count", "report")


class MonthlyBillingSettings(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.manage"

    @extend_schema(request=MonthlyBillingSettingsInput, responses=IdOutput)
    def put(self, request: Request) -> Response:
        data = data_for(MonthlyBillingSettingsInput, request)
        setting = services.set_monthly_billing_due_days(data["due_days_after_issue"])
        return Response({"id": setting.pk})


class MonthlyBilling(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.manage"

    @extend_schema(
        request=MonthlyBillingInput,
        responses={200: MonthlyBillingOutput, 202: MonthlyBillingOutput},
    )
    def post(self, request: Request) -> Response:
        data = data_for(MonthlyBillingInput, request)
        run = services.request_bs_monthly_billing(
            period=data["period"],
            due_days_after_issue=services.monthly_billing_due_days(),
            dry_run=data["dry_run"],
            key=data["idempotency_key"],
        )
        if run.status == "pending":
            tenant = tenant_id()
            transaction.on_commit(lambda: process_monthly_billing.delay(str(tenant), str(run.pk)))
        response_status = (
            status.HTTP_202_ACCEPTED if run.status == "pending" else status.HTTP_200_OK
        )
        return Response(MonthlyBillingOutput(run).data, status=response_status)


class MonthlyBillingDetail(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.fees.read"

    @extend_schema(responses=MonthlyBillingOutput)
    def get(self, request: Request, run_id: UUID) -> Response:
        run = MonthlyBillingRun.objects.get(pk=run_id, is_void=False)
        return Response(MonthlyBillingOutput(run).data)
