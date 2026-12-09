import pytest
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.notify.models import Channel, Message, Template, UserPreference
from shared.notify.services import deliver, enqueue
from test_kernel import add_member, authenticate, tenant_client

URL = "/api/v1/school/portal/notification-preferences/"


@pytest.mark.django_db
def test_portal_preferences_are_private_and_apply_before_delivery() -> None:
    school = Tenant.objects.create(slug="preferences-school", name="School")
    other = Tenant.objects.create(slug="preferences-other", name="Other")
    parent = add_member(school, "prefs-parent@example.test", role="parent")
    add_member(school, "prefs-other-parent@example.test", role="parent")
    add_member(school, "prefs-teacher@example.test", role="teacher")
    add_member(other, "prefs-elsewhere@example.test", role="parent")
    client = tenant_client(school)
    authenticate(client, "prefs-parent@example.test")
    assert client.get(URL).json() == {"sms": True, "email": True}
    assert client.post(URL, {"sms": False}, format="json").status_code == 400
    body = {"sms": False, "email": True}
    for _ in range(2):
        response = client.post(URL, body, format="json")
        assert response.status_code == 200
        assert response.json() == body

    with tenant_scope(school.pk):
        assert UserPreference.objects.filter(user=parent.user).count() == 2
        template = Template.objects.create(
            channel=Channel.SMS, language="en", code="example-preferences", body="Example"
        )
        message = enqueue(
            template,
            key="preferences-delivery",
            user_id=parent.user_id,
            destination="+9779800000000",
            values={},
        )
        assert deliver(message.pk)
        assert Message.objects.get(pk=message.pk).status == "skipped"

    peer = tenant_client(school)
    authenticate(peer, "prefs-other-parent@example.test")
    assert peer.get(URL).json() == {"sms": True, "email": True}
    teacher = tenant_client(school)
    authenticate(teacher, "prefs-teacher@example.test")
    assert teacher.post(URL, body, format="json").status_code == 403
    outside = tenant_client(other)
    authenticate(outside, "prefs-elsewhere@example.test")
    assert outside.get(URL).json() == {"sms": True, "email": True}
    with tenant_scope(other.pk):
        assert not UserPreference.objects.exists()
