from collections.abc import Iterable
from datetime import date
from typing import cast
from uuid import UUID

from django.db.models import Count
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from kernel.rbac.services import has_permission
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.models import TeacherAssignment
from packs.school.academics.views import IdOutput
from packs.school.attendance import services
from packs.school.attendance.adapters import FakeAttendanceDevice
from packs.school.attendance.models import AttendanceRecord
from packs.school.students.selectors import visible_students


class ScopeInput(InputSerializer):
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    day = serializers.DateField()
    period = serializers.SlugField(max_length=40, default="", allow_blank=True)


class MarkInput(InputSerializer):
    enrollment_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=AttendanceRecord.Status.choices)


class MarkingInput(ScopeInput):
    marks = MarkInput(many=True, max_length=500)  # type: ignore[call-arg]


class CountOutput(InputSerializer):
    count = serializers.IntegerField()


class RosterRow(IdOutput):
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    status = serializers.CharField(allow_blank=True)
    mark_source = serializers.CharField(allow_blank=True)


class Roster(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.attendance.mark"

    @extend_schema(request=ScopeInput, responses=RosterRow(many=True))
    def post(self, request: Request) -> Response:
        data = data_for(ScopeInput, request)
        enrollments = services.attendance_enrollments(
            cast(User, request.user),
            data["year_id"],
            data["section_id"],
        )
        marks = {
            enrollment_id: (status, source)
            for enrollment_id, status, source in AttendanceRecord.objects.filter(
                enrollment_id__in=[row.pk for row in enrollments],
                day=data["day"],
                period=data["period"],
                is_void=False,
            ).values_list("enrollment_id", "status", "source")
        }
        return Response(
            [
                {
                    "id": row.pk,
                    "first_name": row.student.person.first_name,
                    "last_name": row.student.person.last_name,
                    "status": marks.get(row.pk, ("", ""))[0],
                    "mark_source": marks.get(row.pk, ("", ""))[1],
                }
                for row in enrollments
            ]
        )


class Mark(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.attendance.mark"

    @extend_schema(request=MarkingInput, responses=CountOutput)
    def post(self, request: Request) -> Response:
        data = data_for(MarkingInput, request)
        marks = {row["enrollment_id"]: row["status"] for row in data.pop("marks")}
        return Response(
            {
                "count": services.mark_attendance(
                    **data,
                    user=cast(User, request.user),
                    marks=marks,
                )
            }
        )


class ScopeOutput(InputSerializer):
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    year = serializers.CharField()
    section = serializers.CharField()


class Scopes(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.attendance.mark"

    @extend_schema(responses=ScopeOutput(many=True))
    def get(self, request: Request) -> Response:
        user = cast(User, request.user)
        from packs.school.students.models import Enrollment

        data: Iterable[tuple[UUID, UUID, str, str, str]]
        if has_permission(user, "school.attendance.manage"):
            data = (
                Enrollment.objects.filter(
                    is_void=False,
                    academic_year__active=True,
                )
                .values_list(
                    "academic_year_id",
                    "section_id",
                    "academic_year__name",
                    "section__classroom__name",
                    "section__name",
                )
                .distinct()
            )
        else:
            data = (
                TeacherAssignment.objects.filter(
                    teacher=user,
                    is_void=False,
                    academic_year__active=True,
                )
                .values_list(
                    "academic_year_id",
                    "section_id",
                    "academic_year__name",
                    "section__classroom__name",
                    "section__name",
                )
                .distinct()
            )
        return Response(
            [
                {
                    "year_id": year_id,
                    "section_id": section_id,
                    "year": year,
                    "section": f"{class_name} · {section}",
                }
                for year_id, section_id, year, class_name, section in data
            ]
        )


class DeviceInput(InputSerializer):
    event_id = serializers.CharField(max_length=100)
    enrollment_id = serializers.UUIDField()
    day = serializers.DateField()


class DeviceEventPush(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.attendance.manage"

    @extend_schema(request=DeviceInput, responses=IdOutput)
    def post(self, request: Request) -> Response:
        values = data_for(DeviceInput, request)
        event = FakeAttendanceDevice().parse({key: str(value) for key, value in values.items()})
        row = services.record_device_event(
            cast(User, request.user), event.event_id, event.enrollment_id, event.day
        )
        return Response({"id": row.pk})


class StudentLeaveInput(InputSerializer):
    enrollment_id = serializers.UUIDField()
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()
    reason = serializers.CharField(max_length=300)


class Leave(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.read"

    @extend_schema(request=StudentLeaveInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        row = services.file_leave(
            user=cast(User, request.user), **data_for(StudentLeaveInput, request)
        )
        return Response({"id": row.pk}, status=201)


class MonthInput(InputSerializer):
    month = serializers.DateField()
    minimum_absences = serializers.IntegerField(min_value=0, default=0)


class MonthRow(InputSerializer):
    student_id = serializers.UUIDField()
    name = serializers.CharField()
    counts = serializers.DictField(child=serializers.IntegerField())


class Monthly(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.read"

    @extend_schema(request=MonthInput, responses=MonthRow(many=True))
    def post(self, request: Request) -> Response:
        data = data_for(MonthInput, request)
        month: date = data["month"]
        students = visible_students(cast(User, request.user))
        rows = (
            AttendanceRecord.objects.filter(
                enrollment__student_id__in=students.values("pk"),
                is_void=False,
                period="",
                day__year=month.year,
                day__month=month.month,
                enrollment__is_void=False,
            )
            .values(
                "enrollment__student_id",
                "enrollment__student__person__first_name",
                "enrollment__student__person__last_name",
                "status",
            )
            .annotate(total=Count("pk"))
            .order_by("enrollment__student_id")
        )
        result: dict[UUID, dict[str, object]] = {}
        for row in rows:
            student_id = row["enrollment__student_id"]
            name = (
                f"{row['enrollment__student__person__first_name']} "
                f"{row['enrollment__student__person__last_name']}"
            )
            values = result.setdefault(
                student_id, {"student_id": student_id, "name": name, "counts": {}}
            )
            cast(dict[str, int], values["counts"])[row["status"]] = row["total"]
        record("read_sensitive", "school_attendance.monthly")
        return Response(
            [
                row
                for row in result.values()
                if cast(dict[str, int], row["counts"]).get("absent", 0) >= data["minimum_absences"]
            ]
        )
