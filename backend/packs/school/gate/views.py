from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.gate import selectors, services
from packs.school.gate.models import GateScan


class GateScanInput(InputSerializer):
    card_id = serializers.UUIDField()
    direction = serializers.ChoiceField(choices=GateScan.Direction.values)
    request_id = serializers.UUIDField()


class GateScanOutput(serializers.ModelSerializer[GateScan]):
    direction = serializers.ChoiceField(choices=GateScan.Direction.values)
    student_number = serializers.CharField(source="student.number")

    class Meta:
        model = GateScan
        fields = ("id", "student_number", "direction", "created_at")


class RecordGateScan(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.gate.scan"

    @extend_schema(request=GateScanInput, responses={200: GateScanOutput})
    def post(self, request: Request) -> Response:
        if not selectors.enabled("school-gate"):
            raise NotFound()
        scan = services.scan_card(**data_for(GateScanInput, request))
        return Response(GateScanOutput(scan).data, headers={"Cache-Control": "no-store"})
