from typing import cast
from uuid import UUID

from django.core.files.storage import storages
from django.db import transaction
from django.http import HttpResponseBase
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.files.models import FileAsset
from kernel.rbac.permissions import RequiresPermission
from kernel.tenancy.context import tenant_id
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.hr.bank import export_bank, set_bank_details
from shared.hr.documents import generate_payroll_pdf, payslip_key
from shared.hr.models import LeaveRequest, PayrollRule, Payslip
from shared.hr.services import (
    approve_payslip,
    configure_rule,
    generate_payslip,
    lock_payslip,
    request_leave,
)


class PayrollInput(InputSerializer):
    employee_id = serializers.UUIDField()
    month = serializers.DateField()


class PayslipOutput(serializers.ModelSerializer[Payslip]):
    class Meta:
        model = Payslip
        fields = (
            "id",
            "employee_id",
            "month",
            "gross",
            "deductions",
            "net",
            "status",
            "journal_entry_id",
            "approved_by_id",
            "locked_at",
        )


class GeneratePayslip(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll"

    @extend_schema(request=PayrollInput, responses=PayslipOutput)
    def post(self, request: Request) -> Response:
        payslip = generate_payslip(**data_for(PayrollInput, request))
        return Response(PayslipOutput(payslip).data)


class LeaveInput(InputSerializer):
    employee_id = serializers.UUIDField()
    type_id = serializers.UUIDField()
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()
    reason = serializers.CharField(max_length=300)


class LeaveOutput(serializers.ModelSerializer[LeaveRequest]):
    class Meta:
        model = LeaveRequest
        fields = ("id", "employee_id", "starts_on", "ends_on", "workflow_id")


class RequestLeave(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.leave"

    @extend_schema(request=LeaveInput, responses={201: LeaveOutput})
    def post(self, request: Request) -> Response:
        leave = request_leave(
            requested_by=cast(User, request.user), **data_for(LeaveInput, request)
        )
        return Response(LeaveOutput(leave).data, status=201)


class ApprovePayslip(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll.approve"

    @extend_schema(request=None, responses=PayslipOutput)
    def post(self, request: Request, payslip_id: UUID) -> Response:
        slip = approve_payslip(payslip_id, cast(User, request.user))
        return Response(PayslipOutput(slip).data)


class LockPayslip(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll.approve"

    @extend_schema(request=None, responses=PayslipOutput)
    def post(self, request: Request, payslip_id: UUID) -> Response:
        return Response(PayslipOutput(lock_payslip(payslip_id)).data)


class PayrollSlabInput(InputSerializer):
    up_to = serializers.IntegerField(min_value=1, max_value=2**63 - 1, allow_null=True)
    basis_points = serializers.IntegerField(min_value=0, max_value=10000)


class PayrollRuleInput(InputSerializer):
    code = serializers.SlugField(max_length=60)
    kind = serializers.ChoiceField(choices=["tax", "ssf", "cit", "tds"])
    effective_from = serializers.DateField()
    effective_until = serializers.DateField(default=None, allow_null=True)
    account_id = serializers.UUIDField()
    basis_points = serializers.IntegerField(min_value=0, max_value=10000, default=0)
    base_ceiling = serializers.IntegerField(
        min_value=1, max_value=2**63 - 1, default=None, allow_null=True
    )
    slabs = PayrollSlabInput(many=True, default=list, max_length=50)  # type: ignore[call-arg]


class PayrollRuleOutput(serializers.ModelSerializer[PayrollRule]):
    class Meta:
        model = PayrollRule
        fields = (
            "id",
            "code",
            "kind",
            "effective_from",
            "effective_until",
            "account_id",
            "basis_points",
            "base_ceiling",
            "slabs",
        )


class PayrollRules(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll.configure"

    @extend_schema(request=PayrollRuleInput, responses={201: PayrollRuleOutput})
    def post(self, request: Request) -> Response:
        rule = configure_rule(data_for(PayrollRuleInput, request))
        return Response(PayrollRuleOutput(rule).data, status=201)


class BankDetailsInput(InputSerializer):
    bank = serializers.CharField(max_length=120)
    account_number = serializers.RegexField(r"^[0-9A-Za-z][0-9A-Za-z -]{3,39}$")


class BankDetails(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll.bank"

    @extend_schema(request=BankDetailsInput, responses={204: None})
    def put(self, request: Request, employee_id: UUID) -> Response:
        set_bank_details(employee_id, **data_for(BankDetailsInput, request))
        return Response(status=204)


class BankExportInput(InputSerializer):
    month = serializers.DateField()


class BankExport(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll.bank"

    @extend_schema(
        request=BankExportInput,
        responses={
            (200, "text/csv"): {"type": "string", "format": "binary"},
        },
    )
    def post(self, request: Request) -> HttpResponseBase:
        return export_bank(data_for(BankExportInput, request)["month"])


class PayrollPdfInput(InputSerializer):
    language = serializers.ChoiceField(choices=["en", "ne"], default="en")


class PayrollPdfLink(InputSerializer):
    url = serializers.URLField()


class PayrollPdf(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "hr.payroll"

    @extend_schema(request=PayrollPdfInput, responses={200: PayrollPdfLink, 202: None})
    def post(self, request: Request, payslip_id: UUID) -> Response:
        slip = Payslip.objects.get(pk=payslip_id, is_void=False, status=Payslip.Status.LOCKED)
        language = data_for(PayrollPdfInput, request)["language"]
        stored = FileAsset.objects.filter(
            key=payslip_key(slip.pk, language),
            is_void=False,
            scan_status=FileAsset.ScanStatus.CLEAN,
        ).first()
        if stored:
            record("read_sensitive", "hr.payslip", slip.pk)
            return Response({"url": storages["downloads"].url(stored.key)})
        actor, tenant = cast(User, request.user), tenant_id()
        transaction.on_commit(
            lambda: generate_payroll_pdf.delay(
                str(tenant),
                str(actor.pk),
                str(slip.pk),
                language,
            )
        )
        return Response(status=202)
