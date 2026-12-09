import pytest
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.academics.services import (
    assign_teacher,
    configure_subject,
    create_class,
    create_year,
)
from shared.hr.models import Employee
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_staff_account_links_existing_assignments_without_changing_access() -> None:
    school = Tenant.objects.create(slug="staff-teaching", name="School")
    other = Tenant.objects.create(slug="staff-teaching-other", name="Other")
    admin_email = "staff-teaching-admin@example.test"
    teacher_email = "staff-teaching-teacher@example.test"
    outsider_email = "staff-teaching-other@example.test"
    add_member(school, admin_email, role="admin")
    teacher = add_member(school, teacher_email, role="teacher")
    add_member(other, outsider_email, role="admin")
    with tenant_scope(school.pk):
        person = create_person({"first_name": "Example", "last_name": "Educator"})
        employee = Employee.objects.create(person=person, code="educator")
        second = create_person({"first_name": "Other", "last_name": "Staff"})
        Employee.objects.create(person=second, code="other-staff")
        today = timezone.localdate()
        year = create_year(
            name="Example year", starts_on=today, ends_on=today, calendar="AD", active=True
        )
        room = create_class(program="Example", name="Grade 8", order=8, sections=["A"])
        subject = configure_subject(room.pk, "Science", "science")
        assignment = assign_teacher(
            member_id=teacher.pk,
            year_id=year.pk,
            section_id=room.sections.get().pk,
            subject_id=subject.pk,
        )
    base = "/api/v1/school/records/staff/"
    root = f"{base}{person.pk}/"
    endpoint = f"{root}account/"
    admin = tenant_client(school)
    authenticate(admin, admin_email)
    assert admin.get(root).json()["teaching_assignments"] == []
    assert admin.post(endpoint, {"identifier": outsider_email}).status_code == 400
    teacher_client = tenant_client(school)
    authenticate(teacher_client, teacher_email)
    payload = {"identifier": teacher_email}
    assert teacher_client.post(endpoint, payload).status_code == 403
    other_admin = tenant_client(other)
    authenticate(other_admin, outsider_email)
    assert other_admin.get(root).status_code == 404
    assert other_admin.post(endpoint, payload).status_code == 404

    assert admin.post(endpoint, payload).status_code == 204
    assert admin.post(endpoint, payload).status_code == 204
    assert admin.post(f"{base}{second.pk}/account/", payload).status_code == 400
    data = admin.get(root).json()
    assert data["staff_account_linked"]
    assert data["teaching_assignments"] == [
        {
            "id": str(assignment.pk),
            "classroom": "Grade 8",
            "section": "A",
            "subject": "Science",
            "year": "Example year",
        }
    ]
    assert admin.post(endpoint, {"identifier": ""}).status_code == 204
    assert admin.get(root).json()["teaching_assignments"] == []
    with tenant_scope(school.pk):
        assignment.refresh_from_db()
        assert assignment.teacher_id == teacher.user_id
        assert AuditEvent.objects.filter(object_id=employee.pk, action="update").count() == 2
