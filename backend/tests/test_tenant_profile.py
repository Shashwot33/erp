import pytest
from kernel.files.models import FileAsset
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_only_own_tenant_profile_and_logo_can_be_edited() -> None:
    tenant = Tenant.objects.create(slug="campus-one", name="Campus One")
    other = Tenant.objects.create(slug="campus-two", name="Campus Two")
    add_member(tenant, "admin-campus@example.test", role="admin")
    other_member = add_member(other, "other-campus@example.test", role="admin")
    with tenant_scope(other.pk):
        asset = FileAsset.objects.create(
            owner=other_member.user,
            name="logo.png",
            key="foreign/logo.png",
            mime="image/png",
            size=100,
            checksum="0" * 64,
            scan_status=FileAsset.ScanStatus.CLEAN,
        )
    client = tenant_client(tenant)
    authenticate(client, "admin-campus@example.test")
    path = "/api/v1/tenant/profile/"
    response = client.patch(
        path,
        {
            "address": "Campus One",
            "campus_wifi_ips": ["192.0.2.20", "2001:db8::/32"],
            "campus_lat": "27.70000",
            "campus_lng": "85.33000",
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    assert response.json()["campus_wifi_ips"] == ["192.0.2.20/32", "2001:db8::/32"]
    assert client.patch(path, {"logo_id": str(asset.pk)}, format="json").status_code == 400
    assert client.patch(path, {"campus_wifi_ips": ["invalid"]}, format="json").status_code == 400
    other.refresh_from_db()
    assert other.address == ""
