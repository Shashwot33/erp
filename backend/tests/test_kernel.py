from collections.abc import Iterator
from time import time
from typing import Any, cast
from unittest.mock import patch
from uuid import UUID

import pyotp
import pytest
from django.core.management import call_command
from django.db import connection, transaction
from django.test import override_settings
from kernel.accounts.models import Membership, User
from kernel.accounts.sms import fake_sms
from kernel.audit.models import AuditEvent
from kernel.rbac.models import Role
from kernel.rbac.services import assign_role, has_permission, seed_default_roles
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Branch, Tenant
from rest_framework.test import APIClient

API = "/api/v1"
PASSWORD = "garden-mill-cabins-92"
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fast_passwords() -> Iterator[None]:
    # Preserve password validation and verification without expensive test-only hashes.
    with override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]):
        yield


@pytest.fixture
def school() -> Tenant:
    return Tenant.objects.create(name="Test School", slug="test-school")


def add_member(
    tenant: Tenant, email: str, *, phone: str | None = None, role: str | None = None
) -> Membership:
    with tenant_scope(tenant.pk):
        user = User.objects.create_user(email, PASSWORD, phone=phone)
        member = Membership.objects.create(user=user, display_name="Example Person")
        if role:
            seed_default_roles()
            assign_role(member.pk, Role.objects.get(code=role).pk)
        return member


def tenant_client(tenant: Tenant) -> APIClient:
    return APIClient(HTTP_X_TENANT=tenant.slug)


