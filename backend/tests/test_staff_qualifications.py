import pytest
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.hr.models import Employee, StaffQualification
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_staff_qualification_is_scoped_and_voided() -> None:
    school = Tenant.objects.create(slug="qualification-school", name="School")
    other = Tenant.objects.create(slug="qualification-other", name="Other")
    add_member(school, "qualification-admin@example.test", role="admin")
    add_member(school, "qualification-teacher@example.test", role="teacher")
    add_member(other, "qualification-other@example.test", role="admin")
    with tenant_scope(school.pk):
        staff = create_person({"first_name": "Example", "last_name": "Educator"})
        Employee.objects.create(person=staff, code="example")
    root = f"/api/v1/school/records/staff/{staff.pk}/"
    command = f"{root}qualifications/"
    payload = {"title": "Example certificate", "institution": "Example institution"}
    admin = tenant_client(school)
    authenticate(admin, "qualification-admin@example.test")
    created = admin.post(command, payload, format="json")
    assert created.status_code == 200, created.content
    key = created.json()["id"]
    assert admin.post(command, payload, format="json").json()["id"] == key
    assert admin.get(root).json()["qualifications"][0]["title"] == payload["title"]

    teacher = tenant_client(school)
    authenticate(teacher, "qualification-teacher@example.test")
    assert teacher.post(command, payload, format="json").status_code == 403
    assert teacher.delete(f"{command}{key}/").status_code == 403
    outsider = tenant_client(other)
    authenticate(outsider, "qualification-other@example.test")
    assert outsider.post(command, payload, format="json").status_code == 404
    assert outsider.delete(f"{command}{key}/").status_code == 404

    assert admin.delete(f"{command}{key}/").status_code == 204
    assert admin.get(root).json()["qualifications"] == []
    with tenant_scope(school.pk):
        assert StaffQualification.objects.get(pk=key).is_void
        assert set(AuditEvent.objects.filter(object_id=key).values_list("action", flat=True)) == {
            "create",
            "void",
        }
