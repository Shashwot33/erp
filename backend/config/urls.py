from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from kernel.audit.views import AuditList

from config.health import HealthView

urlpatterns = [
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/v1/audit/", AuditList.as_view(), name="audit-list"),
    path("api/v1/", include("kernel.accounts.urls")),
    path("api/v1/", include("kernel.rbac.urls")),
]
