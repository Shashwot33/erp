from uuid import uuid4

import pytest
from django.core.management import call_command
from django.test import override_settings
from kernel.audit.models import AuditEvent
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.gate.models import GateScan
from packs.school.students.models import StudentProfile
from packs.school.wallet.models import Wallet, WalletCard
from rest_framework.test import APIClient
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_gate_scans_and_guardian_consent_are_separately_scoped() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="gate-other", name="Other")
    outsider_email = "gate-other@example.test"
    add_member(other, outsider_email, role="gate_operator")

    def sign_in(role: str) -> APIClient:
        client = tenant_client(school)
        token = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert token.status_code == 200, token.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.json()['access']}")
        return client

    with tenant_scope(school.pk):
        student = StudentProfile.objects.get(number="DEMO-001")
        wallet = Wallet.objects.create(student=student, paisa_per_token=100)
        card = WalletCard.objects.create(wallet=wallet)
        FeatureFlag.objects.create(code="school-gate", enabled=True)
    with tenant_scope(other.pk):
        FeatureFlag.objects.create(code="school-gate", enabled=True)

    scans = "/api/v1/school/gate/scans/"
    consent_url = f"/api/v1/school/portal/children/{student.pk}/biometric-consent/"
    parent = sign_in("parent")
    child = sign_in("student")
    gate = sign_in("gate_operator")
    payload = {"card_id": str(card.pk), "direction": "in", "request_id": str(uuid4())}
    assert parent.get(consent_url).json() == {"available": False, "granted": False}
    assert parent.post(consent_url, {"granted": True}, format="json").status_code == 403
    with tenant_scope(school.pk):
        enabled = FeatureFlag.objects.create(code="school-biometric-consent", enabled=True)
    assert child.post(consent_url, {"granted": True}, format="json").status_code == 403
    assert parent.post(consent_url, {"granted": True}, format="json").json()["granted"]
    with tenant_scope(school.pk):
        enabled.enabled = False
        enabled.save()
    assert parent.get(consent_url).json()["available"]
    assert parent.post(consent_url, {"granted": False}, format="json").json()["granted"] is False

    assert parent.post(scans, payload, format="json").status_code == 403
    outside = tenant_client(other)
    authenticate(outside, outsider_email)
    assert outside.post(scans, payload, format="json").status_code == 404
    scan = gate.post(scans, payload, format="json")
    assert scan.status_code == 200, scan.content
    assert scan.json()["student_number"] == "DEMO-001"
    assert gate.post(scans, payload, format="json").json() == scan.json()
    assert gate.post(scans, {**payload, "direction": "out"}, format="json").status_code == 400
    with tenant_scope(school.pk):
        assert GateScan.objects.count() == 1
        card.blocked = True
        card.save()
        assert AuditEvent.objects.filter(
            object_type="school_gate.biometricconsent", action="update"
        ).exists()
    assert (
        gate.post(scans, {**payload, "request_id": str(uuid4())}, format="json").status_code == 404
    )
