from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.homework.models import Homework, Submission
from rest_framework.test import APIClient
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_homework_text_submission_late_replay_and_access() -> None:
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
    response = student.post(target, payload, format="json")
    assert response.status_code == 201, response.content
    assert student.post(target, payload, format="json").json() == response.json()
    assert student.post(target, {"body": "Replacement"}, format="json").status_code == 400
    status = parent.get(root).json()[0]
    assert status["submitted_late"] and status["submitted_at"]
    assert "body" not in status

    teacher = demo_client("teacher")
    assert teacher.get(teacher_target).json()[0]["body"] == payload["body"]
    unrelated = tenant_client(school)
    authenticate(unrelated, email)
    assert unrelated.get(teacher_target).status_code == 404
    outsider = tenant_client(other)
    authenticate(outsider, external)
    assert outsider.get(teacher_target).status_code == 404
    with tenant_scope(school.pk):
        assert Submission.objects.count() == 1
        assert AuditEvent.objects.filter(
            object_id=homework_id,
            object_type="school_homework.submissions",
            action="read_sensitive",
        ).exists()
