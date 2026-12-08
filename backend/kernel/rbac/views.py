from typing import Any
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from kernel.accounts.views import data_for
from kernel.rbac import selectors, services
from kernel.rbac.models import Role
from kernel.rbac.permissions import RequiresPermission
from kernel.rbac.serializers import AssignmentOutput, RoleInput, RoleOutput, RoleUpdate


class RoleList(generics.ListCreateAPIView[Role]):
    permission_classes = [RequiresPermission]
    serializer_class = RoleOutput

    @property
    def permission_code(self) -> str:
        return "roles.write" if self.request.method == "POST" else "roles.read"

    def get_queryset(self) -> QuerySet[Role]:
        return selectors.roles()

    @extend_schema(request=RoleInput, responses={201: RoleOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        role = services.create_role(**data_for(RoleInput, request))
        return Response(RoleOutput(role).data, status=status.HTTP_201_CREATED)


class RoleDetail(APIView):
    permission_classes = [RequiresPermission]

    @property
    def permission_code(self) -> str:
        return "roles.read" if self.request.method in {"GET", "HEAD", "OPTIONS"} else "roles.write"

    @extend_schema(responses=RoleOutput)
    def get(self, request: Request, role_id: UUID) -> Response:
        return Response(RoleOutput(selectors.roles().get(pk=role_id)).data)

    @extend_schema(request=RoleUpdate, responses=RoleOutput)
    def patch(self, request: Request, role_id: UUID) -> Response:
        role = services.update_role(role_id, **data_for(RoleUpdate, request))
        return Response(RoleOutput(role).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, role_id: UUID) -> Response:
        services.void_role(role_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoleAssignment(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "roles.write"

    @extend_schema(request=None, responses=AssignmentOutput)
    def put(self, request: Request, member_id: UUID, role_id: UUID) -> Response:
        return Response(AssignmentOutput(services.assign_role(member_id, role_id)).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, member_id: UUID, role_id: UUID) -> Response:
        services.revoke_role(member_id, role_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
