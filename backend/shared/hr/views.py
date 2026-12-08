from typing import cast

from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.hr.models import LeaveRequest, Payslip
from shared.hr.services import generate_payslip, request_leave


class PayrollInput(InputSerializer):
    employee_id = serializers.UUIDField()
    month = serializers.DateField()


class PayslipOutput(serializers.ModelSerializer[Payslip]):
    class Meta:
        model = Payslip
        fields = ("id", "employee_id", "month", "gross", "deductions", "net")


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
