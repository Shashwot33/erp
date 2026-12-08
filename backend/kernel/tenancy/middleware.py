from collections.abc import Callable
from ipaddress import ip_address

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.http.request import split_domain_port
from django.utils.translation import gettext as _

from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant


def resolve_tenant(request: HttpRequest) -> Tenant | None:
    active = Tenant.objects.filter(status=Tenant.Status.ACTIVE)
    if settings.TENANT_HEADER_ENABLED and (slug := request.headers.get("X-Tenant")):
        return active.filter(slug=slug.lower()).first()
    host, _port = split_domain_port(request.get_host())
    tenant = active.filter(domain=host).first()
    if tenant:
        return tenant
    base_domain = settings.TENANT_BASE_DOMAIN
    suffix = f".{base_domain}"
    if base_domain and host.endswith(suffix):
        slug = host.removesuffix(suffix)
        if "." not in slug:
            return active.filter(slug=slug).first()
    return None


def remote_ip(request: HttpRequest) -> str | None:
    try:
        return str(ip_address(request.META.get("REMOTE_ADDR", "")))
    except ValueError:
        return None


class TenantMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path_info in {
            "/api/v1/health/",
            "/api/v1/schema/",
            "/api/v1/docs/",
            "/metrics/",
        }:
            return self.get_response(request)
        tenant = resolve_tenant(request)
        if tenant is None:
            if request.path_info.startswith("/api/v1/"):
                return JsonResponse({"detail": _("Tenant not found.")}, status=404)
            return self.get_response(request)
        with tenant_scope(
            tenant.pk,
            ip=remote_ip(request),
            user_agent=request.headers.get("User-Agent", ""),
        ):
            for code, prefix in settings.TENANT_FEATURE_ROUTES.items():
                if request.path_info.startswith(prefix):
                    if FeatureFlag.objects.filter(code=code, enabled=False, is_void=False).exists():
                        return JsonResponse({"detail": _("Module unavailable.")}, status=404)
                    break
            response = self.get_response(request)
            if request.path_info.startswith("/api/v1/"):
                response["Cache-Control"] = "no-store"
            if response.status_code >= 500:
                transaction.set_rollback(True)
            return response
