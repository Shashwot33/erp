from ipaddress import ip_network
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from kernel.audit.services import record
from kernel.files.models import FileAsset
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import Tenant

PROFILE_FIELDS = (
    "pan_vat_no",
    "address",
    "logo_id",
    "campus_wifi_ips",
    "campus_lat",
    "campus_lng",
    "geofence_radius_m",
)


def current_tenant(*, lock: bool = False) -> Tenant:
    key = tenant_id()
    if key is None:
        raise PermissionDenied
    query = Tenant.objects.select_for_update() if lock else Tenant.objects.all()
    return query.get(pk=key)


def profile_snapshot(tenant: Tenant) -> dict[str, Any]:
    values = {field: getattr(tenant, field) for field in PROFILE_FIELDS}
    for key in ("logo_id", "campus_lat", "campus_lng"):
        if values[key] is not None:
            values[key] = str(values[key])
    return values


@transaction.atomic
def update_tenant_profile(values: dict[str, Any]) -> Tenant:
    if values.keys() - set(PROFILE_FIELDS):
        raise ValidationError(_("A tenant profile field is not supported."))
    tenant = current_tenant(lock=True)
    logo = values.get("logo_id")
    if (
        logo is not None
        and not FileAsset.objects.filter(
            pk=logo,
            scan_status=FileAsset.ScanStatus.CLEAN,
            mime__startswith="image/",
            is_void=False,
        ).exists()
    ):
        raise ValidationError(_("Choose a clean image uploaded to this tenant."))
    if "campus_wifi_ips" in values:
        try:
            values["campus_wifi_ips"] = list(
                dict.fromkeys(
                    str(ip_network(value, strict=False)) for value in values["campus_wifi_ips"]
                )
            )
        except ValueError as exc:
            raise ValidationError(_("Enter valid IP addresses or CIDR ranges.")) from exc
    before = profile_snapshot(tenant)
    for field, value in values.items():
        setattr(tenant, field, value)
    if (tenant.campus_lat is None) != (tenant.campus_lng is None):
        raise ValidationError(_("Provide both coordinates or clear both coordinates."))
    after = profile_snapshot(tenant)
    changes = {key: value for key, value in after.items() if before[key] != value}
    if changes:
        tenant.save()
        record(
            "update",
            "tenancy.tenant",
            tenant.pk,
            before={key: before[key] for key in changes},
            after=changes,
        )
    return tenant
