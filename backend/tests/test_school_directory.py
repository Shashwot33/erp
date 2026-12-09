import pytest
from kernel.people.services import add_contact, create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.students.services import link_guardian, register_student
from shared.hr.models import Employee
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_school_directory_access_sibling_search_and_csv() -> None:
    school = Tenant.objects.create(slug="records-directory", name="Directory")
    other = Tenant.objects.create(slug="records-other", name="Other")
    add_member(school, "directory-admin@example.test", role="admin")
    add_member(school, "directory-teacher@example.test", role="teacher")
    add_member(other, "directory-outsider@example.test", role="admin")
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        guardian = create_person({"first_name": "=Family", "last_name": "Contact"})
        add_contact(guardian.pk, phone="+9779800000011", email="", whatsapp=False)
        for name in ("One", "Two"):
            student = register_student(
                {"first_name": name, "last_name": "Child"}, year_id=year.pk, section_id=section.pk
            )
            link_guardian(student.pk, guardian.pk)
        staff = create_person({"first_name": "Demo", "last_name": "Staff"})
        Employee.objects.create(person=staff, code="fixture")

    base = "/api/v1/school/records/"
    admin = tenant_client(school)
    authenticate(admin, "directory-admin@example.test")
    found = admin.get(f"{base}guardian/", {"q": "000011"})
    assert found.status_code == 200
    assert [row["id"] for row in found.json()["results"]] == [str(guardian.pk)]
    assert len(admin.get(f"{base}guardian/{guardian.pk}/").json()["children"]) == 2
    assert admin.get(f"{base}staff/").json()["count"] == 1
    report = admin.get(f"{base}guardian/export/", {"q": "000011"})
    assert report.status_code == 200
    assert b"'=Family" in report.content
    assert b"+977" not in report.content

    teacher = tenant_client(school)
    authenticate(teacher, "directory-teacher@example.test")
    assert teacher.get(f"{base}guardian/export/").status_code == 403
    assert teacher.get(f"{base}staff/").status_code == 403
    outsider = tenant_client(other)
    authenticate(outsider, "directory-outsider@example.test")
    assert outsider.get(f"{base}guardian/{guardian.pk}/").status_code == 404

    duplicate_view = f"{base}duplicate-signals/"
    assert teacher.get(duplicate_view).status_code == 403
    with tenant_scope(other.pk):
        unrelated = create_person({"first_name": "Other", "last_name": "School"})
        add_contact(unrelated.pk, phone="+9779800000011", email="", whatsapp=False)
    assert admin.get(duplicate_view).json() == []
    with tenant_scope(school.pk):
        duplicate = create_person({"first_name": "Possible", "last_name": "Duplicate"})
        add_contact(duplicate.pk, phone="+9779800000011", email="", whatsapp=False)
        add_contact(duplicate.pk, phone="+9779800000011", email="", whatsapp=False)
    assert admin.get(duplicate_view).json() == [
        {"channel": "phone", "value": "+9779800000011", "matches": 2}
    ]
