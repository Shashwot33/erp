import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.management import call_command
from django.test import override_settings
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.academics.models import TimetableSlot
from packs.school.exams.models import Exam
from packs.school.fees.models import FeeBill
from packs.school.homework.models import Homework
from packs.school.students.models import StudentProfile
from test_kernel import tenant_client

SWITCH = "/api/v1/dev/role-login/"


@pytest.mark.django_db
@override_settings(
    DEBUG=True,
    DEV_ROLE_SWITCH=True,
    DEV_ROLE_HOSTS=["testserver"],
    ALLOWED_HOSTS=["testserver", "untrusted.example.test"],
)
def test_demo_seed_role_sessions_and_tenant_isolation() -> None:
    call_command("seed_demo_school")
    call_command("seed_demo_school")
    tenant = Tenant.objects.get(slug="demo-school")
    with tenant_scope(tenant.pk):
        assert StudentProfile.objects.count() == 30
        assert FeeBill.objects.count() == 30
        assert (
            Homework.objects.count() == TimetableSlot.objects.count() == Exam.objects.count() == 2
        )

    client = tenant_client(tenant)
    assert (
        client.post(
            SWITCH, {"role": "teacher"}, format="json", HTTP_HOST="untrusted.example.test"
        ).status_code
        == 404
    )
    with override_settings(DEBUG=False):
        assert client.post(SWITCH, {"role": "teacher"}, format="json").status_code == 404
    parent = client.post(SWITCH, {"role": "parent"}, format="json")
    assert parent.status_code == 200, parent.content
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {parent.json()['access']}")
    assert len(client.get("/api/v1/school/portal/children/").json()) == 2
    assert client.get("/api/v1/finance/accounts/").status_code == 403

    student = client.post(SWITCH, {"role": "student"}, format="json")
    assert student.status_code == 200, student.content
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {student.json()['access']}")
    assert len(client.get("/api/v1/school/portal/children/").json()) == 1

    owner = client.post(SWITCH, {"role": "owner"}, format="json")
    assert owner.status_code == 200, owner.content
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner.json()['access']}")
    assert client.get("/api/v1/finance/accounts/").status_code == 200

    super_admin = client.post(SWITCH, {"role": "super_admin"}, format="json")
    assert super_admin.status_code == 200, super_admin.content
    pair = super_admin.json()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {pair['access']}")
    assert client.get("/api/v1/finance/accounts/").status_code == 200

    ordinary = Tenant.objects.create(slug="ordinary-school", name="Ordinary")
    other_client = tenant_client(ordinary)
    assert other_client.post(SWITCH, {"role": "admin"}, format="json").status_code == 404
    other_client.credentials(HTTP_AUTHORIZATION=f"Bearer {pair['access']}")
    assert other_client.get("/api/v1/finance/accounts/").status_code == 401

    with override_settings(DEV_ROLE_SWITCH=False, DEMO_ROLE_SWITCHER=False):
        assert client.post(SWITCH, {"role": "unknown"}, format="json").status_code == 404
        assert client.get("/api/v1/finance/accounts/").status_code == 401
        assert (
            client.post(
                "/api/v1/auth/refresh/", {"refresh": pair["refresh"]}, format="json"
            ).status_code
            == 401
        )


def test_production_refuses_demo_role_switching() -> None:
    backend = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(backend / "manage.py"), "check", "--settings=config.settings.prod"],
        env={**os.environ, "DEV_ROLE_SWITCH": "1"},
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert result.returncode != 0
    assert "Demo role switching cannot be enabled in production." in result.stderr
