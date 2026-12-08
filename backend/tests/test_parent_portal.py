import pytest
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.students.services import link_guardian, register_student
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_family_portal_child_endpoints_reject_unlinked_records() -> None:
    school = Tenant.objects.create(slug="family", name="Family")
    member = add_member(school, "family@example.test", role="parent")
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        own = register_student(
            {"first_name": "Maya", "last_name": "Shah"},
            year_id=year.pk,
            section_id=section.pk,
        )
        other = register_student(
            {"first_name": "Gita", "last_name": "Rai"},
            year_id=year.pk,
            section_id=section.pk,
        )
        parent = create_person({"first_name": "Rina", "last_name": "Shah"})
        link_guardian(own.pk, parent.pk, member.pk)
    client = tenant_client(school)
    authenticate(client, "family@example.test")
    path = "/api/v1/school/portal/children/"
    assert [row["id"] for row in client.get(path).json()] == [str(own.pk)]
    for suffix in ("dashboard", "bills", "payments", "results", "notices", "homework", "teachers"):
        assert client.get(f"{path}{own.pk}/{suffix}/").status_code == 200
        assert client.get(f"{path}{other.pk}/{suffix}/").status_code == 404
