import pytest
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_pos_catalog_limits_vendor_to_assigned_shop_and_tenant() -> None:
    school = Tenant.objects.create(slug="catalog-school", name="School")
    other = Tenant.objects.create(slug="catalog-other", name="Other")
    admin_email = "catalog-admin@example.test"
    vendor_email = "catalog-vendor@example.test"
    outsider_email = "catalog-other@example.test"
    add_member(school, admin_email, role="admin")
    vendor = add_member(school, vendor_email, role="canteen_vendor")
    outsider = add_member(other, outsider_email, role="admin")
    admin = tenant_client(school)
    authenticate(admin, admin_email)
    root = "/api/v1/school/pos/shops/"
    assert admin.post(f"{root}create/", {"code": "sample", "name": "Sample"}).status_code == 404
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-pos", enabled=True)
    wrong_vendor = {"code": "invalid", "name": "Invalid", "vendor_id": str(outsider.pk)}
    assert admin.post(f"{root}create/", wrong_vendor).status_code == 404
    created = admin.post(
        f"{root}create/",
        {"code": "canteen", "name": "Canteen", "vendor_id": str(vendor.pk)},
    )
    assert created.status_code == 201, created.content
    shop_id = created.json()["id"]
    second = admin.post(f"{root}create/", {"code": "stationery", "name": "Stationery"})
    assert second.status_code == 201, second.content
    second_id = second.json()["id"]
    path = f"{root}{shop_id}/products/"
    payload = {"barcode": "001234", "name": "Notebook", "price_paisa": 2500, "stock": 12}
    response = admin.post(f"{path}create/", payload)
    assert response.status_code == 201, response.content
    assert admin.post(f"{path}create/", payload).status_code == 400

    vendor_client = tenant_client(school)
    authenticate(vendor_client, vendor_email)
    assert [row["id"] for row in vendor_client.get(root).json()] == [shop_id]
    assert vendor_client.get(path, {"barcode": "001234"}).json()[0]["price_paisa"] == "2500"
    assert vendor_client.get(path, {"barcode": "1234"}).json() == []
    assert vendor_client.get(f"{root}{second_id}/products/").status_code == 404
    assert vendor_client.post(f"{path}create/", payload).status_code == 403

    outside_client = tenant_client(other)
    authenticate(outside_client, outsider_email)
    assert outside_client.get(path).status_code == 404
    assert outside_client.post(f"{path}create/", payload).status_code == 404
