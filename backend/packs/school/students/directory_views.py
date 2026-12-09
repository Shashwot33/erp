from typing import Any, cast
from uuid import UUID

from django.db.models import QuerySet
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.people.models import Person
from kernel.rbac.permissions import RequiresPermission
from kernel.rbac.services import has_permission
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from shared.hr.models import StaffQualification
from shared.hr.services import add_qualification, set_staff_membership, void_qualification
from shared.reports.exports import csv_response

from packs.school.students import directory, duplicates, services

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


class DirectoryLinkOutput(InputSerializer):
    id = serializers.UUIDField()
    primary_id = serializers.UUIDField()
    source_id = serializers.UUIDField()
    primary_code = serializers.CharField()
    source_code = serializers.CharField()


class StaffQualificationInput(InputSerializer):
    title = serializers.CharField(max_length=150)
    institution = serializers.CharField(max_length=150, default="", allow_blank=True)
    awarded_on = serializers.DateField(default=None, allow_null=True)


class StaffQualificationOutput(serializers.ModelSerializer[StaffQualification]):
    class Meta:
        model = StaffQualification
        fields = ("id", "title", "institution", "awarded_on")


class TeachingAssignmentOutput(InputSerializer):
    id = serializers.UUIDField()
    year = serializers.CharField()
    classroom = serializers.CharField()
    section = serializers.CharField()
    subject = serializers.CharField()


class StaffAttendanceOutput(InputSerializer):
    id = serializers.UUIDField()
    recorded_at = serializers.DateTimeField()
    direction = serializers.ChoiceField(choices=["in", "out"])


class StaffPayrollOutput(InputSerializer):
    month = serializers.DateField()
    gross = serializers.CharField()
    deductions = serializers.CharField()
    net = serializers.CharField()


class DirectoryDetail(InputSerializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    contacts = DirectoryContact(many=True)
    links = DirectoryLinkOutput(many=True)
    can_group = serializers.BooleanField()
    children = DirectoryChild(many=True, required=False)
    contract = DirectoryContract(required=False)
    staff_attendance = StaffAttendanceOutput(many=True, required=False)
    staff_payroll = StaffPayrollOutput(required=False)
    can_link_staff_account = serializers.BooleanField(required=False)
    staff_account_linked = serializers.BooleanField(required=False)
    teaching_assignments = TeachingAssignmentOutput(many=True, required=False)
    qualifications = StaffQualificationOutput(many=True, required=False)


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
        kind = self.kwargs["kind"]
        items = rows(self.request, kind)
        if not self.request.query_params.get("q", "").strip():
            return directory.without_secondaries(items, kind)
        return items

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
        data = directory.detail(person, kind)
        actor = cast(User, request.user)
        data["can_group"] = has_permission(actor, "people.write")
        if kind == "staff":
            data["can_link_staff_account"] = data["can_group"] and has_permission(
                actor, "users.read"
            )
            if has_permission(actor, "hr.leave"):
                record("read_sensitive", "hr.staff_attendance", person.pk)
                data["staff_attendance"] = directory.staff_attendance(person)
            if has_permission(actor, "hr.staff_summary"):
                record("read_sensitive", "hr.staff_payroll", person.pk)
                payroll = directory.staff_payroll(person)
                if payroll is not None:
                    data["staff_payroll"] = payroll
        return Response(DirectoryDetail(data).data)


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


class LinkDirectoryInput(InputSerializer):
    source_id = serializers.UUIDField()
    primary_id = serializers.UUIDField()


class LinkDirectoryResult(InputSerializer):
    id = serializers.UUIDField()


class DirectoryLinkView(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "people.write"

    def check_directory(self, request: Request, kind: str) -> None:
        code = GRANTS.get(kind)
        if code is None:
            raise NotFound()
        if not has_permission(cast(User, request.user), code):
            raise PermissionDenied()


class LinkDirectory(DirectoryLinkView):
    @extend_schema(request=LinkDirectoryInput, responses={200: LinkDirectoryResult})
    def post(self, request: Request, kind: str) -> Response:
        self.check_directory(request, kind)
        link = services.link_directory_records(kind, **data_for(LinkDirectoryInput, request))
        return Response({"id": link.pk})


class UnlinkDirectory(DirectoryLinkView):
    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, kind: str, link_id: UUID) -> Response:
        self.check_directory(request, kind)
        services.unlink_directory_records(kind, link_id)
        return Response(status=204)


class StaffQualifications(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "people.write"

    @extend_schema(request=StaffQualificationInput, responses={200: StaffQualificationOutput})
    def post(self, request: Request, person_id: UUID) -> Response:
        values = data_for(StaffQualificationInput, request)
        result = add_qualification(person_id, **values)
        return Response(StaffQualificationOutput(result).data)


class StaffQualificationDetail(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "people.write"

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, person_id: UUID, qualification_id: UUID) -> Response:
        void_qualification(person_id, qualification_id)
        return Response(status=204)


class StaffAccountInput(InputSerializer):
    identifier = serializers.CharField(max_length=254, allow_blank=True)


class StaffAccount(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "people.write"

    @extend_schema(request=StaffAccountInput, responses={204: None})
    def post(self, request: Request, person_id: UUID) -> Response:
        if not has_permission(cast(User, request.user), "users.read"):
            raise PermissionDenied()
        set_staff_membership(person_id, **data_for(StaffAccountInput, request))
        return Response(status=204)
