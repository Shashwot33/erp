from typing import Any, cast
from uuid import UUID

from django.db.models import QuerySet
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.audit.services import record
from kernel.people.models import Person
from kernel.rbac.permissions import RequiresPermission
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from shared.reports.exports import csv_response

from packs.school.students import directory, duplicates

GRANTS = {
    "staff": "people.read",
    "guardian": "school.students.manage",
    "student": "school.students.manage",
}


class DirectoryFilter(InputSerializer):
    q = serializers.CharField(max_length=100, default="", allow_blank=True)


class DirectoryContact(InputSerializer):
    phone = serializers.CharField(allow_blank=True)
    email = serializers.CharField(allow_blank=True)


class DirectoryPerson(serializers.ModelSerializer[Person]):
    class Meta:
        model = Person
        fields = ("id", "code", "first_name", "last_name")


class DirectoryChild(InputSerializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()


class DirectoryContract(InputSerializer):
    title = serializers.CharField()
    starts_on = serializers.DateField()
    ends_on = serializers.DateField(allow_null=True)


class DirectoryDetail(InputSerializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    contacts = DirectoryContact(many=True)
    children = DirectoryChild(many=True, required=False)
    contract = DirectoryContract(required=False)


class DirectoryScope:
    kwargs: dict[str, Any]

    @property
    def permission_code(self) -> str:
        return GRANTS.get(self.kwargs["kind"], "")


def rows(request: Request, kind: str) -> QuerySet[Person]:
    if kind not in GRANTS:
        raise NotFound()
    filters = DirectoryFilter(data=request.query_params)
    filters.is_valid(raise_exception=True)
    return directory.people(kind, cast(str, filters.validated_data["q"]))


class DirectoryList(DirectoryScope, generics.ListAPIView[Person]):
    permission_classes = [RequiresPermission]
    serializer_class = DirectoryPerson

    def get_queryset(self) -> QuerySet[Person]:
        if getattr(self, "swagger_fake_view", False):
            return Person.objects.none()
        return rows(self.request, self.kwargs["kind"])

    @extend_schema(parameters=[DirectoryFilter])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "school_records.directory", after={"kind": self.kwargs["kind"]})
        return super().get(request, *args, **kwargs)


class DirectoryRecord(DirectoryScope, APIView):
    permission_classes = [RequiresPermission]

    @extend_schema(responses=DirectoryDetail)
    def get(self, request: Request, kind: str, person_id: UUID) -> Response:
        person = rows(request, kind).get(pk=person_id)
        record("read_sensitive", "school_records.directory", person.pk, after={"kind": kind})
        return Response(DirectoryDetail(directory.detail(person, kind)).data)


class DirectoryExport(DirectoryScope, APIView):
    permission_classes = [RequiresPermission]

    @extend_schema(parameters=[DirectoryFilter], responses={(200, "text/csv"): OpenApiTypes.BINARY})
    def get(self, request: Request, kind: str) -> HttpResponse:
        columns = ("code", "first_name", "last_name")
        records = list(rows(request, kind).values(*columns)[:2000])
        record("export", "school_records.directory", after={"kind": kind, "count": len(records)})
        return csv_response(f"school-{kind}-directory", columns, records)


class DuplicateSignalOutput(InputSerializer):
    channel = serializers.ChoiceField(choices=("phone", "email"))
    value = serializers.CharField()
    matches = serializers.IntegerField(min_value=2)


class DuplicateSignals(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "people.read"

    @extend_schema(responses=DuplicateSignalOutput(many=True))
    def get(self, request: Request) -> Response:
        record("read_sensitive", "school_records.duplicate_signals")
        return Response(duplicates.possible_duplicates())
