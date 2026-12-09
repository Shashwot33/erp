import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.identity.models import Mailbox
from packs.school.identity.services import configure_domain
from packs.school.pilot.imports import COLUMNS, run_import
from packs.school.students.models import GuardianLink, StudentProfile
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_enrollment_api_and_csv_link_siblings_to_one_guardian() -> None:
    school = Tenant.objects.create(slug="auto-identity", name="Example")
    add_member(school, "enroll-admin@example.test", role="admin")
    client = tenant_client(school)
    authenticate(client, "enroll-admin@example.test")
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        configure_domain("school.example.test")
    response = client.post(
        "/api/v1/school/students/",
        {
            "first_name": "First",
            "last_name": "Child",
            "year_id": str(year.pk),
            "section_id": str(section.pk),
            "guardian": {
                "first_name": "Demo",
                "last_name": "Guardian",
                "email": "guardian@example.test",
                "phone": "",
            },
        },
        format="json",
    )
    assert response.status_code == 201, response.content

    with tenant_scope(school.pk):
        columns = COLUMNS["students"]
        values = {
            "first_name": "Second",
            "last_name": "Child",
            "year_id": str(year.pk),
            "section_id": str(section.pk),
            "guardian_first_name": "Demo",
            "guardian_last_name": "Guardian",
            "guardian_email": "guardian@example.test",
        }
        content = ",".join(columns) + "\n" + ",".join(values.get(key, "") for key in columns)
        csv = SimpleUploadedFile("siblings.csv", content.encode())
        result = run_import(csv, kind="students", dry_run=False)
        assert result["applied"] == 1, result
        assert StudentProfile.objects.exclude(account=None).count() == 2
        assert Mailbox.objects.filter(status="pending").count() == 2
        assert GuardianLink.objects.count() == 2
        assert GuardianLink.objects.values_list("account_id", flat=True).distinct().count() == 1
