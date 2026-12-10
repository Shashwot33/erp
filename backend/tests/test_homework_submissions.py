from datetime import timedelta
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.files.models import FileAsset
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.homework.models import Homework, Submission
from rest_framework.test import APIClient
from test_kernel import add_member, authenticate, tenant_client
from test_people import MEMORY_STORAGE


@pytest.mark.django_db
@pytest.mark.parametrize("with_file", [False, True])
@override_settings(
    DEBUG=True,
    DEV_ROLE_SWITCH=True,
    DEV_ROLE_HOSTS=["testserver"],
    STORAGES=MEMORY_STORAGE,
    FILE_FAKE_SCANNER_ENABLED=True,
)
def test_homework_submission_late_replay_and_access(with_file: bool) -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="other-homework-school", name="Other")
    email = "unassigned-teacher@example.test"
    external = "outside-teacher@example.test"
    add_member(school, email, role="teacher")
    add_member(other, external, role="teacher")

    def demo_client(role: str) -> APIClient:
        client = tenant_client(school)
        response = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return client

    base = "/api/v1/school/portal/"
    student = demo_client("student")
    student_id = student.get(f"{base}children/").json()[0]["id"]
    root = f"{base}children/{student_id}/homework/"
    assignment = student.get(root).json()[0]
    homework_id = assignment["id"]
    assert assignment["can_submit"] and assignment["submitted_at"] is None
    target = f"{root}{homework_id}/submission/"
    teacher_target = f"{base}teacher/homework/{homework_id}/submissions/"
    payload = {"body": "My mathematics answer"}
    photo = b"\x89PNG\r\n\x1a\nexample homework content"

    def upload_photo(client: APIClient, content: bytes = photo) -> Any:
        return client.post(
            target,
            {"attachment": SimpleUploadedFile("answer.png", content, content_type="image/png")},
            format="multipart",
        )

    parent = demo_client("parent")
    assert parent.get(root).json()[0]["can_submit"] is False
    assert parent.post(target, payload, format="json").status_code == 403
    assert parent.get(teacher_target).status_code == 403
    with tenant_scope(school.pk):
        work = Homework.objects.get(pk=homework_id)
        work.due_on = timezone.localdate() - timedelta(days=1)
        work.save()
        wrong_section = Homework.objects.exclude(pk=work.pk).get()
    assert (
        student.post(f"{root}{wrong_section.pk}/submission/", payload, format="json").status_code
        == 404
    )
    assert student.post(target, payload, format="json").status_code == 400
    with tenant_scope(school.pk):
        work.allow_late = True
        work.save()
    if with_file:
        assert upload_photo(student).status_code == 400
        with tenant_scope(school.pk):
            FeatureFlag.objects.create(code="school-homework-submission-files", enabled=True)
        assert student.get(root).json()[0]["can_submit_file"] is True
        assert parent.get(root).json()[0]["can_submit_file"] is False
        assert upload_photo(parent).status_code == 403
        assert upload_photo(student, b"not an image").status_code == 400
        response = upload_photo(student)
        assert response.status_code == 201, response.content
        assert upload_photo(student).json() == response.json()
        assert upload_photo(student, photo + b"different").status_code == 400
    else:
        response = student.post(target, payload, format="json")
        assert response.status_code == 201, response.content
        assert student.post(target, payload, format="json").json() == response.json()
    assert response.status_code == 201, response.content
    assert student.post(target, {"body": "Replacement"}, format="json").status_code == 400
    status = parent.get(root).json()[0]
    assert status["submitted_late"] and status["submitted_at"]
    assert "body" not in status

    teacher = demo_client("teacher")
    row = teacher.get(teacher_target).json()[0]
    assert row["body"] == ("" if with_file else payload["body"])
    unrelated = tenant_client(school)
    authenticate(unrelated, email)
    assert unrelated.get(teacher_target).status_code == 404
    outsider = tenant_client(other)
    authenticate(outsider, external)
    assert outsider.get(teacher_target).status_code == 404
    if with_file:
        assert row["attachment_name"] == "answer.png"
        assert row["attachment_status"] == "clean"
        download = f"{teacher_target}{row['id']}/attachment/"
        assert parent.post(download).status_code == 403
        assert unrelated.post(download).status_code == 404
        assert outsider.post(download).status_code == 404
        assert teacher.post(download).json()["url"].startswith("https://files.test/")
        with tenant_scope(school.pk):
            asset = FileAsset.objects.get()
            assert AuditEvent.objects.filter(object_id=asset.pk, action="read_sensitive").exists()
            asset.scan_status = FileAsset.ScanStatus.PENDING
            asset.save()
        assert teacher.post(download).status_code == 404
    with tenant_scope(school.pk):
        assert Submission.objects.count() == 1
        assert AuditEvent.objects.filter(
            object_id=homework_id,
            object_type="school_homework.submissions",
            action="read_sensitive",
        ).exists()
