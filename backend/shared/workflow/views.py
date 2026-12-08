from typing import cast
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.workflow.models import TaskInbox
from shared.workflow.services import decide


class TaskOutput(serializers.ModelSerializer[TaskInbox]):
    deadline = serializers.DateTimeField(source="step.deadline")
    workflow_label = serializers.CharField(source="step.instance.definition.label")

    class Meta:
        model = TaskInbox
        fields = ("id", "step_id", "completed", "deadline", "workflow_label")


class Inbox(generics.ListAPIView[TaskInbox]):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    serializer_class = TaskOutput

    def get_queryset(self) -> QuerySet[TaskInbox]:
        if getattr(self, "swagger_fake_view", False):
            return TaskInbox.objects.none()
        return (
            TaskInbox.objects.filter(
                recipient=cast(User, self.request.user), completed=False, is_void=False
            )
            .select_related("step__instance__definition")
            .order_by("step__deadline", "id")
        )


class DecisionInput(InputSerializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(max_length=300, default="", allow_blank=True)


class DecisionOutput(InputSerializer):
    id = serializers.UUIDField()
    status = serializers.CharField()


class Decide(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=DecisionInput, responses=DecisionOutput)
    def post(self, request: Request, task_id: UUID) -> Response:
        instance = decide(cast(User, request.user), task_id, **data_for(DecisionInput, request))
        return Response({"id": instance.pk, "status": instance.status})


class StepConfig(InputSerializer):
    role = serializers.SlugField(max_length=60, required=False)
    user = serializers.UUIDField(required=False)
    sla_hours = serializers.IntegerField(min_value=1, max_value=8760)

    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        if ("role" in attrs) == ("user" in attrs):
            raise serializers.ValidationError("Select one role or one approver.")
        if "user" in attrs:
            attrs["user"] = str(attrs["user"])
        return attrs


class DefinitionInput(InputSerializer):
    code = serializers.SlugField(max_length=70)
    workflow_label = serializers.CharField(max_length=150, source="label")
    steps = StepConfig(many=True, min_length=1, max_length=20)  # type: ignore[call-arg]


class DefineWorkflow(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "workflow.configure"

    @extend_schema(request=DefinitionInput, responses={201: DecisionOutput})
    def post(self, request: Request) -> Response:
        from shared.workflow.services import configure_workflow

        definition = configure_workflow(**data_for(DefinitionInput, request))
        return Response({"id": definition.pk, "status": "configured"}, status=201)
