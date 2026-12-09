from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from kernel.audit.views import AuditList
from kernel.i18n.views import DateConvert
from kernel.tenancy.views import TenantProfile
from packs.school.assistant.views import Assistant
from packs.school.pilot.demo_views import DemoRoleSwitch

from config.health import HealthView
from config.observability import Metrics

urlpatterns = [
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("metrics/", Metrics.as_view(), name="metrics"),
    path("api/v1/audit/", AuditList.as_view(), name="audit-list"),
    path("api/v1/", include("kernel.accounts.urls")),
    path("api/v1/", include("kernel.rbac.urls")),
    path("api/v1/", include("kernel.people.urls")),
    path("api/v1/", include("kernel.files.urls")),
    path("api/v1/utils/date-convert/", DateConvert.as_view(), name="date-convert"),
    path("api/v1/tenant/profile/", TenantProfile.as_view(), name="tenant-profile"),
    path("api/v1/finance/", include("shared.finance.urls")),
    path("api/v1/", include("shared.ops_urls")),
    path("api/v1/school/", include("packs.school.urls")),
    path("api/v1/school/", include("packs.school.operations_urls")),
    path("api/v1/school/exams/", include("packs.school.exams.urls")),
    path("api/v1/school/portal/", include("packs.school.portal.urls")),
    path("api/v1/assistant/ask/", Assistant.as_view(), name="assistant-ask"),
    path("api/v1/dev/role-login/", DemoRoleSwitch.as_view(), name="dev-role-login"),
    path("api/v1/demo/switch-role/", DemoRoleSwitch.as_view(), name="demo-role-switch"),
    path("api/v1/pilot/", include("packs.school.pilot.urls")),
]

if settings.ENABLE_INTERACTIVE_DOCS:
    urlpatterns.append(
        path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs")
    )
