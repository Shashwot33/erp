from dataclasses import asdict
from typing import cast

from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.assistant.services import ask


class QuestionInput(InputSerializer):
    question = serializers.CharField(max_length=500)
    surface = serializers.ChoiceField(choices=("workspace", "family"))
    student_id = serializers.UUIDField(default=None, allow_null=True)


class AnswerOutput(InputSerializer):
    topic = serializers.CharField()
    destination = serializers.CharField()
    balance_paisa = serializers.CharField(allow_null=True)
    attendance = serializers.DictField(child=serializers.IntegerField(), allow_null=True)


class Assistant(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=QuestionInput, responses=AnswerOutput)
    def post(self, request: Request) -> Response:
        return Response(asdict(ask(cast(User, request.user), **data_for(QuestionInput, request))))
