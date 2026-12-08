from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from kernel.accounts.models import User
from kernel.rbac.services import has_permission


class RequiresPermission(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        code = getattr(view, "permission_code", None)
        return (
            isinstance(request.user, User)
            and isinstance(code, str)
            and has_permission(
                request.user, code, object_check=bool(getattr(view, "uses_object_policy", False))
            )
        )

    def has_object_permission(self, request: Request, view: APIView, obj: object) -> bool:
        code = getattr(view, "permission_code", None)
        return (
            isinstance(request.user, User)
            and isinstance(code, str)
            and has_permission(request.user, code, obj)
        )
