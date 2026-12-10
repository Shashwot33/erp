from typing import Any, cast
from uuid import UUID

from django.core.files.storage import storages
from django.db import transaction
from django.db.models import QuerySet
from django.http import Http404, HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.people.services import add_address
from kernel.rbac.permissions import RequiresPermission
from kernel.rbac.services import has_permission
from kernel.tenancy.context import tenant_id
from rest_framework import generics, serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.views import IdOutput
from packs.school.students import accounts, analytics, id_cards, records, selectors, services
from packs.school.students.documents import attach_document, certificate_key, expiring_documents
from packs.school.students.imports import import_students
from packs.school.students.models import (
    GuardianLink,
    StudentDocument,
    StudentProfile,
    TransferCertificate,
)
from packs.school.students.tasks import generate_transfer_pdf
from packs.school.transport import selectors as transport_selectors
from packs.school.wallet import selectors as wallet_selectors


class StudentOutput(serializers.ModelSerializer[StudentProfile]):
    first_name = serializers.CharField(source="person.first_name", read_only=True)
    last_name = serializers.CharField(source="person.last_name", read_only=True)
    dob = serializers.DateField(source="person.dob", read_only=True)
    school_email = serializers.CharField(
        source="person.mailbox.address", read_only=True, default=None
    )

    class Meta:
        model = StudentProfile
        fields = (
            "id",
            "person_id",
            "number",
            "status",
            "first_name",
            "last_name",
            "dob",
            "school_email",
        )


