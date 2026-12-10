from datetime import date
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from django.core.files.storage import storages
from django.db import transaction
from django.http import HttpResponse
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import Membership, User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.files.models import FileAsset
from kernel.rbac.permissions import RequiresPermission
from kernel.tenancy.context import tenant_id
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from shared.finance.credit_gateways import GatewayUnavailable
from shared.finance.documents import read_document
from shared.finance.selectors import posted_invoice_details
from shared.finance.serializers import PaymentOutput
from shared.finance.tasks import generate_finance_pdf
from shared.notify.selectors import delivery_preferences
from shared.notify.services import set_delivery_preferences
from shared.reports.exports import csv_response

from packs.school.academics.models import TeacherAssignment
from packs.school.academics.views import IdOutput
from packs.school.attendance.services import file_leave
from packs.school.exams.exports import result_asset_key
from packs.school.exams.models import MarksheetTemplate
from packs.school.exams.tasks import generate_marksheet
from packs.school.exams.views import ResultOutput
from packs.school.fees.selectors import due_bills, monthly_fee_details
from packs.school.fees.services import start_checkout
from packs.school.fees.views import BillOutput, CheckoutInput, CheckoutOutput
from packs.school.gate import selectors as gate_selectors
from packs.school.gate.models import BiometricConsent
from packs.school.gate.services import set_consent
from packs.school.homework import selectors as homework_selectors
from packs.school.homework.models import Homework, Submission
from packs.school.homework.services import (
    mark_paper_submission,
    publish_submission_review,
    submit_homework,
)
from packs.school.notices.models import Notice
from packs.school.portal import selectors, services
from packs.school.portal.models import Thread, ThreadMessage
from packs.school.shop.statements import WalletStatement, wallet_statement
from packs.school.students.models import StudentProfile
from packs.school.students.views import StudentOutput
from packs.school.transport import selectors as transport_selectors
from packs.school.wallet import selectors as wallet_selectors
from packs.school.wallet.credit_payments import (
    available_providers,
    confirm_credit_checkout,
    start_credit_checkout,
)
from packs.school.wallet.models import WalletCreditCheckout
from packs.school.wallet.views import TopupOutput


