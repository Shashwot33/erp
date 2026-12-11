from datetime import timedelta

import pytest
from django.utils import timezone
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.notify.models import Channel, Message, Template
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_bulk_undo_restores_exact_state_and_rejects_stale_or_foreign_tokens() -> None:
    school = Tenant.objects.create(name="School", slug="undo-school")
    other = Tenant.objects.create(name="Other", slug="undo-other")
    student = add_member(school, "undo-student@example.test", role="student")
    add_member(school, "undo-parent@example.test", role="parent")
    earlier = timezone.now() - timedelta(days=1)
    with tenant_scope(school.pk):
        template = Template.objects.create(
            code="school-update", channel=Channel.IN_APP, language="en"
        )
        read = Message.objects.create(
            template=template,
            user_id=student.user_id,
            key="read",
            status="sent",
            sent_at=earlier,
            read_at=earlier,
        )
        unread = Message.objects.create(
            template=template,
            user_id=student.user_id,
            key="unread",
            status="sent",
            sent_at=earlier,
        )
    with tenant_scope(other.pk):
        Membership.objects.create(user_id=student.user_id, display_name="Same student")

    client = tenant_client(school)
    parent = tenant_client(school)
    other_school = tenant_client(other)
    authenticate(client, "undo-student@example.test")
    authenticate(parent, "undo-parent@example.test")
    authenticate(other_school, "undo-student@example.test")
    inbox = "/api/v1/notify/inbox/"
    payload = {"message_ids": [str(read.pk), str(unread.pk)], "with_undo": True}
    baseline = client.get(inbox).json()["results"]
    for action, message in (("archive", unread), ("read", unread), ("unread", read)):
        single = {"message_ids": [str(message.pk)], "with_undo": True}
        changed = client.post(f"{inbox}bulk-{action}/", single, format="json")
        assert changed.status_code == 200
        assert changed.json()["undo_token"]
        assert client.post(f"{inbox}bulk-undo/", changed.json(), format="json").status_code == 204
        assert client.get(inbox).json()["results"] == baseline

    for action, count in (("archive", 0), ("read", 0), ("unread", 2)):
        response = client.post(f"{inbox}bulk-{action}/", payload, format="json")
        assert response.status_code == 200, response.content
        undo = {"undo_token": response.json()["undo_token"]}
        assert undo["undo_token"]
        assert client.get(f"{inbox}unread-count/").json() == {"unread_count": count}
        for denied in (parent, other_school):
            assert denied.post(f"{inbox}bulk-undo/", undo, format="json").status_code == 404
        altered = {"undo_token": undo["undo_token"] + "x"}
        assert client.post(f"{inbox}bulk-undo/", altered, format="json").status_code == 400
        assert client.post(f"{inbox}bulk-undo/", undo, format="json").status_code == 204
        assert client.post(f"{inbox}bulk-undo/", undo, format="json").status_code == 204
        assert client.get(inbox).json()["results"] == baseline
        assert client.get(f"{inbox}unread-count/").json() == {"unread_count": 1}
        assert client.get(f"{inbox}?filter=archived").json()["results"] == []
        assert client.get(f"{inbox}?filter=unread").json()["results"][0]["id"] == str(unread.pk)

    assert client.post(f"{inbox}bulk-archive/", payload, format="json").status_code == 200
    archived_results = client.get(f"{inbox}?filter=archived").json()["results"]
    restore = client.post(f"{inbox}bulk-restore/", payload, format="json")
    assert restore.status_code == 200
    assert client.get(inbox).json()["results"] == baseline
    assert client.get(f"{inbox}unread-count/").json() == {"unread_count": 1}
    assert client.post(f"{inbox}bulk-undo/", restore.json(), format="json").status_code == 204
    assert client.get(f"{inbox}?filter=archived").json()["results"] == archived_results
    assert client.get(f"{inbox}?filter=unread").json()["results"] == []
    assert client.get(f"{inbox}unread-count/").json() == {"unread_count": 0}

    assert client.post(f"{inbox}bulk-restore/", payload, format="json").status_code == 200
    archived = client.post(f"{inbox}bulk-archive/", payload, format="json").json()
    assert client.post(f"{inbox}{read.pk}/unread/").status_code == 204
    assert client.post(f"{inbox}bulk-undo/", archived, format="json").status_code == 409
    assert client.get(f"{inbox}?filter=archived").json()["count"] == 2
