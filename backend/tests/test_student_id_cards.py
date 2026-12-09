import re

import pytest
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.students.models import StudentProfile
from test_kernel import add_member, authenticate, tenant_client
from weasyprint import DEFAULT_OPTIONS  # type: ignore[import-untyped]


@pytest.mark.django_db
def test_student_cards_are_scoped_and_print_at_expected_sizes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(DEFAULT_OPTIONS, "uncompressed_pdf", True)
    school = Tenant.objects.create(name="Example School", slug="id-card-school")
    other = Tenant.objects.create(name="Other School", slug="id-card-other")
    add_member(school, "id-admin@example.test", role="admin")
    add_member(school, "id-teacher@example.test", role="teacher")
    add_member(other, "id-other@example.test", role="admin")
    with tenant_scope(school.pk):
        keys = [
            str(
                StudentProfile.objects.create(
                    person=create_person(
                        {"first_name": "Example", "last_name": f"Student {index}"}
                    ),
                    number=f"CARD-{index}",
                ).pk
            )
            for index in range(9)
        ]
    endpoint = "/api/v1/school/students/id-cards/"
    admin = tenant_client(school)
    authenticate(admin, "id-admin@example.test")
    single_payload = {"student_ids": keys[:1]}
    assert admin.post(endpoint, single_payload, format="json").status_code == 404
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-id-cards", enabled=True)
    outside = tenant_client(other)
    authenticate(outside, "id-other@example.test")
    assert outside.post(endpoint, single_payload, format="json").status_code == 404
    teacher = tenant_client(school)
    authenticate(teacher, "id-teacher@example.test")
    assert teacher.post(endpoint, single_payload, format="json").status_code == 403

    response = admin.post(endpoint, single_payload, format="json")
    assert response.status_code == 200, response.content[:300]
    assert response["Content-Type"] == "application/pdf"
    assert response["Cache-Control"] == "no-store"
    dimensions = re.findall(rb"/MediaBox\s*\[0\s+0\s+(\d+\.\d+)\s+(\d+\.\d+)\]", response.content)
    assert len(dimensions) == 1
    assert tuple(map(float, dimensions[0])) == pytest.approx((85.6 * 72 / 25.4, 53.98 * 72 / 25.4))
    sheet = admin.post(endpoint, {"student_ids": keys, "layout": "sheet"}, format="json")
    assert sheet.status_code == 200, sheet.content[:300]
    dimensions = re.findall(rb"/MediaBox\s*\[0\s+0\s+(\d+\.\d+)\s+(\d+\.\d+)\]", sheet.content)
    assert len(dimensions) == 2
    assert tuple(map(float, dimensions[0])) == pytest.approx((210 * 72 / 25.4, 297 * 72 / 25.4))
    assert admin.post(endpoint, {"student_ids": keys[:2]}, format="json").status_code == 400