class FamilyView(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.portal.read"

    def selected(self, request: Request, student_id: UUID) -> Any:
        return selectors.child(cast(User, request.user), student_id)


class FamilyConsentInput(InputSerializer):
    granted = serializers.BooleanField()


class FamilyConsentOutput(FamilyConsentInput):
    available = serializers.BooleanField()


class FamilyConsent(FamilyView):
    @extend_schema(responses=FamilyConsentOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        user = cast(User, request.user)
        guardian = gate_selectors.primary_guardians(user, student.pk).exists()
        granted = (
            guardian
            and BiometricConsent.objects.filter(
                student=student, guardian=user, granted=True, is_void=False
            ).exists()
        )
        available = guardian and (granted or gate_selectors.enabled("school-biometric-consent"))
        if available:
            record("read_sensitive", "school_gate.biometric_consent", student.pk)
        return Response(
            {"available": available, "granted": granted}, headers={"Cache-Control": "no-store"}
        )

    @extend_schema(request=FamilyConsentInput, responses=FamilyConsentOutput)
    def post(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        values = data_for(FamilyConsentInput, request)
        if values["granted"] and not gate_selectors.enabled("school-biometric-consent"):
            raise PermissionDenied()
        consent = set_consent(cast(User, request.user), student.pk, **values)
        return Response(
            {
                "available": gate_selectors.enabled("school-biometric-consent"),
                "granted": consent.granted,
            }
        )


class FamilyBusOutput(InputSerializer):
    bus = serializers.CharField(allow_null=True)
    stop = serializers.CharField(allow_null=True)
    active = serializers.BooleanField()
    seen_at = serializers.DateTimeField(allow_null=True)
    latitude = serializers.CharField(allow_null=True)
    longitude = serializers.CharField(allow_null=True)


class FamilyBus(FamilyView):
    @extend_schema(responses=FamilyBusOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        rider = (
            transport_selectors.rider_for(student)
            if transport_selectors.enabled() and student.status == StudentProfile.Status.ACTIVE
            else None
        )
        if rider is None:
            return Response(
                {
                    "bus": None,
                    "stop": None,
                    "active": False,
                    "seen_at": None,
                    "latitude": None,
                    "longitude": None,
                }
            )
        trip = transport_selectors.active_trip(rider.bus).first()
        record("read_sensitive", "school_transport.family_position", rider.bus_id)
        data = {
            "bus": rider.bus.name,
            "stop": rider.stop,
            "active": trip is not None,
            "seen_at": trip.seen_at if trip else None,
            "latitude": trip.latitude if trip else None,
            "longitude": trip.longitude if trip else None,
        }
        return Response(FamilyBusOutput(data).data)


class FamilyWalletOutput(InputSerializer):
    enabled = serializers.BooleanField()
    balance_tokens = serializers.CharField()
    outstanding_credit_tokens = serializers.CharField()
    outstanding_credit_paisa = serializers.CharField()
    topups = TopupOutput(many=True)
    can_edit_daily_limit = serializers.BooleanField()
    can_edit_credit_limit = serializers.BooleanField()


class FamilyWallet(FamilyView):
    @extend_schema(responses=FamilyWalletOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        if not wallet_selectors.enabled():
            return Response(
                {
                    "enabled": False,
                    "balance_tokens": "0",
                    "outstanding_credit_tokens": "0",
                    "outstanding_credit_paisa": "0",
                    "topups": [],
                    "can_edit_daily_limit": False,
                    "can_edit_credit_limit": False,
                }
            )
        record("read_sensitive", "school_wallet.wallet", student.pk)
        wallet = wallet_selectors.wallet_for(student)
        if wallet is None:
            return Response(
                {
                    "enabled": True,
                    "balance_tokens": "0",
                    "outstanding_credit_tokens": "0",
                    "outstanding_credit_paisa": "0",
                    "topups": [],
                    "can_edit_daily_limit": False,
                    "can_edit_credit_limit": False,
                }
            )
        history = TopupOutput(wallet_selectors.recent_topups(wallet), many=True)
        credit = wallet_selectors.outstanding_credit(wallet)
        daily_enabled = wallet_selectors.spending_limits_enabled()
        credit_enabled = wallet_selectors.credit_limits_enabled()
        guardian = (
            (daily_enabled or credit_enabled)
            and student.status == StudentProfile.Status.ACTIVE
            and gate_selectors.primary_guardians(cast(User, request.user), student.pk).exists()
        )
        return Response(
            {
                "enabled": True,
                "balance_tokens": str(wallet.balance_tokens),
                "outstanding_credit_tokens": str(credit.tokens),
                "outstanding_credit_paisa": str(credit.paisa),
                "topups": history.data,
                "can_edit_daily_limit": guardian and daily_enabled,
                "can_edit_credit_limit": guardian and credit_enabled,
            }
        )


class WalletStatementFilter(InputSerializer):
    date = serializers.DateField(required=False)


class WalletStatementLineOutput(InputSerializer):
    date = serializers.DateField()
    shop = serializers.CharField()
    item = serializers.CharField()
    quantity = serializers.IntegerField()
    unit_price_paisa = serializers.CharField()
    total_paisa = serializers.CharField()


class PostedFeeLineOutput(InputSerializer):
    item = serializers.CharField()
    quantity = serializers.IntegerField()
    unit_price_paisa = serializers.CharField()
    discount_paisa = serializers.CharField()
    tax_paisa = serializers.CharField()
    total_paisa = serializers.CharField()
    service_day = serializers.DateField(allow_null=True)
    prepaid_paisa = serializers.CharField()


class CreditStatementLineOutput(WalletStatementLineOutput):
    credit_paisa = serializers.CharField()
    prepaid_paisa = serializers.CharField()


class PostedFeeOutput(InputSerializer):
    number = serializers.CharField()
    issued_on = serializers.DateField()
    due_on = serializers.DateField()
    total_paisa = serializers.CharField()
    paid_paisa = serializers.CharField()
    due_paisa = serializers.CharField()
    lines = PostedFeeLineOutput(many=True)


class CreditInvoiceOutput(PostedFeeOutput):
    invoice_id = serializers.UUIDField()
    payment_providers = serializers.ListField(child=serializers.CharField())


class WalletCreditInvoices(FamilyView):
    @extend_schema(responses=CreditInvoiceOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        bills = wallet_selectors.wallet_credit_bills().filter(
            wallet__student_id=student.pk, payer_id=request.user.pk
        )
        record("read_sensitive", "school_wallet.credit_bills", student.pk)
        invoices = posted_invoice_details(
            bills.values_list("invoice_id", flat=True)[:100], date.min, date.max
        )
        providers = available_providers() if invoices else []
        return Response(
            [
                CreditInvoiceOutput({**invoice, "payment_providers": providers}).data
                for invoice in invoices
            ]
        )


class CreditPaymentUnavailable(APIException):
    status_code = 503
    default_detail = _("Payment verification is temporarily unavailable.")


class CreditCheckoutInput(InputSerializer):
    provider = serializers.ChoiceField(choices=("esewa", "khalti"))


class CreditHandoffOutput(InputSerializer):
    id = serializers.UUIDField()
    url = serializers.URLField()
    form_fields = serializers.DictField(child=serializers.CharField())


class WalletCreditInvoiceCheckout(FamilyView):
    @extend_schema(request=CreditCheckoutInput, responses={201: CreditHandoffOutput})
    def post(self, request: Request, student_id: UUID, invoice_id: UUID) -> Response:
        student = self.selected(request, student_id)
        bill = wallet_selectors.wallet_credit_bills().get(
            wallet__student_id=student.pk, payer_id=request.user.pk, invoice_id=invoice_id
        )
        try:
            attempt = start_credit_checkout(
                bill, data_for(CreditCheckoutInput, request)["provider"]
            )
        except GatewayUnavailable as exc:
            raise CreditPaymentUnavailable() from exc
        return Response(
            {"id": attempt.pk, "url": attempt.handoff_url, "form_fields": attempt.handoff_fields},
            status=201,
        )


class CreditConfirmationOutput(InputSerializer):
    status = serializers.ChoiceField(choices=("pending", "paid", "closed"))


class WalletCreditConfirm(FamilyView):
    @extend_schema(request=None, responses=CreditConfirmationOutput)
    def post(self, request: Request, checkout_id: UUID) -> Response:
        attempt = WalletCreditCheckout.objects.get(
            pk=checkout_id, bill__payer_id=request.user.pk, is_void=False
        )
        try:
            result = confirm_credit_checkout(attempt.pk)
        except GatewayUnavailable as exc:
            raise CreditPaymentUnavailable() from exc
        return Response({"status": result.status})


class WalletStatementOutput(InputSerializer):
    month_bs = serializers.CharField()
    starts_on = serializers.DateField()
    ends_before = serializers.DateField()
    total_paisa = serializers.CharField()
    lines = WalletStatementLineOutput(many=True)
    credit_lines = CreditStatementLineOutput(many=True)
    credit_total_paisa = serializers.CharField()
    invoices = PostedFeeOutput(many=True)


class WalletStatementBase(FamilyView):
    def statement(self, request: Request, student_id: UUID) -> WalletStatement:
        student = self.selected(request, student_id)
        if not wallet_selectors.enabled():
            raise PermissionDenied()
        filters = WalletStatementFilter(data=request.query_params)
        filters.is_valid(raise_exception=True)
        result = wallet_statement(student, filters.validated_data.get("date"))
        record(
            "read_sensitive",
            "school_wallet.statement",
            student.pk,
            after={"month": result["month_bs"]},
        )
        return result


class WalletStatementView(WalletStatementBase):
    @extend_schema(parameters=[WalletStatementFilter], responses=WalletStatementOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        statement = self.statement(request, student_id)
        invoices = monthly_fee_details(student_id, statement["starts_on"], statement["ends_before"])
        return Response(WalletStatementOutput({**statement, "invoices": invoices}).data)


class WalletStatementCsv(WalletStatementBase):
    @extend_schema(
        parameters=[WalletStatementFilter], responses={(200, "text/csv"): OpenApiTypes.BINARY}
    )
    def get(self, request: Request, student_id: UUID) -> HttpResponse:
        result = self.statement(request, student_id)
        columns: tuple[str, ...] = (
            "date",
            "shop",
            "item",
            "quantity",
            "unit_price_paisa",
            "total_paisa",
        )
        rows = [dict(row) for row in result["lines"]]
        if result["credit_lines"]:
            columns += ("credit_paisa", "prepaid_paisa")
            rows = [
                {**row, "credit_paisa": "0", "prepaid_paisa": row["total_paisa"]} for row in rows
            ] + [dict(row) for row in result["credit_lines"]]
        return csv_response(f"wallet-{result['month_bs']}", columns, rows)


class PortalDeliveryPreferencesInput(InputSerializer):
    sms = serializers.BooleanField()
    email = serializers.BooleanField()


class DeliveryPreferences(FamilyView):
    @extend_schema(responses=PortalDeliveryPreferencesInput)
    def get(self, request: Request) -> Response:
        user = cast(User, request.user)
        record("read_sensitive", "school_portal.delivery_preferences", user.pk)
        return Response(delivery_preferences(user.pk))

    @extend_schema(request=PortalDeliveryPreferencesInput, responses=PortalDeliveryPreferencesInput)
    def post(self, request: Request) -> Response:
        values = data_for(PortalDeliveryPreferencesInput, request)
        user = cast(User, request.user)
        set_delivery_preferences(user.pk, **values)
        return Response(delivery_preferences(user.pk))


class Children(FamilyView):
    @extend_schema(responses=StudentOutput(many=True))
    def get(self, request: Request) -> Response:
        students = selectors.children(cast(User, request.user))
        return Response(StudentOutput(students, many=True).data)


class TodayOutput(InputSerializer):
    attendance = serializers.CharField(allow_null=True)
    arrival = serializers.DateTimeField(allow_null=True)
    homework_due = serializers.IntegerField(min_value=0)


class DashboardOutput(InputSerializer):
    balance = serializers.IntegerField()
    attendance = serializers.DictField(child=serializers.IntegerField())
    notices = serializers.ListField(child=serializers.DictField())
    exams = serializers.ListField(child=serializers.DictField())
    enrollment_id = serializers.UUIDField(allow_null=True)
    today = TodayOutput()


class Dashboard(FamilyView):
    @extend_schema(responses=DashboardOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        record("read_sensitive", "school_portal.dashboard", student_id)
        return Response(selectors.dashboard(student))


class ChildBills(FamilyView):
    @extend_schema(responses=BillOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        record("read_sensitive", "school_fees.feebill", student_id)
        return Response(BillOutput(due_bills(student.pk)[:100], many=True).data)


class ChildCheckout(FamilyView):
    @extend_schema(request=CheckoutInput, responses={201: CheckoutOutput})
    def post(self, request: Request, student_id: UUID, bill_id: UUID) -> Response:
        student = self.selected(request, student_id)
        due_bills(student.pk).get(pk=bill_id)
        start = start_checkout(
            cast(User, request.user), bill_id, data_for(CheckoutInput, request)["method_id"]
        )
        return Response(
            {"id": start.pk, "amount": start.amount, "reference": start.reference}, status=201
        )


class ChildPayments(FamilyView):
    @extend_schema(responses=PaymentOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        record("read_sensitive", "finance.payment", student_id)
        return Response(PaymentOutput(selectors.payments_for(student)[:100], many=True).data)


class ChildResults(FamilyView):
    @extend_schema(responses=ResultOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        record("read_sensitive", "school_exams.result", student_id)
        return Response(ResultOutput(selectors.results_for(student)[:100], many=True).data)


class LanguageInput(InputSerializer):
    language = serializers.ChoiceField(choices=["en", "ne"], default="en")


class PortalDocument(InputSerializer):
    url = serializers.URLField()


class Receipt(FamilyView):
    @extend_schema(request=LanguageInput, responses={200: PortalDocument, 202: None})
    def post(self, request: Request, student_id: UUID, payment_id: UUID) -> Response:
        student = self.selected(request, student_id)
        payment = selectors.payments_for(student).get(pk=payment_id)
        language = data_for(LanguageInput, request)["language"]
        url = read_document("receipt", payment.pk, language)
        if url:
            return Response({"url": url})
        user, tenant = cast(User, request.user), tenant_id()
        transaction.on_commit(
            lambda: generate_finance_pdf.delay(
                str(tenant),
                str(user.pk),
                "receipt",
                str(payment.pk),
                language,
            )
        )
        return Response(status=202)


class ReportCard(FamilyView):
    @extend_schema(request=None, responses={200: PortalDocument, 202: None})
    def post(self, request: Request, student_id: UUID, result_id: UUID) -> Response:
        student = self.selected(request, student_id)
        result = selectors.results_for(student).get(pk=result_id)
        template = MarksheetTemplate.objects.filter(is_void=False).order_by("-updated_at").first()
        if template is None:
            from rest_framework.exceptions import NotFound

            raise NotFound()
        kind = "report-card"
        file = FileAsset.objects.filter(
            key=result_asset_key(result, template, kind),
            is_void=False,
            scan_status=FileAsset.ScanStatus.CLEAN,
        ).first()
        if file:
            record("read_sensitive", "files.fileasset", file.pk)
            return Response({"url": storages["downloads"].url(file.key)})
        user, tenant = cast(User, request.user), tenant_id()
        transaction.on_commit(
            lambda: generate_marksheet.delay(
                str(tenant),
                str(user.pk),
                str(result.pk),
                str(template.pk),
                kind,
            )
        )
        return Response(status=202)


class NoticeOutput(serializers.ModelSerializer[Notice]):
    class Meta:
        model = Notice
        fields = ("id", "title", "body", "published_on")


class ChildNotices(FamilyView):
    @extend_schema(responses=NoticeOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        enrollment = selectors.current_enrollment(self.selected(request, student_id))
        return Response(
            NoticeOutput(selectors.notices_for(enrollment)[:100], many=True).data
            if enrollment
            else []
        )


class HomeworkOutput(serializers.ModelSerializer[Homework]):
    subject = serializers.CharField(source="subject.name")

    class Meta:
        model = Homework
        fields: tuple[str, ...] = ("id", "title", "instructions", "due_on", "subject", "file_id")


class ChildHomeworkOutput(HomeworkOutput):
    submitted_at = serializers.DateTimeField(allow_null=True)
    submitted_late = serializers.BooleanField(allow_null=True)
    can_submit = serializers.BooleanField()
    can_submit_file = serializers.BooleanField()
    paper_received_on = serializers.DateField(allow_null=True)
    marks = serializers.DecimalField(max_digits=7, decimal_places=2, allow_null=True)
    max_marks = serializers.DecimalField(max_digits=7, decimal_places=2, allow_null=True)
    feedback = serializers.CharField(allow_null=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)

    class Meta(HomeworkOutput.Meta):
        fields = HomeworkOutput.Meta.fields + (
            "submitted_at",
            "submitted_late",
            "can_submit",
            "can_submit_file",
            "paper_received_on",
            "marks",
            "max_marks",
            "feedback",
            "reviewed_at",
        )


class ChildHomework(FamilyView):
    @extend_schema(responses=ChildHomeworkOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        student = self.selected(request, student_id)
        enrollment = selectors.current_enrollment(student)
        if enrollment is None:
            return Response([])
        record("read_sensitive", "school_homework.family_review", student.pk)
        rows = homework_selectors.with_submission(
            selectors.homework_for(enrollment),
            student,
            is_student=student.account_id == request.user.pk,
        )
        return Response(ChildHomeworkOutput(rows[:100], many=True).data)


class NotifiedHomeworkReviewOutput(serializers.ModelSerializer[Submission]):
    title = serializers.CharField(source="homework.title")
    first_name = serializers.CharField(source="student.person.first_name")
    last_name = serializers.CharField(source="student.person.last_name")

    class Meta:
        model = Submission
        fields = ("title", "first_name", "last_name", "marks", "max_marks", "feedback")


class NotifiedHomeworkReview(FamilyView):
    @extend_schema(responses=NotifiedHomeworkReviewOutput)
    def get(self, request: Request, notification_id: UUID) -> Response:
        user = cast(User, request.user)
        row = homework_selectors.notified_review(user, notification_id, selectors.children(user))
        record("read_sensitive", "school_homework.family_review", row.pk)
        return Response(
            NotifiedHomeworkReviewOutput(row).data, headers={"Cache-Control": "no-store"}
        )


class SubmissionInput(InputSerializer):
    body = serializers.CharField(max_length=10000, allow_blank=True, default="")
    attachment = serializers.FileField(required=False)


class SubmitHomework(FamilyView):
    parser_classes = [JSONParser, MultiPartParser]

    @extend_schema(
        request={"application/json": SubmissionInput, "multipart/form-data": SubmissionInput},
        responses={201: IdOutput},
    )
    def post(self, request: Request, student_id: UUID, homework_id: UUID) -> Response:
        user = cast(User, request.user)
        if self.selected(request, student_id).account_id != user.pk:
            raise PermissionDenied()
        submission = submit_homework(
            user, student_id, homework_id, **data_for(SubmissionInput, request)
        )
        return Response({"id": submission.pk}, status=201)


class HomeworkAttachment(FamilyView):
    @extend_schema(request=None, responses=PortalDocument)
    def post(self, request: Request, student_id: UUID, homework_id: UUID) -> Response:
        from rest_framework.exceptions import NotFound

        enrollment = selectors.current_enrollment(self.selected(request, student_id))
        if enrollment is None:
            raise NotFound()
        homework = selectors.homework_for(enrollment).select_related("file").get(pk=homework_id)
        asset = homework.file
        if not asset or asset.is_void or asset.scan_status != FileAsset.ScanStatus.CLEAN:
            raise NotFound()
        record("read_sensitive", "files.fileasset", asset.pk)
        return Response({"url": storages["downloads"].url(asset.key)})


class PortalLeaveInput(InputSerializer):
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()
    reason = serializers.CharField(max_length=300)


class ApplyLeave(FamilyView):
    @extend_schema(request=PortalLeaveInput, responses={201: IdOutput})
    def post(self, request: Request, student_id: UUID) -> Response:
        enrollment = selectors.current_enrollment(self.selected(request, student_id))
        if enrollment is None:
            from rest_framework.exceptions import NotFound

            raise NotFound()
        row = file_leave(
            user=cast(User, request.user),
            enrollment_id=enrollment.pk,
            **data_for(PortalLeaveInput, request),
        )
        return Response({"id": row.pk}, status=201)


class TeacherOutput(serializers.ModelSerializer[Membership]):
    class Meta:
        model = Membership
        fields = ("user_id", "display_name")


class Teachers(FamilyView):
    @extend_schema(responses=TeacherOutput(many=True))
    def get(self, request: Request, student_id: UUID) -> Response:
        rows = selectors.teachers_for(self.selected(request, student_id))
        return Response(TeacherOutput(rows, many=True).data)


class ThreadInput(InputSerializer):
    student_id = serializers.UUIDField()
    teacher_id = serializers.UUIDField()
    topic = serializers.CharField(max_length=150, source="subject")
    body = serializers.CharField(max_length=5000)


class ThreadOutput(serializers.ModelSerializer[Thread]):
    class Meta:
        model = Thread
        fields = ("id", "student_id", "teacher_id", "subject", "updated_at")


class Threads(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.portal.messages"

    @extend_schema(responses=ThreadOutput(many=True))
    def get(self, request: Request) -> Response:
        rows = selectors.threads_for(cast(User, request.user))[:100]
        return Response(ThreadOutput(rows, many=True).data)

    @extend_schema(request=ThreadInput, responses={201: ThreadOutput})
    def post(self, request: Request) -> Response:
        thread = services.open_thread(cast(User, request.user), **data_for(ThreadInput, request))
        return Response(ThreadOutput(thread).data, status=201)


class ThreadMessageInput(InputSerializer):
    body = serializers.CharField(max_length=5000)


class PortalMessageOutput(serializers.ModelSerializer[ThreadMessage]):
    class Meta:
        model = ThreadMessage
        fields = ("id", "author_id", "body", "created_at")


class ThreadMessages(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.portal.messages"

    @extend_schema(responses=PortalMessageOutput(many=True))
    def get(self, request: Request, thread_id: UUID) -> Response:
        thread = selectors.threads_for(cast(User, request.user)).get(pk=thread_id)
        record("read_sensitive", "school_portal.thread", thread_id)
        messages = thread.messages.filter(is_void=False).order_by("-created_at")[:100]
        return Response(PortalMessageOutput(list(reversed(messages)), many=True).data)

    @extend_schema(request=ThreadMessageInput, responses={201: IdOutput})
    def post(self, request: Request, thread_id: UUID) -> Response:
        message = services.reply(
            cast(User, request.user),
            thread_id,
            data_for(ThreadMessageInput, request)["body"],
        )
        return Response({"id": message.pk}, status=201)


class PushInput(InputSerializer):
    endpoint = serializers.URLField(max_length=1500)
    p256dh = serializers.RegexField(r"^[A-Za-z0-9_-]{40,200}$")
    auth = serializers.RegexField(r"^[A-Za-z0-9_-]{10,100}$")


class Push(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.portal.read"

    @extend_schema(request=PushInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        row = services.register_push(cast(User, request.user), **data_for(PushInput, request))
        return Response({"id": row.pk}, status=201)


class NoticeInput(InputSerializer):
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField(default=None, allow_null=True)
    title = serializers.CharField(max_length=150)
    body = serializers.CharField(max_length=10000)
    published_on = serializers.DateField()


class PublishNotice(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(request=NoticeInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        row = services.publish_notice(cast(User, request.user), **data_for(NoticeInput, request))
        return Response({"id": row.pk}, status=201)


class HomeworkInput(InputSerializer):
    year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    subject_id = serializers.UUIDField()
    title = serializers.CharField(max_length=150)
    instructions = serializers.CharField(max_length=10000)
    due_on = serializers.DateField()
    allow_late = serializers.BooleanField(default=False)
    file_id = serializers.UUIDField(default=None, allow_null=True)


class PostHomework(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(responses=HomeworkOutput(many=True))
    def get(self, request: Request) -> Response:
        rows = homework_selectors.assigned_homework(cast(User, request.user))
        return Response(
            HomeworkOutput(
                rows.select_related("subject").order_by("-due_on", "pk")[:100], many=True
            ).data
        )

    @extend_schema(request=HomeworkInput, responses={201: IdOutput})
    def post(self, request: Request) -> Response:
        row = services.post_homework(cast(User, request.user), **data_for(HomeworkInput, request))
        return Response({"id": row.pk}, status=201)


class TeacherSubmissionOutput(serializers.ModelSerializer[Submission]):
    first_name = serializers.CharField(source="student.person.first_name")
    last_name = serializers.CharField(source="student.person.last_name")
    student_number = serializers.CharField(source="student.number")
    attachment_name = serializers.CharField(source="attachment.name", allow_null=True)
    attachment_status = serializers.CharField(source="attachment.scan_status", allow_null=True)

    class Meta:
        model = Submission
        fields = (
            "id",
            "first_name",
            "last_name",
            "student_number",
            "body",
            "late",
            "created_at",
            "attachment_name",
            "attachment_status",
            "paper_received_on",
            "marks",
            "max_marks",
            "feedback",
            "reviewed_at",
            "version",
        )


class TeacherSubmissions(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(responses=TeacherSubmissionOutput(many=True))
    def get(self, request: Request, homework_id: UUID) -> Response:
        homework = homework_selectors.assigned_homework(cast(User, request.user)).get(
            pk=homework_id
        )
        record("read_sensitive", "school_homework.submissions", homework.pk)
        return Response(
            TeacherSubmissionOutput(homework_selectors.submissions_for(homework), many=True).data
        )


class PaperHandInInput(InputSerializer):
    student_id = serializers.UUIDField()
    received_on = serializers.DateField(required=False)


class PaperRosterOutput(serializers.ModelSerializer[StudentProfile]):
    first_name = serializers.CharField(source="person.first_name")
    last_name = serializers.CharField(source="person.last_name")

    class Meta:
        model = StudentProfile
        fields = ("id", "number", "first_name", "last_name")


class TeacherPaperSubmission(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(responses=PaperRosterOutput(many=True))
    def get(self, request: Request, homework_id: UUID) -> Response:
        homework = homework_selectors.assigned_homework(cast(User, request.user)).get(
            pk=homework_id
        )
        record("read_sensitive", "school_homework.paper_roster", homework.pk)
        return Response(
            PaperRosterOutput(homework_selectors.waiting_for_submission(homework), many=True).data
        )

    @extend_schema(request=PaperHandInInput, responses={201: TeacherSubmissionOutput})
    def post(self, request: Request, homework_id: UUID) -> Response:
        row = mark_paper_submission(
            cast(User, request.user), homework_id, **data_for(PaperHandInInput, request)
        )
        return Response(TeacherSubmissionOutput(row).data, status=201)


class SubmissionReviewInput(InputSerializer):
    marks = serializers.DecimalField(max_digits=7, decimal_places=2, min_value=0)
    max_marks = serializers.DecimalField(max_digits=7, decimal_places=2, min_value=Decimal("0.01"))
    feedback = serializers.CharField(max_length=4000, allow_blank=True, default="")
    version = serializers.IntegerField(min_value=1)


class TeacherSubmissionReview(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(request=SubmissionReviewInput, responses=TeacherSubmissionOutput)
    def post(self, request: Request, homework_id: UUID, submission_id: UUID) -> Response:
        row = publish_submission_review(
            cast(User, request.user),
            homework_id,
            submission_id,
            **data_for(SubmissionReviewInput, request),
        )
        return Response(TeacherSubmissionOutput(row).data)


class TeacherSubmissionAttachment(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(request=None, responses=PortalDocument)
    def post(self, request: Request, homework_id: UUID, submission_id: UUID) -> Response:
        homework = homework_selectors.assigned_homework(cast(User, request.user)).get(
            pk=homework_id
        )
        submission = homework_selectors.submissions_for(homework).get(pk=submission_id)
        asset = submission.attachment
        if asset is None or asset.is_void or asset.scan_status != FileAsset.ScanStatus.CLEAN:
            raise NotFound()
        record("read_sensitive", "files.fileasset", asset.pk)
        return Response({"url": storages["downloads"].url(asset.key)})


class TimetableRow(InputSerializer):
    academic_year_id = serializers.UUIDField()
    section_id = serializers.UUIDField()
    subject_id = serializers.UUIDField()
    section_name = serializers.CharField()
    subject_name = serializers.CharField()
    slots = serializers.ListField(child=serializers.DictField())


class TeacherTimetable(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.teacher.tools"

    @extend_schema(responses=TimetableRow(many=True))
    def get(self, request: Request) -> Response:
        rows = (
            TeacherAssignment.objects.filter(
                teacher=cast(User, request.user), is_void=False, academic_year__active=True
            )
            .select_related("section__classroom", "subject")
            .order_by("section__name", "subject__name")
        )
        return Response(
            [
                {
                    "academic_year_id": item.academic_year_id,
                    "section_id": item.section_id,
                    "subject_id": item.subject_id,
                    "section_name": f"{item.section.classroom.name} · {item.section.name}",
                    "subject_name": item.subject.name,
                    "slots": list(
                        item.slots.filter(is_void=False)
                        .order_by("weekday", "starts_at")
                        .values("weekday", "starts_at", "ends_at")
                    ),
                }
                for item in rows
            ]
        )
