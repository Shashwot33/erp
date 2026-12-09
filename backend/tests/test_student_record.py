import pytest
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.academics.services import assign_teacher, configure_subject
from packs.school.attendance.models import AttendanceRecord
from packs.school.students.models import Enrollment
from packs.school.students.services import link_guardian, register_student
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_student_record_limits_teacher_family_finance_and_tenant_visibility() -> None:
    school = Tenant.objects.create(slug="student-record", name="School")
    other = Tenant.objects.create(slug="student-record-other", name="Other")
    teacher = add_member(school, "record-teacher@example.test", role="teacher")
    parent = add_member(school, "record-parent@example.test", role="parent")
    add_member(other, "record-outside@example.test", role="admin")

    with tenant_scope(school.pk):
        year, _, first, second = setup_school()
        subject = configure_subject(first.classroom_id, "Mathematics", "math")
        assign_teacher(
            member_id=teacher.pk, year_id=year.pk, section_id=first.pk, subject_id=subject.pk
        )
        linked = register_student(
            {"first_name": "Linked", "last_name": "Student"}, year_id=year.pk, section_id=first.pk
        )
        unlinked = register_student(
            {"first_name": "Other", "last_name": "Student"}, year_id=year.pk, section_id=second.pk
        )
        guardian = create_person({"first_name": "Linked", "last_name": "Guardian"})
        link_guardian(linked.pk, guardian.pk, parent.pk, primary=True)
        AttendanceRecord.objects.create(
            enrollment=Enrollment.objects.get(student=linked),
            status=AttendanceRecord.Status.PRESENT,
            day=timezone.localdate(),
        )

    teacher_client = tenant_client(school)
    authenticate(teacher_client, "record-teacher@example.test")
    path = f"/api/v1/school/students/{linked.pk}/record/"
    forbidden = f"/api/v1/school/students/{unlinked.pk}/record/"
    teacher_response = teacher_client.get(path)
    assert teacher_response.status_code == 200, teacher_response.content
    assert teacher_response.json()["attendance"] == {"present": 1}
    assert teacher_response.json()["fee_balance_paisa"] is None
    assert teacher_client.get(forbidden).status_code == 404

    family = tenant_client(school)
    authenticate(family, "record-parent@example.test")
    assert family.get(path).json()["fee_balance_paisa"] == "0"
    assert family.get(forbidden).status_code == 404

    outsider = tenant_client(other)
    authenticate(outsider, "record-outside@example.test")
    assert outsider.get(path).status_code == 404
    with tenant_scope(school.pk):
        assert (
            AuditEvent.objects.filter(
                action="read_sensitive",
                object_id=linked.pk,
                object_type="school_students.studentprofile",
            ).count()
            == 2
        )
