from datetime import timedelta
from unittest.mock import patch

import pyotp
import pytest
from django.core.management import call_command
from django.utils import timezone
from kernel.rbac.models import Role
from kernel.rbac.registry import permissions
from kernel.rbac.services import DEFAULT_ROLES, default_grants, has_permission
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from test_kernel import PASSWORD, add_member, tenant_client

pytestmark = pytest.mark.django_db


def test_registered_permissions_have_a_default_grant() -> None:
    assert permissions <= set().union(*(default_grants(role) for role in DEFAULT_ROLES))


@pytest.mark.parametrize("role", ["super_admin", "principal", "accountant"])
def test_privileged_roles_enroll_before_receiving_tokens(role: str) -> None:
    tenant = Tenant.objects.create(name="Staff", slug="staff-totp")
    email = f"{role}@example.test"
    add_member(tenant, email, role=role)
    client = tenant_client(tenant)
    credentials = {"identifier": email, "password": PASSWORD}
    response = client.post("/api/v1/auth/login/", credentials, format="json")
    assert response.status_code == 200, response.content
    setup = response.json()
    assert setup["factor"] == "totp_setup_required" and "access" not in setup
    authenticator = pyotp.parse_uri(setup["uri"])
    assert isinstance(authenticator, pyotp.TOTP)
    with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(seconds=30)):
        code = authenticator.at(timezone.now())
        enrolled = client.post(
            "/api/v1/auth/totp/enroll/",
            {"challenge": setup["challenge"], "code": code},
            format="json",
        )
        assert enrolled.status_code == 200, enrolled.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {enrolled.json()['access']}")
        assert client.get("/api/v1/me/").status_code == 200
        assert (
            client.post(
                "/api/v1/auth/totp/disable/", {"password": PASSWORD, "code": code}, format="json"
            ).status_code
            == 400
        )


def test_teacher_cannot_read_finance() -> None:
    tenant = Tenant.objects.create(name="Teachers", slug="teacher-finance")
    teacher = add_member(tenant, "teacher@example.test", role="teacher")
    with tenant_scope(tenant.pk):
        assert has_permission(teacher.user, "school.attendance.mark")
        assert not has_permission(teacher.user, "finance.read")


def test_finance_changes_require_recent_totp() -> None:
    tenant = Tenant.objects.create(name="Finance", slug="finance-totp")
    email = "finance-owner@example.test"
    add_member(tenant, email, role="accountant")
    client = tenant_client(tenant)
    setup = client.post(
        "/api/v1/auth/login/", {"identifier": email, "password": PASSWORD}, format="json"
    ).json()
    authenticator = pyotp.parse_uri(setup["uri"])
    assert isinstance(authenticator, pyotp.TOTP)
    code = authenticator.now()
    enrolled = client.post(
        "/api/v1/auth/totp/enroll/",
        {"challenge": setup["challenge"], "code": code},
        format="json",
    ).json()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {enrolled['access']}")
    path = "/api/v1/finance/payments/"
    assert client.post(path, {}, format="json").status_code == 400
    with patch(
        "shared.finance.permissions.timezone.now",
        return_value=timezone.now() + timedelta(minutes=11),
    ):
        rotated = client.post(
            "/api/v1/auth/refresh/",
            {"refresh": enrolled["refresh"]},
            format="json",
        )
        assert rotated.status_code == 200
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated.json()['access']}")
        assert client.post(path, {}, format="json").status_code == 403


def test_seeded_school_roles_follow_default_deny() -> None:
    tenant = Tenant.objects.create(name="Grant review", slug="grant-review")
    call_command("seed_roles", tenant.slug)
    expected = {
        "accountant": {"finance.read"},
        "teacher": {"school.attendance.mark"},
        "parent": {"school.portal.read"},
        "principal": {"school.exams.manage"},
        "coordinator": {"school.attendance.manage"},
        "nurse": set(),
        "gate_operator": {"school.cctv.read", "school.gate.scan"},
        "canteen_vendor": {"school.shop.read", "school.shop.checkout"},
    }
    with tenant_scope(tenant.pk):
        for code, grants in expected.items():
            actual = set(Role.objects.get(code=code, is_system=True).grants)
            assert actual == default_grants(code)
            if code == "canteen_vendor":
                assert actual == grants
            if grants:
                assert grants <= actual
            else:
                assert not actual
