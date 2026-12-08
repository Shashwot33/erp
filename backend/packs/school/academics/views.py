from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.models import AcademicYear, Section, Subject
from packs.school.academics.services import (
    assign_teacher,
    configure_slot,
    configure_subject,
    create_class,
    create_year,
)


class YearInput(InputSerializer):
    name = serializers.CharField(max_length=100)
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()
    calendar = serializers.ChoiceField(choices=["AD", "BS"])
    active = serializers.BooleanField(default=True)


class IdOutput(InputSerializer):
    id = serializers.UUIDField()


class YearOutput(serializers.ModelSerializer[AcademicYear]):
    class Meta:
        model = AcademicYear
        fields = ("id", "name", "starts_on", "ends_on", "active", "calendar")


class Years(generics.ListCreateAPIView[AcademicYear]):
    permission_classes = [RequiresPermission]
    permission_code = "school.academics.manage"
    serializer_class = YearOutput

    def get_queryset(self) -> QuerySet[AcademicYear]:
        return AcademicYear.objects.filter(is_void=False).order_by("-starts_on", "id")

    @extend_schema(request=YearInput, responses={201: YearOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        year = create_year(**data_for(YearInput, request))
        return Response(YearOutput(year).data, status=201)


class ClassroomInput(InputSerializer):
    program = serializers.CharField(max_length=100)
    name = serializers.CharField(max_length=100)
    order = serializers.IntegerField(min_value=1, max_value=1000)
    sections = serializers.ListField(
        child=serializers.CharField(max_length=50), min_length=1, max_length=40
    )


class SectionOutput(serializers.ModelSerializer[Section]):
    class_name = serializers.CharField(source="classroom.name")

    class Meta:
        model = Section
        fields = ("id", "name", "classroom_id", "class_name")


class Sections(generics.ListCreateAPIView[Section]):
    permission_classes = [RequiresPermission]
    permission_code = "school.academics.manage"
    serializer_class = SectionOutput

    def get_queryset(self) -> QuerySet[Section]:
        return (
            Section.objects.filter(is_void=False, classroom__is_void=False)
            .select_related("classroom")
            .order_by("classroom__order", "name", "id")
        )

    @extend_schema(request=ClassroomInput, responses={201: IdOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        room = create_class(**data_for(ClassroomInput, request))
        return Response({"id": room.pk}, status=201)


class AssignmentInput(InputSerializer):
    member_id = serializers.UUIDField()
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    subject_id = serializers.UUIDField()


class Assignments(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.academics.manage"

    @extend_schema(request=AssignmentInput, responses={201: IdOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        result = assign_teacher(**data_for(AssignmentInput, request))
        return Response({"id": result.pk}, status=201)


class SubjectInput(InputSerializer):
    classroom_id = serializers.UUIDField()
    name = serializers.CharField(max_length=100)
    code = serializers.SlugField(max_length=50)


class SubjectOutput(serializers.ModelSerializer[Subject]):
    class Meta:
        model = Subject
        fields = ("id", "name", "code")


class Subjects(generics.ListCreateAPIView[Subject]):
    permission_classes = [RequiresPermission]
    permission_code = "school.academics.manage"
    serializer_class = SubjectOutput

    def get_queryset(self) -> QuerySet[Subject]:
        return Subject.objects.filter(is_void=False).order_by("code", "id")

    @extend_schema(request=SubjectInput, responses={201: SubjectOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        subject = configure_subject(**data_for(SubjectInput, request))
        return Response(SubjectOutput(subject).data, status=201)


class SlotInput(InputSerializer):
    assignment_id = serializers.UUIDField()
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    starts_at = serializers.TimeField()
    ends_at = serializers.TimeField()


class TimetableSlots(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.academics.manage"

    @extend_schema(request=SlotInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        slot = configure_slot(**data_for(SlotInput, request))
        return Response({"id": slot.pk}, status=201)
