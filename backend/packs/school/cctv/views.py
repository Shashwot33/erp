from typing import cast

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

from packs.school.cctv import selectors, services
from packs.school.cctv.models import Camera


class CameraInput(InputSerializer):
    code = serializers.SlugField(max_length=50)
    name = serializers.CharField(max_length=120)
    location = serializers.CharField(max_length=120)
    stream_url = serializers.CharField(max_length=2048, write_only=True)


class CameraOutput(serializers.ModelSerializer[Camera]):
    class Meta:
        model = Camera
        fields = ("id", "code", "name", "location")


class CameraRegistryOutput(InputSerializer):
    enabled = serializers.BooleanField()
    can_manage = serializers.BooleanField()
    cameras = CameraOutput(many=True)


class CameraRegistry(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.cctv.read"

    @extend_schema(responses=CameraRegistryOutput)
    def get(self, request: Request) -> Response:
        enabled = selectors.enabled()
        rows = selectors.cameras() if enabled else Camera.objects.none()
        if enabled:
            record("read_sensitive", "school_cctv.camera_registry")
        return Response(
            {
                "enabled": enabled,
                "can_manage": enabled
                and has_permission(cast(User, request.user), "school.cctv.manage"),
                "cameras": CameraOutput(rows, many=True).data,
            },
            headers={"Cache-Control": "no-store"},
        )


class CameraRegister(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.cctv.manage"

    @extend_schema(request=CameraInput, responses={201: CameraOutput})
    def post(self, request: Request) -> Response:
        if not selectors.enabled():
            raise NotFound()
        camera = services.register_camera(**data_for(CameraInput, request))
        return Response(CameraOutput(camera).data, status=201)