class EnrollmentGuardianInput(InputSerializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    email = serializers.EmailField(default="", allow_blank=True)
    phone = serializers.CharField(max_length=16, default="", allow_blank=True)


class EnrollmentAddressInput(InputSerializer):
    district_id = serializers.IntegerField(min_value=1)
    palika = serializers.CharField(max_length=150)
    ward = serializers.IntegerField(min_value=1, max_value=32767)
    tole = serializers.CharField(max_length=150, default="", allow_blank=True)


class StudentInput(InputSerializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    dob = serializers.DateField(required=False, allow_null=True)
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    email = serializers.EmailField(default="", allow_blank=True)
    phone = serializers.CharField(max_length=16, default="", allow_blank=True)
    guardian = EnrollmentGuardianInput(required=False)
    address = EnrollmentAddressInput(required=False)


class StudentFilter(InputSerializer):
    q = serializers.CharField(max_length=100, default="", allow_blank=True)
    status = serializers.ChoiceField(choices=StudentProfile.Status.choices, required=False)
    section = serializers.UUIDField(required=False)


class StudentList(generics.ListCreateAPIView[StudentProfile]):
    permission_classes = [RequiresPermission]
    serializer_class = StudentOutput

    @property
    def permission_code(self) -> str:
        return "school.students.manage" if self.request.method == "POST" else "school.students.read"

    def get_queryset(self) -> QuerySet[StudentProfile]:
        if getattr(self, "swagger_fake_view", False):
            return StudentProfile.objects.none()
        params = StudentFilter(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        data = params.validated_data
        return selectors.student_list(
            cast(User, self.request.user),
            term=data.get("q", ""),
            status=data.get("status", ""),
            section=str(data["section"]) if "section" in data else "",
        )

    @extend_schema(parameters=[StudentFilter])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "school_students.studentprofile")
        return super().get(request, *args, **kwargs)

    @extend_schema(request=StudentInput, responses={201: StudentOutput})
    @transaction.atomic
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        values = data_for(StudentInput, request)
        year, section = values.pop("year_id"), values.pop("section_id")
        email, phone = values.pop("email"), values.pop("phone")
        guardian = values.pop("guardian", None)
        address = values.pop("address", None)
        profile = services.register_student(values, year_id=year, section_id=section)
        if address is not None:
            add_address(profile.person_id, address)
        accounts.attach_student(profile, email=email, phone=phone)
        if guardian:
            accounts.attach_guardian(profile, guardian)
        return Response(StudentOutput(profile).data, status=201)


class StudentDetail(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.read"

    @extend_schema(responses=StudentOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        profile = selectors.visible_students(cast(User, request.user)).get(pk=student_id)
        record("read_sensitive", "school_students.studentprofile", student_id)
        return Response(StudentOutput(profile).data)


class RecordExamOutput(InputSerializer):
    name = serializers.CharField()
    score_basis_points = serializers.IntegerField()
    published_on = serializers.DateField()


class RecordHistoryOutput(InputSerializer):
    action = serializers.CharField()
    at = serializers.DateTimeField()


class RiderProposalOutput(InputSerializer):
    bus = serializers.CharField()
    stop = serializers.CharField()


class StudentRecordOutput(InputSerializer):
    academic_year = serializers.CharField(allow_null=True)
    section = serializers.CharField(allow_null=True)
    class_name = serializers.CharField(allow_null=True)
    attendance = serializers.DictField(child=serializers.IntegerField(), allow_null=True)
    fee_balance_paisa = serializers.CharField(allow_null=True)
    results = RecordExamOutput(many=True)
    history = RecordHistoryOutput(many=True)
    can_manage_wallet_card = serializers.BooleanField()
    can_manage_wallet_daily_limit = serializers.BooleanField()
    can_manage_wallet_credit_limit = serializers.BooleanField()
    can_print_id = serializers.BooleanField()
    can_view_analytics = serializers.BooleanField()
    onboarding_status = serializers.ChoiceField(
        choices=("pending", "retrying", "processed"), allow_null=True
    )
    transport_proposal = RiderProposalOutput(allow_null=True)


class StudentRecord(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.read"

    @extend_schema(responses=StudentRecordOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        user = cast(User, request.user)
        profile = selectors.visible_students(user).get(pk=student_id)
        summary = records.student_record(user, profile)
        summary["onboarding_status"] = (
            selectors.onboarding_status(student_id)
            if has_permission(user, "school.students.manage")
            else None
        )
        summary["transport_proposal"] = (
            transport_selectors.pending_proposal(student_id)
            if has_permission(user, "school.transport.manage")
            else None
        )
        summary["can_view_analytics"] = (
            has_permission(user, "school.analytics.student") and analytics.enabled()
        )
        summary["can_print_id"] = (
            profile.status == StudentProfile.Status.ACTIVE
            and has_permission(user, "school.students.print_id")
            and id_cards.enabled()
        )
        summary["can_manage_wallet_card"] = (
            has_permission(user, "school.wallet.card_manage")
            and profile.status == StudentProfile.Status.ACTIVE
            and wallet_selectors.enabled()
            and wallet_selectors.wallet_for(profile) is not None
        )
        summary["can_manage_wallet_daily_limit"] = (
            summary["can_manage_wallet_card"] and wallet_selectors.spending_limits_enabled()
        )
        summary["can_manage_wallet_credit_limit"] = (
            summary["can_manage_wallet_card"] and wallet_selectors.credit_limits_enabled()
        )
        record("read_sensitive", "school_students.studentprofile", student_id)
        return Response(StudentRecordOutput(summary).data)


class StudentAttendanceTrend(InputSerializer):
    month = serializers.DateField()
    status = serializers.CharField()
    total = serializers.IntegerField()


class StudentExamTrend(InputSerializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    published_on = serializers.DateField()
    score_basis_points = serializers.IntegerField()


class StudentProgressOutput(InputSerializer):
    attendance = StudentAttendanceTrend(many=True)
    results = StudentExamTrend(many=True)
    homework_assigned = serializers.IntegerField()
    homework_submitted = serializers.IntegerField()


class StudentProgress(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.analytics.student"

    @extend_schema(responses=StudentProgressOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        if not analytics.enabled():
            raise Http404
        profile = selectors.visible_students(cast(User, request.user)).get(pk=student_id)
        record("read_sensitive", "school_students.progress", profile.pk)
        return Response(
            StudentProgressOutput(analytics.student_progress(profile)).data,
            headers={"Cache-Control": "no-store"},
        )


class StudentIdCardsInput(InputSerializer):
    student_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=40)
    layout = serializers.ChoiceField(choices=("card", "sheet"), default="card")
    language = serializers.ChoiceField(choices=("en", "ne"), default="en")


class StudentIdCards(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.print_id"

    @extend_schema(
        request=StudentIdCardsInput, responses={(200, "application/pdf"): OpenApiTypes.BINARY}
    )
    def post(self, request: Request) -> HttpResponse:
        content = id_cards.student_cards(**data_for(StudentIdCardsInput, request))
        return HttpResponse(
            content,
            content_type="application/pdf",
            headers={
                "Content-Disposition": 'attachment; filename="student-id-cards.pdf"',
                "Cache-Control": "no-store",
            },
        )


class StudentDepartureInput(InputSerializer):
    status = serializers.ChoiceField(choices=("transferred", "graduated", "dropped"))


class StudentDeparture(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.manage"

    @extend_schema(request=StudentDepartureInput, responses=StudentOutput)
    def post(self, request: Request, student_id: UUID) -> Response:
        student = services.end_enrollment(
            student_id, data_for(StudentDepartureInput, request)["status"]
        )
        return Response(StudentOutput(student).data)


class ImportInput(InputSerializer):
    file = serializers.FileField()
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    dry_run = serializers.BooleanField(default=True)


class ImportOutput(InputSerializer):
    valid_rows = serializers.IntegerField()
    created = serializers.IntegerField()
    errors = serializers.ListField(child=serializers.DictField())  # type: ignore[assignment]
    dry_run = serializers.BooleanField()


class StudentImport(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.manage"
    parser_classes = [MultiPartParser]

    @extend_schema(request={"multipart/form-data": ImportInput}, responses=ImportOutput)
    def post(self, request: Request) -> Response:
        return Response(import_students(**data_for(ImportInput, request)))


class PromotionInput(InputSerializer):
    source_id = serializers.UUIDField()
    target_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    next_section_id = serializers.UUIDField()
    excluded = serializers.ListField(child=serializers.UUIDField(), default=list, max_length=1000)
    preview = serializers.BooleanField(default=True)


class PromotionOutput(InputSerializer):
    id = serializers.UUIDField(required=False)
    eligible = serializers.ListField(child=serializers.UUIDField(), required=False)
    skipped = serializers.ListField(child=serializers.UUIDField(), required=False)


class Promotion(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.manage"

    @extend_schema(request=PromotionInput, responses=PromotionOutput)
    def post(self, request: Request) -> Response:
        data = data_for(PromotionInput, request)
        if data.pop("preview"):
            data.pop("next_section_id")
            return Response(services.promotion_preview(**data))
        batch = services.promote(**data)
        return Response({"id": batch.pk})


class RollbackPromotion(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.manage"

    @extend_schema(request=None, responses=IdOutput)
    def post(self, request: Request, batch_id: UUID) -> Response:
        batch = services.rollback_promotion(batch_id)
        return Response({"id": batch.pk})


class GuardianInput(InputSerializer):
    person_id = serializers.UUIDField()
    membership_id = serializers.UUIDField(required=False)
    primary = serializers.BooleanField(default=False)
    can_pickup = serializers.BooleanField(default=False)


class GuardianOutput(serializers.ModelSerializer[GuardianLink]):
    first_name = serializers.CharField(source="relation.person.first_name")
    last_name = serializers.CharField(source="relation.person.last_name")

    class Meta:
        model = GuardianLink
        fields = ("id", "first_name", "last_name", "is_primary", "can_pickup")


class Guardians(APIView):
    permission_classes = [RequiresPermission]

    @property
    def permission_code(self) -> str:
        return "school.students.manage"

    @extend_schema(responses=GuardianOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        rows = GuardianLink.objects.filter(student_id=student_id, is_void=False).select_related(
            "relation__person"
        )
        record("read_sensitive", "school_students.guardianlink", student_id)
        return Response(GuardianOutput(rows, many=True).data)

    @extend_schema(request=GuardianInput, responses={201: GuardianOutput})
    def post(self, request: Request, student_id: UUID) -> Response:
        row = services.link_guardian(student_id, **data_for(GuardianInput, request))
        return Response(GuardianOutput(row).data, status=201)


class DocumentOutput(serializers.ModelSerializer[StudentDocument]):
    class Meta:
        model = StudentDocument
        fields = ("id", "file_id", "title", "kind", "expires_on")


class DocumentInput(InputSerializer):
    file_id = serializers.UUIDField()
    title = serializers.CharField(max_length=150)
    kind = serializers.SlugField(max_length=40, default="", allow_blank=True)
    expires_on = serializers.DateField(default=None, allow_null=True)


class DocumentWatchInput(InputSerializer):
    days = serializers.IntegerField(default=30, min_value=0, max_value=365)


class WatchedDocumentOutput(DocumentOutput):
    student_id = serializers.UUIDField(read_only=True)
    student_number = serializers.CharField(source="student.number")
    first_name = serializers.CharField(source="student.person.first_name")
    last_name = serializers.CharField(source="student.person.last_name")

    class Meta:
        model = StudentDocument
        fields = (
            *DocumentOutput.Meta.fields,
            "student_id",
            "student_number",
            "first_name",
            "last_name",
        )


class DocumentWatch(generics.ListAPIView[StudentDocument]):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.manage"
    serializer_class = WatchedDocumentOutput

    def get_queryset(self) -> QuerySet[StudentDocument]:
        if getattr(self, "swagger_fake_view", False):
            return StudentDocument.objects.none()
        filters = DocumentWatchInput(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return expiring_documents(filters.validated_data["days"])

    @extend_schema(parameters=[DocumentWatchInput])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "school_students.document_watch")
        return super().get(request, *args, **kwargs)


class Documents(APIView):
    permission_classes = [RequiresPermission]

    @property
    def permission_code(self) -> str:
        return "school.students.manage" if self.request.method == "POST" else "school.students.read"

    @extend_schema(responses=DocumentOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        user = cast(User, request.user)
        student = selectors.visible_students(user).get(pk=student_id)
        rows = StudentDocument.objects.filter(student=student, is_void=False, file__is_void=False)
        if not has_permission(user, "school.students.manage"):
            rows = rows.filter(kind__in=("", "certificate"))
        record("read_sensitive", "school_students.studentdocument", student_id)
        return Response(DocumentOutput(rows, many=True).data)

    @extend_schema(request=DocumentInput, responses={200: DocumentOutput})
    def post(self, request: Request, student_id: UUID) -> Response:
        document = attach_document(
            cast(User, request.user), student_id, **data_for(DocumentInput, request)
        )
        return Response(DocumentOutput(document).data)


class TransferInput(InputSerializer):
    reason = serializers.CharField(max_length=150)


class TransferOutput(IdOutput):
    url = serializers.URLField()


class TransferPdf(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.students.manage"

    @extend_schema(request=TransferInput, responses={200: TransferOutput, 202: None})
    def post(self, request: Request, student_id: UUID) -> Response:
        StudentProfile.objects.get(pk=student_id, is_void=False)
        reason = data_for(TransferInput, request)["reason"]
        certificate = (
            TransferCertificate.objects.filter(
                student_id=student_id,
                file__key=certificate_key(student_id, reason),
                is_void=False,
            )
            .select_related("file")
            .first()
        )
        if certificate:
            return Response(
                {"id": certificate.pk, "url": storages["downloads"].url(certificate.file.key)}
            )
        tenant = tenant_id()
        user = cast(User, request.user)
        transaction.on_commit(
            lambda: generate_transfer_pdf.delay(str(tenant), str(user.pk), str(student_id), reason)
        )
        return Response(status=202)
