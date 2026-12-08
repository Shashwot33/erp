from typing import cast

from django.http import HttpResponseBase
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from shared.reports.exports import csv_response, xlsx_response

from packs.school.academics.views import IdOutput, YearInput
from packs.school.exams.views import PolicyInput
from packs.school.pilot import imports, services


class FeeHeadInput(InputSerializer):
    name = serializers.CharField(max_length=150)
    amount = serializers.IntegerField(min_value=0, max_value=2**63 - 1)


class OnboardInput(InputSerializer):
    name = serializers.CharField(max_length=150)
    slug = serializers.RegexField(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=50)
    plan = serializers.SlugField(max_length=50)
    features = serializers.ListField(
        child=serializers.ChoiceField(choices=services.OPTIONAL_MODULES)
    )
    owner_email = serializers.EmailField()
    owner_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    owner_name = serializers.CharField(max_length=150)
    academic_year = YearInput()
    fee_heads = FeeHeadInput(many=True, default=list, max_length=50)  # type: ignore[call-arg]
    grade_policy = PolicyInput()
    sms_credit = serializers.IntegerField(min_value=0, max_value=1000000, default=0)


class Onboard(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "pilot.onboard"

    @extend_schema(request=OnboardInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        tenant = services.onboard(cast(User, request.user), data_for(OnboardInput, request))
        return Response({"id": tenant.pk}, status=201)


class PilotImportInput(InputSerializer):
    file = serializers.FileField()
    kind = serializers.ChoiceField(choices=list(imports.COLUMNS))
    dry_run = serializers.BooleanField(default=True)


class PilotImportOutput(InputSerializer):
    valid_rows = serializers.IntegerField()
    applied = serializers.IntegerField()
    errors = serializers.ListField(child=serializers.DictField())  # type: ignore[assignment]


class PilotImport(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "pilot.import"
    parser_classes = [MultiPartParser]

    @extend_schema(request={"multipart/form-data": PilotImportInput}, responses=PilotImportOutput)
    def post(self, request: Request) -> Response:
        return Response(imports.run_import(**data_for(PilotImportInput, request)))


class ImportTemplate(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "pilot.import"

    @extend_schema(
        responses={
            (200, "text/csv"): {"type": "string", "format": "binary"},
            (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): {
                "type": "string",
                "format": "binary",
            },
        }
    )
    def get(self, request: Request, kind: str) -> HttpResponseBase:
        from rest_framework.exceptions import NotFound

        if kind not in imports.COLUMNS:
            raise NotFound()
        if request.query_params.get("file_type") == "xlsx":
            return xlsx_response(kind, imports.COLUMNS[kind], [])
        return csv_response(kind, imports.COLUMNS[kind], [])
