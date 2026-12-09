from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth.hashers import check_password
from django.test import override_settings
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.identity import services
from packs.school.identity.models import FakeMailbox, Mailbox
from packs.school.identity.names import address_part
from packs.school.students.services import end_enrollment, register_student
from shared.hr.models import Employee
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


def test_nepali_names_produce_ascii_aliases() -> None:
    assert address_part("राम", "first") == "raam"
    assert address_part("शर्मा", "last") == "sharmaa"
    assert address_part(" Zoë ", "first") == "zoe"


@pytest.mark.django_db
@override_settings(DEBUG=True, SCHOOL_MAILBOX_FAKE_ENABLED=True)
def test_mailbox_collision_replay_claim_suspension_and_tenant_isolation() -> None:
    school = Tenant.objects.create(slug="mailbox-school", name="Example")
    other = Tenant.objects.create(slug="mailbox-other", name="Other")
    add_member(school, "mailbox-admin@example.test", role="admin")
    add_member(other, "other-mailbox-admin@example.test", role="admin")
    queue = "/api/v1/school/identity/queue/"
    client = tenant_client(school)
    authenticate(client, "mailbox-admin@example.test")
    domain = client.put(
        "/api/v1/school/identity/domain/", {"domain": "School.example.test"}, format="json"
    )
    assert domain.status_code == 200, domain.content
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        student = register_student(
            {"first_name": "राम", "last_name": "शर्मा"}, year_id=year.pk, section_id=section.pk
        )
        duplicate = register_student(
            {"first_name": "राम", "last_name": "शर्मा"}, year_id=year.pk, section_id=section.pk
        )
        staff = create_person({"first_name": "राम", "last_name": "शर्मा"})
        Employee.objects.create(person=staff, code="sample")
        primary = Mailbox.objects.get(person=student.person)
        second = Mailbox.objects.get(person=staff)
        assert primary.address == "raam.sharmaa.1@school.example.test"
        assert (
            Mailbox.objects.get(person=duplicate.person).address
            == "raam.sharmaa.2@school.example.test"
        )
        assert second.address == "raam.sharmaa@school.example.test"
        assert services.process(primary.pk) == services.process(primary.pk) == "created"
        assert FakeMailbox.objects.count() == 1

    url = f"{queue}{primary.pk}/claim/"
    password = client.post(url, {}, format="json")
    assert password.status_code == 200, password.content
    assert client.post(url, {}, format="json").status_code == 400
    assert (
        client.post(f"{queue}{primary.pk}/action/", {"action": "reset"}, format="json").status_code
        == 204
    )
    with tenant_scope(school.pk):
        fake = FakeMailbox.objects.get()
        assert fake.must_change_password
        assert check_password(password.json()["password"], fake.initial_password_hash)
        assert "initial_password_hash" not in str(
            list(
                AuditEvent.objects.filter(object_type="school_identity.fakemailbox").values("after")
            )
        )
        assert services.process(primary.pk) == "created"
        assert not check_password(
            password.json()["password"], FakeMailbox.objects.get().initial_password_hash
        )
        services.configure_domain("school.example.test", suspension_grace_days=2)
        moment = timezone.now()
        end_enrollment(student.pk, "graduated")
        assert services.process(primary.pk) == "pending"
        with patch("django.utils.timezone.now", return_value=moment + timedelta(days=3)):
            assert services.process(primary.pk) == "suspended"
        assert FakeMailbox.objects.get().suspended

    other_client = tenant_client(other)
    authenticate(other_client, "other-mailbox-admin@example.test")
    assert other_client.get(queue).json()["results"] == []
    assert other_client.post(url, {}, format="json").status_code == 404
