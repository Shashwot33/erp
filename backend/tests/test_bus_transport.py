from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from kernel.rbac.services import assign_role, create_role
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from rest_framework.test import APIClient
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_transport_scopes_positions_to_assigned_operator_and_child() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="transport-other", name="Other")
    driver_email = "driver@example.test"
    other_driver_email = "driver-two@example.test"
    outside_email = "transport-other@example.test"
    unrelated_email = "transport-unrelated@example.test"
    driver = add_member(school, driver_email)
    second_driver = add_member(school, other_driver_email)
    add_member(school, unrelated_email, role="parent")
    add_member(other, outside_email, role="admin")
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-transport", enabled=True)
    with tenant_scope(school.pk):
        role = create_role(
            "Transport operator", "transport-operator", {"school.transport.report": None}
        )
        assign_role(driver.pk, role.pk)
        assign_role(second_driver.pk, role.pk)

    def demo_client(role: str) -> APIClient:
        client = tenant_client(school)
        token = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert token.status_code == 200, token.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.json()['access']}")
        return client

    admin = demo_client("admin")
    parent = demo_client("parent")
    children = "/api/v1/school/portal/children/"
    student, unassigned = [row["id"] for row in parent.get(children).json()]
    base = "/api/v1/school/transport/"
    created = admin.post(
        f"{base}buses/",
        {"code": "example-bus", "name": "Example bus", "operator_id": str(driver.pk)},
        format="json",
    )
    assert created.status_code == 200, created.content
    bus = f"{base}buses/{created.json()['id']}/"
    assert (
        admin.post(
            f"{bus}riders/", {"student_id": student, "stop": "Example stop"}, format="json"
        ).status_code
        == 200
    )
    operator = tenant_client(school)
    authenticate(operator, driver_email)
    trip = operator.post(f"{bus}trips/")
    assert trip.status_code == 200, trip.content
    assert operator.post(f"{bus}trips/").json() == trip.json()

    root = f"{base}trips/{trip.json()['id']}/"
    now = timezone.now()
    payload = {"latitude": "27.700000", "longitude": "85.300000", "captured_at": now.isoformat()}
    unassigned_driver = tenant_client(school)
    authenticate(unassigned_driver, other_driver_email)
    assert unassigned_driver.post(f"{root}position/", payload, format="json").status_code == 404
    outsider = tenant_client(other)
    authenticate(outsider, outside_email)
    assert outsider.post(f"{root}position/", payload, format="json").status_code == 404
    assert parent.post(f"{root}position/", payload, format="json").status_code == 403
    assert (
        operator.post(
            f"{root}position/", {**payload, "latitude": "91.000000"}, format="json"
        ).status_code
        == 400
    )
    assert operator.post(f"{root}position/", payload, format="json").status_code == 204
    assert operator.post(f"{root}position/", payload, format="json").status_code == 204
    assert (
        operator.post(
            f"{root}position/",
            {
                **payload,
                "captured_at": (now - timedelta(seconds=1)).isoformat(),
            },
            format="json",
        ).status_code
        == 400
    )

    path = f"{children}{student}/bus/"
    data = parent.get(path).json()
    assert data["bus"] == "Example bus" and data["stop"] == "Example stop"
    assert data["active"] and data["latitude"] == "27.700000"
    assert parent.get(f"{children}{unassigned}/bus/").json()["bus"] is None
    unrelated = tenant_client(school)
    authenticate(unrelated, unrelated_email)
    assert unrelated.get(path).status_code == 404
    assert operator.post(f"{root}finish/").status_code == 204
    assert parent.get(path).json()["latitude"] is None
    assert operator.post(f"{root}position/", payload, format="json").status_code == 404
