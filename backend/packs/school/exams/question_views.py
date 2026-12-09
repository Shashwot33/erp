from typing import cast
from uuid import UUID

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from kernel.rbac.services import has_permission
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.exams import question_papers
from packs.school.exams.models import QuestionDraft


class QuestionDraftInput(InputSerializer):
    subject = serializers.CharField(max_length=100)
    chapter = serializers.CharField(max_length=120)
    language = serializers.ChoiceField(choices=("en", "ne"), default="en")
    marks = serializers.IntegerField(min_value=1, max_value=100)


class QuestionDraftOutput(serializers.ModelSerializer[QuestionDraft]):
    approved = serializers.BooleanField(read_only=True)

    class Meta:
        model = QuestionDraft
        fields = ("id", "subject", "chapter", "language", "prompt", "marks", "approved")


class QuestionBankOutput(InputSerializer):
    enabled = serializers.BooleanField()
    can_review = serializers.BooleanField()
    questions = QuestionDraftOutput(many=True)


class QuestionBank(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.questions.draft"

    @extend_schema(responses=QuestionBankOutput)
    def get(self, request: Request) -> Response:
        user = cast(User, request.user)
        enabled = question_papers.enabled()
        can_review = enabled and has_permission(user, "school.questions.review")
        rows = (
            question_papers.visible_questions(user, can_review)
            if enabled
            else QuestionDraft.objects.none()
        )
        return Response(
            {
                "enabled": enabled,
                "can_review": can_review,
                "questions": QuestionDraftOutput(rows[:100], many=True).data,
            }
        )

    @extend_schema(request=QuestionDraftInput, responses={200: QuestionDraftOutput})
    def post(self, request: Request) -> Response:
        if not question_papers.enabled():
            raise NotFound()
        draft = question_papers.generate_draft(
            cast(User, request.user), **data_for(QuestionDraftInput, request)
        )
        return Response(QuestionDraftOutput(draft).data)


class QuestionApprove(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.questions.review"

    @extend_schema(request=None, responses={200: QuestionDraftOutput})
    def post(self, request: Request, question_id: UUID) -> Response:
        if not question_papers.enabled():
            raise NotFound()
        row = question_papers.approve_question(cast(User, request.user), question_id)
        return Response(QuestionDraftOutput(row).data)


class PaperInput(InputSerializer):
    question_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=40)
    expected_marks = serializers.IntegerField(min_value=1, max_value=4000)
    title = serializers.CharField(max_length=150)


class PaperExport(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.questions.draft"

    @extend_schema(request=PaperInput, responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    def post(self, request: Request) -> HttpResponse:
        if not question_papers.enabled():
            raise NotFound()
        values = data_for(PaperInput, request)
        content = question_papers.paper(**values)
        record(
            "read_sensitive",
            "school_exams.question_paper",
            after={"question_count": len(values["question_ids"])},
        )
        return HttpResponse(
            content, content_type="application/pdf", headers={"Cache-Control": "no-store"}
        )
