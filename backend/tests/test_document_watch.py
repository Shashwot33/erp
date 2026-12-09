from datetime import timedelta

import pytest
from django.utils import timezone
from kernel.files.models import FileAsset
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant, TenantSetting
from packs.school.students.document_reminders import enqueue_document_reminders
from packs.school.students.services import register_student
from shared.notify.models import Channel, Message, Template
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_document_watch_filters_expiry_and_requires_school_management() -> None:
    tenant = Tenant.objects.create(slug="document-watch", name="Documents")
    admin = add_member(tenant, "doc-admin@example.test", role="admin")
    add_member(tenant, "doc-teacher@example.test", role="teacher")
    with tenant_scope(tenant.pk):
        year, _, section, _ = setup_school()
        student = register_student(
            {"first_name": "Demo", "last_name": "Child"}, year_id=year.pk, section_id=section.pk
        )
        pdf = FileAsset.objects.create(
            owner=admin.user,
            key="example/private.pdf",
            name="private.pdf",
            mime="application/pdf",
            checksum="a" * 64,
            size=12,
            scan_status=FileAsset.ScanStatus.CLEAN,
        )
    expiry = timezone.localdate() + timedelta(days=14)
    endpoint = f"/api/v1/school/students/{student.pk}/documents/"
    view = "/api/v1/school/records/document-expiry/"
    client = tenant_client(tenant)
    authenticate(client, "doc-admin@example.test")
    data = {
        "file_id": str(pdf.pk),
        "title": "Example",
        "kind": "consent",
        "expires_on": str(expiry),
    }
    attached = client.post(endpoint, data, format="json")
    assert attached.status_code == 200, attached.content
    assert attached.json()["expires_on"] == str(expiry)
    assert client.post(endpoint, data, format="json").json()["id"] == attached.json()["id"]
    assert client.get(view, {"days": 7}).json()["count"] == 0
    assert client.get(view).json()["results"][0]["student_id"] == str(student.pk)
    teacher = tenant_client(tenant)
    authenticate(teacher, "doc-teacher@example.test")
    assert teacher.get(view).status_code == 403
    assert teacher.post(endpoint, data, format="json").status_code == 403

    with tenant_scope(tenant.pk):
        Template.objects.create(
            code="documents",
            language="en",
            channel=Channel.IN_APP,
            body="$student_number $expires_on",
        )
        TenantSetting.objects.create(
            key="school-document-reminders", value={"template": "documents", "days": [14]}
        )
        enqueue_document_reminders(timezone.localdate())
        enqueue_document_reminders(timezone.localdate())
        reminder = Message.objects.get()
        assert reminder.user_id == admin.user_id
        assert str(expiry) in reminder.body
