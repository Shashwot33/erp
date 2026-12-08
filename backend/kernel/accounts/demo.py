from django.conf import settings

from kernel.accounts.models import User
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import Tenant

DEMO_SLUG = "demo-school"
DEMO_PLAN = "synthetic-demo"
DEMO_EMAIL_DOMAIN = "demo-school.example.test"


def available() -> bool:
    tenant = tenant_id()
    return bool(
        tenant is not None
        and settings.DEBUG
        and settings.DEMO_ROLE_SWITCHER
        and Tenant.objects.filter(pk=tenant, slug=DEMO_SLUG, plan=DEMO_PLAN).exists()
    )


def eligible(user: User) -> bool:
    return bool(
        user.is_active
        and user.email
        and user.email.endswith(f"@{DEMO_EMAIL_DOMAIN}")
        and user.phone is None
        and not user.has_usable_password()
        and available()
    )
