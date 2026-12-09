import pytest
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.students.models import DirectoryLink, GuardianLink
from packs.school.students.services import link_guardian, register_student
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_directory_grouping_replays_and_undo_preserve_records_and_access() -> None:
    school = Tenant.objects.create(slug="directory-link-school", name="School")
    other = Tenant.objects.create(slug="directory-link-other", name="Other")
    add_member(school, "link-admin@example.test", role="admin")
    parent = add_member(school, "link-parent@example.test", role="parent")
    add_member(other, "link-other@example.test", role="admin")
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        child = register_student(
            {"first_name": "Example", "last_name": "Child"}, year_id=year.pk, section_id=section.pk
        )
        main = create_person({"first_name": "Primary", "last_name": "Guardian"})
        secondary = create_person({"first_name": "Secondary", "last_name": "Guardian"})
        link_guardian(child.pk, main.pk)
        link_guardian(child.pk, secondary.pk, parent.pk)

    root = "/api/v1/school/records/guardian/"
    payload = {"source_id": str(secondary.pk), "primary_id": str(main.pk)}
    admin = tenant_client(school)
    authenticate(admin, "link-admin@example.test")
    family = tenant_client(school)
    authenticate(family, "link-parent@example.test")
    outsider = tenant_client(other)
    authenticate(outsider, "link-other@example.test")
    assert family.post(f"{root}links/", payload, format="json").status_code == 403
    assert outsider.post(f"{root}links/", payload, format="json").status_code == 404

    linked = admin.post(f"{root}links/", payload, format="json")
    assert linked.status_code == 200, linked.content
    link_id = linked.json()["id"]
    assert admin.post(f"{root}links/", payload, format="json").json()["id"] == link_id
    reversed_pair = {"source_id": str(main.pk), "primary_id": str(secondary.pk)}
    assert admin.post(f"{root}links/", reversed_pair, format="json").status_code == 400
    assert admin.get(root).json()["count"] == 1
    assert admin.get(root, {"q": "Secondary"}).json()["count"] == 1
    assert admin.get(f"{root}{main.pk}/").json()["links"][0]["id"] == link_id
    assert family.get(f"/api/v1/school/students/{child.pk}/").status_code == 200

    undo = f"{root}links/{link_id}/"
    assert outsider.delete(undo).status_code == 404
    assert admin.delete(undo).status_code == 204
    assert admin.delete(undo).status_code == 204
    assert admin.get(root).json()["count"] == 2
    with tenant_scope(school.pk):
        assert DirectoryLink.objects.get(pk=link_id).is_void
        assert GuardianLink.objects.count() == 2
        assert set(
            AuditEvent.objects.filter(object_id=link_id).values_list("action", flat=True)
        ) == {"create", "void"}
