from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.homework.models import Homework, Submission
from packs.school.pilot.demo import demo_user
from packs.school.students.models import GuardianLink
from rest_framework.test import APIClient
from shared.notify.models import Message
from shared.notify.tasks import deliver_message
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_teacher_records_paper_and_shares_marks_only_with_the_linked_family() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(name="Other", slug="paper-other")
    add_member(school, "unassigned-paper@example.test", role="teacher")
    add_member(school, "unlinked-parent@example.test", role="parent")
    add_member(other, "outside-paper@example.test", role="teacher")
    base = "/api/v1/school/portal/"

    def demo(role: str) -> APIClient:
        client = tenant_client(school)
        login = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert login.status_code == 200
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        return client

    student = demo("student")
    parent = demo("parent")
    teacher = demo("teacher")
    child_id = student.get(f"{base}children/").json()[0]["id"]
    family = f"{base}children/{child_id}/homework/"
    homework_id = student.get(family).json()[0]["id"]
    paper = f"{base}teacher/homework/{homework_id}/paper/"
    with tenant_scope(school.pk):
        assignment = Homework.objects.get(pk=homework_id)
        assignment.due_on = timezone.localdate() - timedelta(days=1)
        assignment.save()
    roster = teacher.get(paper).json()
    assert any(item["id"] == child_id for item in roster)
    assert parent.get(paper).status_code == 403
    assert teacher.post(paper, {"student_id": child_id}, format="json").status_code == 400
    future = (timezone.localdate() + timedelta(days=1)).isoformat()
    assert (
        teacher.post(
            paper, {"student_id": child_id, "received_on": future}, format="json"
        ).status_code
        == 400
    )
    with tenant_scope(school.pk):
        assignment.allow_late = True
        assignment.save()
    marked = teacher.post(paper, {"student_id": child_id}, format="json")
    assert marked.status_code == 201, marked.content
    submission = marked.json()
    assert submission["paper_received_on"] == timezone.localdate().isoformat()
    assert submission["late"] is True
    assert (
        teacher.post(paper, {"student_id": child_id}, format="json").json()["id"]
        == submission["id"]
    )
    assert all(item["id"] != child_id for item in teacher.get(paper).json())
    assert (
        student.post(f"{family}{homework_id}/submission/", {"body": "replacement"}).status_code
        == 400
    )
    assert parent.get(family).json()[0]["marks"] is None
    inbox = "/api/v1/notify/inbox/"
    count = f"{inbox}unread-count/"
    assert not student.get(inbox).json()["results"]
    assert not parent.get(inbox).json()["results"]
    assert student.get(count).json() == {"unread_count": 0}
    assert parent.get(count).json() == {"unread_count": 0}

    review = f"{base}teacher/homework/{homework_id}/submissions/{submission['id']}/review/"
    grade = {
        "marks": "8.50",
        "max_marks": "10.00",
        "feedback": "Show your working.",
        "version": submission["version"],
    }
    assert parent.post(review, grade, format="json").status_code == 403
    for tenant, email in (
        (school, "unassigned-paper@example.test"),
        (other, "outside-paper@example.test"),
    ):
        other_teacher = tenant_client(tenant)
        authenticate(other_teacher, email)
        assert other_teacher.post(review, grade, format="json").status_code == 404
    assert teacher.post(review, {**grade, "marks": "11"}, format="json").status_code == 400
    with (
        patch.object(
            deliver_message,
            "apply_async",
            side_effect=lambda *, args, countdown: deliver_message.run(*args),
        ) as dispatch,
        TestCase.captureOnCommitCallbacks(execute=True),
    ):
        shared = teacher.post(review, grade, format="json")
        assert shared.status_code == 200, shared.content
        assert (
            teacher.post(review, grade, format="json").json()["version"] == shared.json()["version"]
        )
        assert teacher.post(review, {**grade, "marks": "9"}, format="json").status_code == 400
    assert dispatch.call_count == 2
    review_links = []
    read_links = []
    for viewer in (student, parent):
        row = viewer.get(family).json()[0]
        assert (row["marks"], row["max_marks"], row["feedback"]) == (
            "8.50",
            "10.00",
            "Show your working.",
        )
        assert row["reviewed_at"] is not None
        messages = viewer.get(inbox).json()["results"]
        assert len(messages) == 1
        assert "Homework reviewed" in messages[0]["subject"]
        assert "Open Homework" in messages[0]["body"]
        assert grade["feedback"] not in messages[0]["body"]
        assert messages[0]["template_code"] == "homework-review-shared"
        assert messages[0]["read_at"] is None
        assert viewer.get(count).json() == {"unread_count": 1}
        read_links.append(f"{inbox}{messages[0]['id']}/read/")
        target = f"{base}homework/reviews/notifications/{messages[0]['id']}/"
        review_links.append(target)
        detail = viewer.get(target)
        assert detail.status_code == 200, detail.content
        assert detail.headers["Cache-Control"] == "no-store"
        assert detail.json()["title"] == row["title"]
        assert (detail.json()["marks"], detail.json()["max_marks"], detail.json()["feedback"]) == (
            "8.50",
            "10.00",
            grade["feedback"],
        )
    assert parent.get(review_links[0]).status_code == 404
    assert student.get(review_links[1]).status_code == 404
    assert parent.post(read_links[0]).status_code == 404
    assert student.post(read_links[1]).status_code == 404
    assert other_teacher.post(read_links[0]).status_code == 404
    assert other_teacher.get(count).json() == {"unread_count": 0}
    assert student.get(count).json() == {"unread_count": 1}
    first_read = student.post(read_links[0])
    assert first_read.status_code == 200, first_read.content
    assert first_read.json()["read_at"] == student.get(inbox).json()["results"][0]["read_at"]
    assert student.post(read_links[0]).json() == first_read.json()
    assert student.get(count).json() == {"unread_count": 0}
    assert parent.get(count).json() == {"unread_count": 1}
    assert parent.post(read_links[1]).status_code == 200
    assert parent.get(count).json() == {"unread_count": 0}
    assert not teacher.get(inbox).json()["results"]
    unlinked_parent = tenant_client(school)
    authenticate(unlinked_parent, "unlinked-parent@example.test")
    assert unlinked_parent.get(family).status_code == 404
    assert not unlinked_parent.get(inbox).json()["results"]
    assert unlinked_parent.get(review_links[1]).status_code == 404
    with tenant_scope(other.pk):
        assert not Message.objects.exists()
    with tenant_scope(school.pk):
        assert Submission.objects.count() == 1
        assert AuditEvent.objects.filter(
            object_id=submission["id"],
            action="update",
            created_by_id=demo_user("teacher").pk,
        ).exists()
        guardian = GuardianLink.objects.get(student_id=child_id, account=demo_user("parent"))
        guardian.is_void = True
        guardian.save()
    assert parent.get(review_links[1]).status_code == 404
    assert student.get(review_links[0]).status_code == 200
