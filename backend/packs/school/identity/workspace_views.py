from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.models import AcademicYear
from packs.school.identity import workspace_preview


class WorkspacePreviewOutput(InputSerializer):
    enabled = serializers.BooleanField()
    year = serializers.CharField(allow_null=True)
    courses = serializers.IntegerField()
    roster_entries = serializers.IntegerField()
    exam_events = serializers.IntegerField()
    valid_grades = serializers.IntegerField()


class WorkspacePreview(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.workspace.preview"

    @extend_schema(responses=WorkspacePreviewOutput)
    def get(self, request: Request) -> Response:
        enabled = workspace_preview.enabled()
        year = AcademicYear.objects.filter(active=True, is_void=False).first() if enabled else None
        totals = {"courses": 0, "roster_entries": 0, "exam_events": 0, "valid_grades": 0}
        if year is not None:
            totals = workspace_preview.sync_preview(
                year.pk, workspace_preview.FakeWorkspaceAdapter()
            )
            record("read_sensitive", "school_identity.workspace_preview", year.pk)
        return Response({"enabled": enabled, "year": year.name if year else None, **totals})