def authenticate(client: APIClient, identifier: str) -> dict[str, str]:
    response = client.post(
        f"{API}/auth/login/", {"identifier": identifier, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 200, response.content
    result = response.json()
    if result.get("factor") == "totp_setup_required":
        provisioned = pyotp.parse_uri(result["uri"])
        assert isinstance(provisioned, pyotp.TOTP)
        response = client.post(
            f"{API}/auth/totp/enroll/",
            {"challenge": result["challenge"], "code": provisioned.now()},
            format="json",
        )
        assert response.status_code == 200, response.content
        result = response.json()
    if "access" in result:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {result['access']}")
    return cast(dict[str, str], result)


def test_orm_and_postgres_isolate_tenants(school: Tenant) -> None:
    other = Tenant.objects.create(name="Another", slug="another")
    with tenant_scope(school.pk):
        Branch.objects.create(name="East", code="east")
    with tenant_scope(other.pk):
        Branch.objects.create(name="West", code="west")
    assert not Branch.objects.exists()
    with override_settings(DEBUG=True):
        call_command("provision_dev_db_role")
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL ROLE sansar_runtime")
        try:
            cursor.execute("SELECT code FROM tenancy_branch")
            assert cursor.fetchall() == []
            with tenant_scope(school.pk):
                assert list(Branch.objects.values_list("code", flat=True)) == ["east"]
                cursor.execute("SELECT code FROM tenancy_branch")
                assert cursor.fetchall() == [("east",)]
            with tenant_scope(other.pk):
                cursor.execute("SELECT code FROM tenancy_branch")
                assert cursor.fetchall() == [("west",)]
        finally:
            cursor.execute("RESET ROLE")


def test_unassigned_user_is_denied_and_cannot_reuse_token_across_tenants(school: Tenant) -> None:
    add_member(school, "student@example.test")
    client = tenant_client(school)
    tokens = authenticate(client, "student@example.test")
    assert client.get(f"{API}/me/").status_code == 200
    assert client.get(f"{API}/users/").status_code == 403
    assert client.get(f"{API}/audit/").status_code == 403
    other = Tenant.objects.create(name="Other", slug="other")
    cross_tenant = tenant_client(other)
    cross_tenant.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert cross_tenant.get(f"{API}/me/").status_code == 401


def test_owner_updates_membership_and_reads_audit_diff(school: Tenant) -> None:
    owner = add_member(school, "owner@example.test", role="owner")
    member = add_member(school, "student@example.test")
    client = tenant_client(school)
    authenticate(client, "owner@example.test")
    response = client.patch(f"{API}/users/{member.pk}/", {"display_name": "Updated"}, format="json")
    assert response.status_code == 200, response.content
    with tenant_scope(school.pk):
        event = AuditEvent.objects.get(action="update", object_id=member.pk)
        assert event.created_by_id == owner.user_id
        assert event.before == {"display_name": "Example Person"}
        assert event.after == {"display_name": "Updated"}
        assert event.ip == "127.0.0.1"
    response = client.get(f"{API}/audit/", {"object_id": str(member.pk), "action": "update"})
    assert response.status_code == 200, response.content
    assert response.json()["count"] == 1


def test_refresh_rotation_and_session_revoke(school: Tenant) -> None:
    add_member(school, "staff@example.test")
    client = tenant_client(school)
    pair = authenticate(client, "staff@example.test")
    refresh_url = f"{API}/auth/refresh/"
    refreshed = client.post(refresh_url, {"refresh": pair["refresh"]}, format="json")
    assert refreshed.status_code == 200, refreshed.content
    assert client.post(refresh_url, {"refresh": pair["refresh"]}, format="json").status_code == 401
    sessions = client.get(f"{API}/auth/sessions/")
    session_id = sessions.json()["results"][0]["id"]
    assert client.delete(f"{API}/auth/sessions/{session_id}/").status_code == 204
    assert client.get(f"{API}/me/").status_code == 401


def test_totp_setup_login_and_replay(school: Tenant) -> None:
    add_member(school, "teacher@example.test")
    client = tenant_client(school)
    authenticate(client, "teacher@example.test")
    setup = client.post(f"{API}/auth/totp/setup/", {"password": PASSWORD}, format="json")
    assert setup.status_code == 200, setup.content
    factor = pyotp.parse_uri(setup.json()["uri"])
    assert isinstance(factor, pyotp.TOTP)
    counter = int(time()) // factor.interval
    setup_code = factor.generate_otp(counter)
    confirmed = client.post(
        f"{API}/auth/totp/confirm/",
        {"challenge": setup.json()["challenge"], "code": setup_code},
        format="json",
    )
    assert confirmed.status_code == 204, confirmed.content
    result = authenticate(client, "teacher@example.test")
    assert result["factor"] == "totp"
    url = f"{API}/auth/totp/login/"
    assert (
        client.post(url, {"challenge": result["challenge"], "code": setup_code}).status_code == 401
    )
    # The next time step makes the replay test independent of the test machine's clock.
    code = factor.generate_otp(counter + 1)
    verified = client.post(url, {"challenge": result["challenge"], "code": code}, format="json")
    assert verified.status_code == 200, verified.content
    assert client.post(url, {"challenge": result["challenge"], "code": code}).status_code == 401


def test_login_attempts_are_throttled(school: Tenant) -> None:
    client = tenant_client(school)
    data = {"identifier": "unknown@example.test", "password": "incorrect"}
    for _ in range(8):
        assert client.post(f"{API}/auth/login/", data, format="json").status_code == 401
    response = client.post(f"{API}/auth/login/", data, format="json")
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_sms_login_and_password_reset_use_one_time_codes(
    school: Tenant,
    django_capture_on_commit_callbacks: Any,
) -> None:
    phone = "+9779800000000"
    add_member(school, "student@example.test", phone=phone)
    client = tenant_client(school)
    with patch.object(fake_sms, "outbox", []), django_capture_on_commit_callbacks(execute=True):
        sent = client.post(f"{API}/auth/otp/request/", {"phone": phone}, format="json")
        outbox = fake_sms.outbox
    assert sent.status_code == 202
    login_data = {"challenge": sent.json()["challenge"], "code": outbox[0].code}
    assert client.post(f"{API}/auth/otp/verify/", login_data).status_code == 200
    assert client.post(f"{API}/auth/otp/verify/", login_data).status_code == 401
    # Run the reset flow through the fake adapter. Tests never contact an SMS provider.
    with django_capture_on_commit_callbacks(execute=True):
        reset = client.post(f"{API}/auth/password-reset/request/", {"identifier": phone})
    message = fake_sms.outbox.pop()
    reset_data = {
        "challenge": reset.json()["challenge"],
        "code": message.code,
        "password": "walnut-box-office-48",
    }
    path = f"{API}/auth/password-reset/confirm/"
    assert client.post(path, reset_data, format="json").status_code == 204
    assert client.post(path, reset_data, format="json").status_code == 401


def test_object_permission_applies_registered_policy(school: Tenant) -> None:
    member = add_member(school, "teacher@example.test")
    with tenant_scope(school.pk):
        member = Membership.objects.select_related("user").get(pk=member.pk)
        role = Role.objects.create(
            name="Test reader", code="test-reader", grants={"users.read": "owns_class"}
        )
        assign_role(member.pk, role.pk)

        class ExampleClass:
            def __init__(self, teacher_id: UUID) -> None:
                self.teacher_id = teacher_id

        assert not has_permission(member.user, "users.read")
        assert has_permission(member.user, "users.read", ExampleClass(member.user_id))
        assert not has_permission(member.user, "users.read", ExampleClass(school.pk))


def test_owner_can_create_assign_and_revoke_role(school: Tenant) -> None:
    add_member(school, "owner@example.test", role="owner")
    teacher = add_member(school, "teacher@example.test")
    owner = tenant_client(school)
    authenticate(owner, "owner@example.test")
    teacher_client = tenant_client(school)
    authenticate(teacher_client, "teacher@example.test")
    assert teacher_client.get(f"{API}/users/").status_code == 403
    response = owner.post(
        f"{API}/roles/",
        {"name": "User reader", "code": "user-reader", "grants": {"users.read": None}},
        format="json",
    )
    assert response.status_code == 201, response.content
    role_id = response.json()["id"]
    path = f"{API}/users/{teacher.pk}/roles/{role_id}/"
    assert owner.put(path).status_code == 200
    assert teacher_client.get(f"{API}/users/").status_code == 200
    assert owner.delete(path).status_code == 204
    assert teacher_client.get(f"{API}/users/").status_code == 403


@override_settings(
    TENANT_HEADER_ENABLED=False,
    TENANT_BASE_DOMAIN="example.test",
    ALLOWED_HOSTS=[".example.test"],
)
def test_domain_resolution_ignores_development_header(school: Tenant) -> None:
    add_member(school, "owner@example.test")
    other = Tenant.objects.create(name="Other", slug="other", domain="custom.example.test")
    host_client = APIClient(HTTP_HOST="test-school.example.test", HTTP_X_TENANT=other.slug)
    authenticate(host_client, "owner@example.test")
    assert host_client.get(f"{API}/me/").status_code == 200
    custom = APIClient(HTTP_HOST="custom.example.test", HTTP_X_TENANT=school.slug)
    other_member = add_member(other, "parent@example.test")
    authenticate(custom, "parent@example.test")
    assert custom.get(f"{API}/me/").json()["id"] == str(other_member.pk)
    unknown = APIClient(HTTP_HOST="unknown.example.test", HTTP_X_TENANT=school.slug)
    assert unknown.get(f"{API}/me/").status_code == 404


def test_tenant_error_respects_nepali_language() -> None:
    client = APIClient(HTTP_X_TENANT="missing", HTTP_ACCEPT_LANGUAGE="ne")
    response = client.get(f"{API}/me/")
    assert response.status_code == 404
    assert response.json()["detail"] == "संस्था भेटिएन।"
