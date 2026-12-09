from uuid import uuid4

import pytest
from django.core.management import call_command
from django.test import override_settings
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.academics.models import AcademicYear
from packs.school.identity.workspace_preview import (
    CourseworkGrade,
    FakeWorkspaceAdapter,
    sync_preview,
)
from rest_framework.test import APIClient
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_workspace_preview_has_a_tenant_scope_and_fake_idempotent_sync() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="workspace-preview-other", name="Other")
    outsider = "workspace-admin-other@example.test"
    add_member(other, outsider, role="admin")

    def sign_in(role: str) -> APIClient:
        client = tenant_client(school)
        response = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return client

    url = "/api/v1/school/workspace/preview/"
    admin = sign_in("admin")
    assert admin.get(url).json()["enabled"] is False
    assert sign_in("teacher").get(url).status_code == 403
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-workspace-preview", enabled=True)

    payload = admin.get(url).json()
    assert payload["courses"] == 2
    assert payload["roster_entries"] == 30
    assert payload["exam_events"] == 2
    assert payload["valid_grades"] == 0
    other_admin = tenant_client(other)
    authenticate(other_admin, outsider)
    assert other_admin.get(url).json()["courses"] == 0
    with tenant_scope(school.pk):
        year = AcademicYear.objects.get(active=True)
        fake = FakeWorkspaceAdapter()
        assert sync_preview(year.pk, fake)["courses"] == 2
        assert len(fake.courses) == 2 and len(fake.exams) == 2
        first = next(iter(fake.courses.values()))
        valid = CourseworkGrade(first.reference, first.students[0], "exercise-1", 9000)
        fake.grades = (
            valid,
            valid,
            CourseworkGrade(first.reference, uuid4(), "exercise-1", 9500),
            CourseworkGrade(first.reference, first.students[0], "exercise-2", 11000),
        )
        assert sync_preview(year.pk, fake)["valid_grades"] == 1
        assert len(fake.courses) == 2 and len(fake.exams) == 2
    with tenant_scope(other.pk):
        with pytest.raises(AcademicYear.DoesNotExist):
            sync_preview(year.pk, FakeWorkspaceAdapter())
