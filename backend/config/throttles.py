from __future__ import annotations

from hashlib import sha256
from typing import TYPE_CHECKING

from kernel.tenancy.context import tenant_id
from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle

if TYPE_CHECKING:
    from rest_framework.views import APIView


class ApiRateThrottle(SimpleRateThrottle):
    scope = "api"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        if getattr(view, "permission_code", "") in {"ops.metrics", "ops.health"}:
            return None
        ident = (
            str(request.user.pk)
            if request.user.is_authenticated
            else str(request.META.get("REMOTE_ADDR", ""))
        )
        digest = sha256(f"{tenant_id()}:{ident}".encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": digest}
