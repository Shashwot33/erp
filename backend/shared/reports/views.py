from typing import cast

from django.db.models import QuerySet
from django.http import HttpResponseBase
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.reports.exports import csv_response, xlsx_response
from shared.reports.models import SavedReport
from shared.reports.services import run_report, save_report


class ReportInput(InputSerializer):
    filters = serializers.DictField(child=serializers.CharField(max_length=150), default=dict)
    format = serializers.ChoiceField(choices=["json", "csv", "xlsx"], default="json")


class ReportResult(InputSerializer):
    columns = serializers.ListField(child=serializers.CharField())
    rows = serializers.ListField(child=serializers.DictField())


class ReportRun(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=ReportInput, responses=ReportResult)
    def post(self, request: Request, code: str) -> HttpResponseBase:
        data = data_for(ReportInput, request)
        dataset, rows = run_report(cast(User, request.user), code, data["filters"])
        if data["format"] == "csv":
            return csv_response(code, dataset.columns, rows)
        if data["format"] == "xlsx":
            return xlsx_response(code, dataset.columns, rows)
        return Response(
            {
                "columns": dataset.columns,
                "rows": [{column: row.get(column) for column in dataset.columns} for row in rows],
            }
        )


class SaveInput(InputSerializer):
    name = serializers.CharField(max_length=100)
    dataset = serializers.SlugField(max_length=80)
    filters = serializers.DictField(child=serializers.CharField(max_length=150), default=dict)


class SavedOutput(serializers.ModelSerializer[SavedReport]):
    class Meta:
        model = SavedReport
        fields = ("id", "name", "dataset", "filters")


class SavedReports(generics.ListAPIView[SavedReport]):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    serializer_class = SavedOutput

    def get_queryset(self) -> QuerySet[SavedReport]:
        if getattr(self, "swagger_fake_view", False):
            return SavedReport.objects.none()
        return SavedReport.objects.filter(
            owner=cast(User, self.request.user), is_void=False
        ).order_by("name")

    @extend_schema(request=SaveInput, responses=SavedOutput)
    def post(self, request: Request) -> Response:
        saved = save_report(cast(User, request.user), **data_for(SaveInput, request))
        return Response(SavedOutput(saved).data)
