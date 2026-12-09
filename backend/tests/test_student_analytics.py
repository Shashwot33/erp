import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.attendance.models import AttendanceRecord
from packs.school.exams.models import Exam, Result
from packs.school.homework.models import Homework, Submission
from packs.school.students.models import Enrollment
from rest_framework.test import APIClient
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_progress_is_scoped_and_excludes_period_counts_and_unpublished_results() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="analytics-other", name="Other")
    outside_email = "analytics-outside@example.test"
    unrelated_email = "analytics-unassigned@example.test"
    add_member(other, outside_email, role="admin")
    add_member(school, unrelated_email, role="teacher")

    def sign_in(role: str) -> APIClient:
        client = tenant_client(school)
        response = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return client

    today = timezone.localdate()
    with tenant_scope(school.pk):
        enrollment = Enrollment.objects.get(student__number="DEMO-001")
        student = enrollment.student
        AttendanceRecord.objects.create(enrollment=enrollment, day=today, status="late")
        AttendanceRecord.objects.create(
            enrollment=enrollment, day=today, period="one", status="late"
        )
        homework = Homework.objects.get(section=enrollment.section)
        Submission.objects.create(homework=homework, student=student, body="Example")
        exam = Exam.objects.get(section=enrollment.section)
        result = Result.objects.create(
            exam=exam, enrollment=enrollment, score=8800, grade_points=350, passed=True
        )
    url = f"/api/v1/school/students/{student.pk}/progress/"
    teacher = sign_in("teacher")
    assert teacher.get(url).status_code == 404
    for tenant in (school, other):
        with tenant_scope(tenant.pk):
            FeatureFlag.objects.create(code="school-student-analytics", enabled=True)
    data = teacher.get(url)
    assert data.status_code == 200, data.content
    result_data = data.json()
    assert result_data == {
        "attendance": [{"month": today.replace(day=1).isoformat(), "status": "late", "total": 1}],
        "results": [],
        "homework_assigned": 1,
        "homework_submitted": 1,
    }
    with tenant_scope(school.pk):
        exam.published_on = today
        exam.save()
    assert teacher.get(url).json()["results"] == [
        {
            "id": str(result.pk),
            "name": exam.name,
            "published_on": today.isoformat(),
            "score_basis_points": 8800,
        }
    ]
    assert sign_in("parent").get(url).status_code == 403
    for tenant, email in ((school, unrelated_email), (other, outside_email)):
        client = tenant_client(tenant)
        authenticate(client, email)
        assert client.get(url).status_code == 404
