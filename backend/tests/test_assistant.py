import pytest
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.assistant.catalog import FAMILY
from packs.school.assistant.services import match
from packs.school.attendance.models import AttendanceRecord
from packs.school.students.models import Enrollment
from packs.school.students.services import link_guardian, register_student
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school

URL = "/api/v1/assistant/ask/"


def test_bilingual_matching_and_ambiguity() -> None:
    english = match("What are my outstanding fees?", FAMILY)
    nepali = match("कति शुल्क बाँकी छ?", FAMILY)
    assert english and nepali and english.code == nepali.code == "balance"
    assert match("fees results", FAMILY) is None
    assert match("run database query", FAMILY) is None


@pytest.mark.django_db
def test_family_assistant_checks_child_and_audits_without_storing_question() -> None:
    tenant = Tenant.objects.create(slug="assistant-family", name="Family school")
    other = Tenant.objects.create(slug="assistant-other", name="Other school")
    parent = add_member(tenant, "assistant-parent@example.test", role="parent")
    with tenant_scope(tenant.pk):
        year, _, section, _ = setup_school()
        student = register_student(
            {"first_name": "First", "last_name": "Child"},
            year_id=year.pk,
            section_id=section.pk,
        )
        unlinked = register_student(
            {"first_name": "Other", "last_name": "Child"},
            year_id=year.pk,
            section_id=section.pk,
        )
        enrollment = Enrollment.objects.get(student=student)
        guardian = create_person({"first_name": "Family", "last_name": "Contact"})
        link_guardian(student.pk, guardian.pk, parent.pk, primary=True)
        AttendanceRecord.objects.create(
            enrollment=enrollment, day=timezone.localdate(), status=AttendanceRecord.Status.PRESENT
        )
    client = tenant_client(tenant)
    assert client.post(URL, {"question": "attendance", "surface": "family"}).status_code == 401
    session = authenticate(client, "assistant-parent@example.test")
    question = "Show attendance for my child, private phrase"
    answer = client.post(
        URL,
        {"question": question, "surface": "family", "student_id": str(student.pk)},
        format="json",
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["attendance"] == {"present": 1}
    denied = client.post(
        URL,
        {"question": "fees", "surface": "family", "student_id": str(unlinked.pk)},
        format="json",
    )
    assert denied.status_code == 404
    wrong_tenant = tenant_client(other)
    wrong_tenant.credentials(HTTP_AUTHORIZATION=f"Bearer {session['access']}")
    assert (
        wrong_tenant.post(URL, {"question": "attendance", "surface": "family"}).status_code == 401
    )

    with tenant_scope(tenant.pk):
        entries = AuditEvent.objects.filter(object_type="school_assistant")
        query = entries.get(action="assistant_query", after__topic="attendance_overview")
        assert query.created_by_id == parent.user_id
        assert question not in str(list(entries.values("before", "after")))
        assert entries.filter(action="read_sensitive", object_id=student.pk).exists()


@pytest.mark.django_db
def test_workspace_guidance_respects_grants_and_flags() -> None:
    tenant = Tenant.objects.create(slug="assistant-staff", name="Staff school")
    add_member(tenant, "assistant-teacher@example.test", role="teacher")
    client = tenant_client(tenant)
    authenticate(client, "assistant-teacher@example.test")

    def ask(question: str) -> str:
        response = client.post(URL, {"question": question, "surface": "workspace"}, format="json")
        assert response.status_code == 200, response.content
        return str(response.json()["destination"])

    assert ask("How do I mark attendance?") == "attendance"
    assert ask("Show the journal ledger") == ""
    with tenant_scope(tenant.pk):
        FeatureFlag.objects.create(code="attendance", enabled=False)
    assert ask("How do I mark attendance?") == ""
    with tenant_scope(tenant.pk):
        FeatureFlag.objects.create(code="assistant", enabled=False)
    assert client.post(URL, {"question": "attendance", "surface": "workspace"}).status_code == 404
