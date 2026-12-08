from hashlib import sha256

from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from kernel.tenancy.context import tenant_id


class ApiRateThrottle(SimpleRateThrottle):
    scope = "api"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        if getattr(view, "permission_code", "") in {"ops.metrics", "ops.health"}:
            return None
        ident = str(request.user.pk) if request.user.is_authenticated else self.get_ident(request)
        digest = sha256(f"{tenant_id()}:{ident}".encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": digest}
