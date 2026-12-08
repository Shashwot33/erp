from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from kernel.rbac.permissions import RequiresPermission
from rest_framework.permissions import SAFE_METHODS
from rest_framework.request import Request
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import Token

RECENT_TOTP_SECONDS = 600
SENSITIVE_CODES = {"finance.write", "finance.reverse", "finance.configure"}


class FinancePermission(RequiresPermission):
    message = _("Sign in again and verify two-factor authentication before this action.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        if not super().has_permission(request, view):
            return False
        if (
            request.method in SAFE_METHODS
            or getattr(view, "permission_code", None) not in SENSITIVE_CODES
        ):
            return True
        stamp = request.auth.get("totp_at") if isinstance(request.auth, Token) else None
        return (
            type(stamp) is int
            and 0 <= int(timezone.now().timestamp()) - stamp <= RECENT_TOTP_SECONDS
        )
