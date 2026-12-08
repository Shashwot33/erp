import hmac
import json
import logging
from collections.abc import Callable
from time import monotonic

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
from django.utils.timezone import now
from drf_spectacular.utils import extend_schema
from kernel.tenancy.context import scope
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

LOGGER = logging.getLogger("shikshaos.requests")
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
REQUESTS = Counter("shikshaos_http_requests", "HTTP requests", ["route", "method", "status"])
LATENCY = Histogram("shikshaos_http_seconds", "HTTP duration", ["route", "method"])


def log_request(request: HttpRequest, response: HttpResponseBase, started: float) -> None:
    elapsed = monotonic() - started
    match = request.resolver_match
    route = match.route if match else "unmatched"
    method = request.method if request.method in HTTP_METHODS else "OTHER"
    status = response.status_code
    active = scope.get()
    REQUESTS.labels(route, method, str(status)).inc()
    LATENCY.labels(route, method).observe(elapsed)
    LOGGER.info(
        json.dumps(
            {
                "event": "http_request",
                "time": now().isoformat(),
                "route": route,
                "method": method,
                "status": status,
                "elapsed_ms": round(elapsed * 1000, 2),
                "tenant_id": str(active.tenant_id) if active else None,
                "user_id": str(active.actor_id) if active and active.actor_id else None,
            }
        )
    )


class SecurityHeaders:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        started = monotonic()
        response = self.get_response(request)
        log_request(request, response, started)
        response.setdefault("Referrer-Policy", "no-referrer")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if not settings.DEBUG:
            response.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; "
                "form-action 'self'; img-src 'self' data:; worker-src 'self'",
            )
        return response


class MetricsAccess(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        token = settings.METRICS_TOKEN
        actual = request.headers.get("Authorization", "")
        return bool(token) and hmac.compare_digest(actual.encode(), f"Bearer {token}".encode())


class Metrics(APIView):
    authentication_classes = []
    permission_classes = [MetricsAccess]
    permission_code = "ops.metrics"

    @extend_schema(exclude=True)
    def get(self, request: Request) -> HttpResponse:
        return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
