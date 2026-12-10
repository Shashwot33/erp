from typing import Any
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.views import IdOutput
from packs.school.admissions import services
from packs.school.admissions.models import ApplicationForm, Inquiry
from packs.school.students.views import EnrollmentAddressInput, EnrollmentGuardianInput


class InquiryInput(InputSerializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    contact = serializers.CharField(max_length=254)
    notes = serializers.CharField(default="", allow_blank=True, max_length=5000)


class InquiryOutput(serializers.ModelSerializer[Inquiry]):
    application_id = serializers.SerializerMethodField()

    def get_application_id(self, obj: Inquiry) -> UUID | None:
        application = obj.application_set.filter(is_void=False).first()
        return application.pk if application else None

    class Meta:
        model = Inquiry
        fields = ("id", "first_name", "last_name", "contact", "stage", "notes", "application_id")


class Inquiries(generics.ListCreateAPIView[Inquiry]):
    permission_classes = [RequiresPermission]
    permission_code = "school.admissions.manage"
    serializer_class = InquiryOutput

    def get_queryset(self) -> QuerySet[Inquiry]:
        return Inquiry.objects.filter(is_void=False).order_by("-created_at", "id")

    @extend_schema(request=InquiryInput, responses={201: InquiryOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        row = services.new_inquiry(**data_for(InquiryInput, request))
        return Response(InquiryOutput(row).data, status=201)


class FormInput(InputSerializer):
    name = serializers.CharField(max_length=150)
    schema = serializers.DictField()


class FormOutput(serializers.ModelSerializer[ApplicationForm]):
    class Meta:
        model = ApplicationForm
        fields = ("id", "name", "schema")


class Forms(generics.ListCreateAPIView[ApplicationForm]):
    permission_classes = [RequiresPermission]
    permission_code = "school.admissions.manage"
    serializer_class = FormOutput

    def get_queryset(self) -> QuerySet[ApplicationForm]:
        return ApplicationForm.objects.filter(is_void=False).order_by("name", "id")

    @extend_schema(request=FormInput, responses={201: FormOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        form = ApplicationForm.objects.create(**data_for(FormInput, request))
        return Response(FormOutput(form).data, status=201)


class ApplicationInput(InputSerializer):
    inquiry_id = serializers.UUIDField()
    form_id = serializers.UUIDField()
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    fields = serializers.DictField()  # type: ignore[assignment]


class Applications(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.admissions.manage"

    @extend_schema(request=ApplicationInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        application = services.submit_application(**data_for(ApplicationInput, request))
        return Response({"id": application.pk}, status=201)


class AdmissionDecisionInput(InputSerializer):
    accepted = serializers.BooleanField()
    reason = serializers.CharField(max_length=300, default="", allow_blank=True)


class AdmissionDecide(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.admissions.manage"

    @extend_schema(request=AdmissionDecisionInput, responses={201: IdOutput})
    def post(self, request: Request, application_id: UUID) -> Response:
        result = services.decide_admission(
            application_id, **data_for(AdmissionDecisionInput, request)
        )
        return Response({"id": result.pk}, status=201)


class AdmitInput(InputSerializer):
    guardian = EnrollmentGuardianInput(required=False)
    address = EnrollmentAddressInput(required=False)


class Admit(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.admissions.manage"

    @extend_schema(request=AdmitInput, responses={201: IdOutput})
    def post(self, request: Request, application_id: UUID) -> Response:
        student = services.admit(application_id, **data_for(AdmitInput, request)).student
        return Response({"id": student.pk}, status=201)
