from typing import cast
from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.files.models import FileAsset
from kernel.files.services import signed_download, upload
from kernel.rbac.permissions import RequiresPermission


class UploadInput(InputSerializer):
    file = serializers.FileField()


class FileOutput(serializers.ModelSerializer[FileAsset]):
    class Meta:
        model = FileAsset
        fields = ("id", "name", "mime", "size", "checksum", "scan_status")


class LinkOutput(InputSerializer):
    url = serializers.URLField()


class Upload(APIView):
    parser_classes = [MultiPartParser]
    permission_classes = [RequiresPermission]
    permission_code = "files.upload"

    @extend_schema(request={"multipart/form-data": UploadInput}, responses={201: FileOutput})
    def post(self, request: Request) -> Response:
        asset = upload(data_for(UploadInput, request)["file"], cast(User, request.user))
        return Response(FileOutput(asset).data, status=status.HTTP_201_CREATED)


class DownloadLink(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(responses=LinkOutput)
    def get(self, request: Request, file_id: UUID) -> Response:
        return Response({"url": signed_download(file_id, cast(User, request.user))})
