from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.notify.models import Channel, Message, Template
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_mark_all_read_clears_every_page_for_only_the_signed_in_recipient() -> None:
    school = Tenant.objects.create(name="School", slug="read-school")
    other = Tenant.objects.create(name="Other", slug="read-other")
    student_email = "read-student@example.test"
    parent_email = "read-parent@example.test"
    student_member = add_member(school, student_email, role="student")
    parent_member = add_member(school, parent_email, role="parent")
    earlier = datetime(2026, 12, 10, 18, 15, tzinfo=UTC)

    with tenant_scope(school.pk):
        template = Template.objects.create(
            code="school-update", channel=Channel.IN_APP, language="en"
        )
        sms = Template.objects.create(code="school-update", channel=Channel.SMS, language="en")
        homework = Template.objects.create(
            code="homework-review-shared", channel=Channel.IN_APP, language="en"
        )
        for sequence in range(51):
            Message.objects.create(
                template=template,
                user_id=student_member.user_id,
                key=f"student:{sequence}",
                status="sent",
                subject="Assembly schedule" if sequence == 0 else "",
                sent_at=earlier - timedelta(days=1) if sequence == 0 else earlier,
            )
        Message.objects.create(
            template=template,
            user_id=parent_member.user_id,
            key="parent",
            status="sent",
            sent_at=earlier,
            body="Private assembly details",
        )
        already_read = Message.objects.create(
            template=homework,
            user_id=student_member.user_id,
            key="already-read",
            status="sent",
            sent_at=earlier,
            read_at=earlier,
            body="Assembly starts at nine",
        )
        pending = Message.objects.create(
            template=template, user_id=student_member.user_id, key="pending"
        )
        sent_sms = Message.objects.create(
            template=sms,
            user_id=student_member.user_id,
            key="sms",
            status="sent",
            sent_at=earlier,
        )
    with tenant_scope(other.pk):
        Membership.objects.create(user_id=student_member.user_id, display_name="Same student")
        other_template = Template.objects.create(
            code="school-update", channel=Channel.IN_APP, language="en"
        )
        Message.objects.create(
            template=other_template,
            user_id=student_member.user_id,
            key="other-tenant",
            status="sent",
            sent_at=earlier,
            subject="Other school assembly",
        )

    student, parent, same_student_other_school = (
        tenant_client(school),
        tenant_client(school),
        tenant_client(other),
    )
    authenticate(student, student_email)
    authenticate(parent, parent_email)
    authenticate(same_student_other_school, student_email)
    inbox = "/api/v1/notify/inbox/"
    read_all = f"{inbox}read-all/"
    count = f"{inbox}unread-count/"
    unread = f"{inbox}?filter=unread"
    assert tenant_client(school).post(read_all).status_code == 401
    assert tenant_client(school).get(unread).status_code == 401
    assert student.get(count).json() == {"unread_count": 51}
    assert len(student.get(inbox).json()["results"]) == 50
    search = f"{inbox}?search=aSsEmBlY"
    matches = student.get(search).json()["results"]
    assert [(item["subject"], item["body"]) for item in matches] == [
        ("", "Assembly starts at nine"),
        ("Assembly schedule", ""),
    ]
    assert student.get(f"{search}&filter=unread").json()["results"] == [matches[1]]
    assert student.get(f"{search}&type=homework&sort=oldest&from_date=2026-12-11").json()[
        "results"
    ] == [matches[0]]
    assert student.get(f"{search}&type=general&filter=unread&sort=oldest").json()["results"] == [
        matches[1]
    ]
    assert parent.get(f"{search}&type=homework").json()["results"] == []
    assert same_student_other_school.get(f"{search}&type=homework").json()["results"] == []
    assert student.get(f"{inbox}?type=invalid").status_code == 400
    assert (
        student.get(f"{search}&sort=oldest&from_date=2026-12-10").json()["results"] == matches[::-1]
    )
    assert student.get(f"{inbox}?sort=invalid").status_code == 400
    with patch("shared.notify.views.timezone.localdate", return_value=date(2026, 12, 11)):
        assert student.get(f"{search}&period=today").json()["results"] == [matches[0]]
        assert student.get(f"{search}&filter=unread&period=last_7_days").json()["results"] == [
            matches[1]
        ]
    with patch("shared.notify.views.timezone.localdate", return_value=date(2026, 12, 17)):
        assert student.get(f"{search}&period=last_7_days").json()["results"] == [matches[0]]
    with patch("shared.notify.views.timezone.localdate", return_value=date(2027, 1, 9)):
        assert student.get(f"{search}&period=last_30_days").json()["results"] == [matches[0]]
    assert student.get(f"{inbox}?period=invalid").status_code == 400
    assert student.get(f"{inbox}?period=today&from_date=2026-12-11").status_code == 400
    assert student.get(f"{search}&from_date=2026-12-11&to_date=2026-12-11").json()["results"] == [
        matches[0]
    ]
    assert student.get(f"{search}&filter=unread&to_date=2026-12-10").json()["results"] == [
        matches[1]
    ]
    assert student.get(f"{inbox}?from_date=2026-12-11&to_date=2026-12-10").status_code == 400
    assert student.get(f"{inbox}?from_date=invalid").status_code == 400
    assert parent.get(search).json()["results"][0]["body"] == "Private assembly details"
    assert same_student_other_school.get(search).json()["results"][0]["subject"] == (
        "Other school assembly"
    )
    assert student.get(f"{inbox}?filter=all").json()["count"] == 52
    first_unread_page = student.get(unread).json()
    assert first_unread_page["count"] == 51
    assert len(first_unread_page["results"]) == 50
    assert all(item["read_at"] is None for item in first_unread_page["results"])
    assert student.get(f"{unread}&sort=oldest").json()["results"][0] == matches[1]
    remaining = student.get(f"{unread}&page=2").json()["results"]
    assert len(remaining) == 1 and remaining[0]["read_at"] is None
    assert parent.get(unread).json()["count"] == 1
    assert same_student_other_school.get(unread).json()["count"] == 1
    assert student.get(f"{inbox}?filter=invalid").status_code == 400
    mark_with_undo = {"with_undo": True}
    marked = student.post(read_all, mark_with_undo, format="json")
    assert marked.status_code == 200
    assert student.get(count).json() == {"unread_count": 0}
    assert student.post(read_all, mark_with_undo, format="json").json() == {"undo_token": None}
    undo_all = f"{inbox}bulk-undo/"
    assert parent.post(undo_all, marked.json(), format="json").status_code == 404
    assert same_student_other_school.post(undo_all, marked.json(), format="json").status_code == 404
    assert student.post(undo_all, marked.json(), format="json").status_code == 204
    assert student.post(undo_all, marked.json(), format="json").status_code == 204
    assert student.get(count).json() == {"unread_count": 51}
    assert len(student.get(f"{unread}&page=2").json()["results"]) == 1
    with tenant_scope(school.pk):
        assert Message.objects.get(pk=already_read.pk).read_at == earlier
    assert student.post(read_all).status_code == 204
    assert student.get(count).json() == {"unread_count": 0}
    assert student.get(unread).json()["results"] == []
    assert parent.get(unread).json()["count"] == 1
    assert same_student_other_school.get(unread).json()["count"] == 1
    assert all(item["read_at"] for item in student.get(f"{inbox}?page=2").json()["results"])
    assert parent.get(count).json() == {"unread_count": 1}

    assert same_student_other_school.get(count).json() == {"unread_count": 1}
    assert parent.post(read_all).status_code == 204
    assert parent.get(count).json() == {"unread_count": 0}

    with tenant_scope(school.pk):
        marks = set(
            Message.objects.filter(key__startswith="student:").values_list("read_at", flat=True)
        )
        assert len(marks) == 1 and None not in marks
    assert student.post(read_all).status_code == 204
    with tenant_scope(school.pk):
        assert (
            set(
                Message.objects.filter(key__startswith="student:").values_list("read_at", flat=True)
            )
            == marks
        )
        assert Message.objects.get(pk=already_read.pk).read_at == earlier
        assert Message.objects.get(pk=pending.pk).read_at is None
        assert Message.objects.get(pk=sent_sms.pk).read_at is None

    student_unread = f"{inbox}{already_read.pk}/unread/"
    assert tenant_client(school).post(student_unread).status_code == 401
    assert parent.post(student_unread).status_code == 404
    assert same_student_other_school.post(student_unread).status_code == 404
    assert student.post(f"{inbox}{pending.pk}/unread/").status_code == 404
    assert student.post(f"{inbox}{sent_sms.pk}/unread/").status_code == 404
    assert student.post(student_unread).status_code == 204
    assert student.get(count).json() == {"unread_count": 1}
    result = student.get(unread).json()["results"]
    assert [(item["id"], item["read_at"]) for item in result] == [(str(already_read.pk), None)]
    with tenant_scope(school.pk):
        version = Message.objects.get(pk=already_read.pk).version
    assert student.post(student_unread).status_code == 204
    assert student.get(count).json() == {"unread_count": 1}
    assert parent.get(count).json() == {"unread_count": 0}
    assert same_student_other_school.get(count).json() == {"unread_count": 1}
    with tenant_scope(school.pk):
        assert Message.objects.get(pk=already_read.pk).version == version
    parent_message = parent.get(inbox).json()["results"][0]["id"]
    assert parent.post(f"{inbox}{parent_message}/unread/").status_code == 204
    assert parent.get(count).json() == {"unread_count": 1}
    assert parent.get(unread).json()["results"][0]["id"] == parent_message

    archive = f"{inbox}{already_read.pk}/archive/"
    restore = f"{inbox}{already_read.pk}/restore/"
    archived = f"{inbox}?filter=archived"
    assert tenant_client(school).post(archive).status_code == 401
    assert parent.post(archive).status_code == 404
    assert same_student_other_school.post(restore).status_code == 404
    assert student.post(f"{inbox}{sent_sms.pk}/archive/").status_code == 404
    assert student.post(archive).status_code == 204
    item = student.get(archived).json()["results"][0]
    assert item["id"] == str(already_read.pk)
    assert item["archived_at"] and item["read_at"] is None
    assert student.get(f"{search}&filter=archived").json()["results"] == [item]
    assert student.get(f"{search}&filter=archived&type=homework").json()["results"] == [item]
    assert student.get(f"{search}&filter=archived&type=general").json()["results"] == []
    assert student.get(f"{search}&filter=archived&sort=oldest").json()["results"] == [item]
    with patch("shared.notify.views.timezone.localdate", return_value=date(2026, 12, 11)):
        assert student.get(f"{search}&filter=archived&period=today").json()["results"] == [item]
    assert student.get(f"{search}&filter=archived&from_date=2026-12-11").json()["results"] == [item]
    assert student.post(archive).status_code == 204
    assert student.get(archived).json()["results"] == [item]
    assert student.get(count).json() == {"unread_count": 0}
    assert student.get(unread).json()["results"] == []
    assert student.get(inbox).json()["count"] == 51
    assert parent.get(archived).json()["results"] == []
    assert same_student_other_school.get(archived).json()["results"] == []
    assert student.post(read_all).status_code == 204
    assert student.post(restore).status_code == 204
    assert student.post(restore).status_code == 204
    assert student.get(archived).json()["results"] == []
    assert student.get(count).json() == {"unread_count": 1}
    assert student.get(unread).json()["results"][0]["id"] == str(already_read.pk)

    assert parent.post(read_all).status_code == 204
    parent_read_at = parent.get(inbox).json()["results"][0]["read_at"]
    assert parent.post(f"{inbox}{parent_message}/archive/").status_code == 204
    assert parent.get(inbox).json()["results"] == []
    assert parent.get(archived).json()["results"][0]["read_at"] == parent_read_at
    assert parent.post(f"{inbox}{parent_message}/restore/").status_code == 204
    assert parent.get(inbox).json()["results"][0]["read_at"] == parent_read_at
    assert parent.get(count).json() == {"unread_count": 0}

    bulk_archive = f"{inbox}bulk-archive/"
    bulk_restore = f"{inbox}bulk-restore/"
    student_rows = student.get(inbox).json()["results"]
    read_id = next(item["id"] for item in student_rows if item["read_at"])
    student_ids = [str(already_read.pk), read_id]
    payload = {"message_ids": student_ids}
    assert student.post(bulk_archive, {"message_ids": []}, format="json").status_code == 400
    assert (
        student.post(
            bulk_archive, {"message_ids": [*student_ids, parent_message]}, format="json"
        ).status_code
        == 404
    )
    assert (
        student.post(
            bulk_archive, {"message_ids": [*student_ids, str(sent_sms.pk)]}, format="json"
        ).status_code
        == 404
    )
    assert student.get(archived).json()["results"] == []
    assert tenant_client(school).post(bulk_archive, payload, format="json").status_code == 401
    assert same_student_other_school.post(bulk_archive, payload, format="json").status_code == 404
    assert student.post(bulk_archive, payload, format="json").status_code == 204
    archived_rows = student.get(archived).json()["results"]
    assert {item["id"] for item in archived_rows} == set(student_ids)
    assert student.get(count).json() == {"unread_count": 0}
    assert (
        student.post(
            bulk_archive, {"message_ids": [*student_ids, read_id]}, format="json"
        ).status_code
        == 204
    )
    assert student.get(archived).json()["results"] == archived_rows
    assert parent.post(bulk_restore, payload, format="json").status_code == 404
    assert student.post(bulk_restore, payload, format="json").status_code == 204
    assert student.get(archived).json()["results"] == []
    assert student.get(count).json() == {"unread_count": 1}
    assert student.get(unread).json()["results"][0]["id"] == str(already_read.pk)

    bulk_read = f"{inbox}bulk-read/"
    bulk_unread = f"{inbox}bulk-unread/"
    assert tenant_client(school).post(bulk_read, payload, format="json").status_code == 401
    assert parent.post(bulk_read, payload, format="json").status_code == 404
    assert same_student_other_school.post(bulk_unread, payload, format="json").status_code == 404
    mixed = {"message_ids": [*student_ids, parent_message]}
    assert student.post(bulk_read, mixed, format="json").status_code == 404
    assert student.get(count).json() == {"unread_count": 1}
    original_read_at = next(item["read_at"] for item in archived_rows if item["id"] == read_id)
    assert student.post(bulk_read, payload, format="json").status_code == 204
    with tenant_scope(school.pk):
        assert Message.objects.get(pk=read_id).read_at == datetime.fromisoformat(original_read_at)
    assert student.get(unread).json()["results"] == []
    assert student.get(count).json() == {"unread_count": 0}
    assert student.post(bulk_unread, mixed, format="json").status_code == 404
    assert student.get(count).json() == {"unread_count": 0}
    assert student.post(bulk_unread, payload, format="json").status_code == 204
    assert student.post(bulk_unread, payload, format="json").status_code == 204
    assert student.get(count).json() == {"unread_count": 2}
    assert {item["id"] for item in student.get(unread).json()["results"]} == set(student_ids)
    assert parent.get(count).json() == {"unread_count": 0}
    assert (
        parent.post(bulk_unread, {"message_ids": [parent_message]}, format="json").status_code
        == 204
    )
    assert parent.get(count).json() == {"unread_count": 1}
