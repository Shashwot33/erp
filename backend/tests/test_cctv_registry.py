import json
from base64 import urlsafe_b64encode

import pytest
from cryptography.fernet import Fernet
from django.utils.crypto import salted_hmac
from kernel.audit.models import AuditEvent
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.cctv.models import Camera
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_camera_credentials_are_encrypted_and_camera_access_is_scoped() -> None:
    school = Tenant.objects.create(slug="camera-school", name="School")
    other = Tenant.objects.create(slug="camera-other-school", name="Other")
    admin_email = "camera-admin@example.test"
    gate_email = "camera-gate@example.test"
    teacher_email = "camera-teacher@example.test"
    outsider_email = "camera-other@example.test"
    add_member(school, admin_email, role="admin")
    add_member(school, gate_email, role="gate_operator")
    add_member(school, teacher_email, role="teacher")
    add_member(other, outsider_email, role="admin")
    admin = tenant_client(school)
    authenticate(admin, admin_email)
    root = "/api/v1/school/cctv/cameras/"
    secret = "rtsp://example:demo-only@camera.invalid:8554/stream"
    payload = {
        "code": "front-gate",
        "name": "Example Camera",
        "location": "Gate",
        "stream_url": secret,
    }
    assert admin.get(root).json()["enabled"] is False
    assert admin.post(f"{root}register/", payload, format="json").status_code == 404
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-cctv", enabled=True)
    invalid = admin.post(
        f"{root}register/", {**payload, "stream_url": "https://camera.invalid"}, format="json"
    )
    assert invalid.status_code == 400
    response = admin.post(f"{root}register/", payload, format="json")
    assert response.status_code == 201, response.content
    assert set(response.json()) == {"id", "code", "name", "location"}
    assert admin.post(f"{root}register/", payload, format="json").status_code == 400

    gate = tenant_client(school)
    authenticate(gate, gate_email)
    assert gate.get(root).json() == {
        "enabled": True,
        "can_manage": False,
        "cameras": [response.json()],
    }
    assert gate.post(f"{root}register/", payload, format="json").status_code == 403
    teacher = tenant_client(school)
    authenticate(teacher, teacher_email)
    assert teacher.get(root).status_code == 403
    outsider = tenant_client(other)
    authenticate(outsider, outsider_email)
    assert outsider.get(root).json()["cameras"] == []
    with tenant_scope(school.pk):
        camera = Camera.objects.get()
        key = salted_hmac("sansar.school.cctv", str(school.pk), algorithm="sha256").digest()
        assert (
            Fernet(urlsafe_b64encode(key)).decrypt(camera.credential_envelope.encode()).decode()
            == secret
        )
        fields = AuditEvent.objects.get(object_id=camera.pk, action="create").after
        assert "credential_envelope" not in fields
        assert secret not in json.dumps(fields)
        assert AuditEvent.objects.filter(
            action="read_sensitive", object_type="school_cctv.camera_registry"
        ).exists()
