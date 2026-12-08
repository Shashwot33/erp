from typing import Literal

from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import Tenant, TenantSetting


def preferred_calendar() -> Literal["AD", "BS"]:
    value = (
        TenantSetting.objects.filter(key="display-calendar", is_void=False)
        .values_list("value", flat=True)
        .first()
    )
    if value in ("AD", "BS"):
        return "AD" if value == "AD" else "BS"
    key = tenant_id()
    return (
        "BS"
        if key and Tenant.objects.filter(pk=key, academic_calendar=Tenant.Calendar.BS).exists()
        else "AD"
    )
