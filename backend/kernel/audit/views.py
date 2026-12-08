from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response

from kernel.accounts.serializers import InputSerializer
from kernel.audit.models import AuditEvent
from kernel.audit.selectors import events
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission


class AuditQuery(InputSerializer):
    action = serializers.CharField(max_length=32, required=False)
    object_type = serializers.CharField(max_length=100, required=False)
    object_id = serializers.UUIDField(required=False)
    actor = serializers.UUIDField(required=False)
    since = serializers.DateTimeField(required=False)
    until = serializers.DateTimeField(required=False)


class AuditOutput(serializers.ModelSerializer[AuditEvent]):
    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "action",
            "object_type",
            "object_id",
            "before",
            "after",
            "created_by_id",
            "created_at",
            "ip",
            "user_agent",
        )


class AuditList(generics.ListAPIView[AuditEvent]):
    permission_classes = [RequiresPermission]
    permission_code = "audit.read"
    serializer_class = AuditOutput

    def get_queryset(self) -> QuerySet[AuditEvent]:
        if getattr(self, "swagger_fake_view", False):
            return AuditEvent.objects.none()
        filters = AuditQuery(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return events(**filters.validated_data)

    @extend_schema(parameters=[AuditQuery])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        response = super().get(request, *args, **kwargs)
        record("read_sensitive", "audit.auditevent")
        return response
