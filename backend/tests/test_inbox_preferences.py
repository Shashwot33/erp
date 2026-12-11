import pytest
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_inbox_filters_persist_across_logins_and_stay_account_and_tenant_scoped() -> None:
    school = Tenant.objects.create(name="School", slug="preferences-school")
    other = Tenant.objects.create(name="Other", slug="preferences-other")
    student_email = "filter-student@example.test"
    parent_email = "filter-parent@example.test"
    student_member = add_member(school, student_email, role="student")
    add_member(school, parent_email, role="parent")
    with tenant_scope(other.pk):
        Membership.objects.create(user_id=student_member.user_id, display_name="Same student")

    path = "/api/v1/notify/inbox/preferences/"
    assert tenant_client(school).get(path).status_code == 401
    student, parent, second_device, other_device = (
        tenant_client(school),
        tenant_client(school),
        tenant_client(school),
        tenant_client(other),
    )
    authenticate(student, student_email)
    authenticate(parent, parent_email)
    authenticate(other_device, student_email)
    assert student.get(path).json() == {"query": None}
    filters = {
        "query": "filter=archived&sort=oldest&type=homework&search=assembly&period=last_7_days"
    }
    saved = student.post(path, filters, format="json")
    assert saved.status_code == 200, saved.content
    assert saved.json() == filters
    authenticate(second_device, student_email)
    assert second_device.get(path).json() == filters
    assert parent.get(path).json() == {"query": None}
    assert other_device.get(path).json() == {"query": None}
    parent_filters = {"query": "filter=unread&from_date=2026-12-01&to_date=2026-12-11"}
    assert parent.post(path, parent_filters, format="json").json() == parent_filters
    invalid = {"query": "period=today&from_date=2026-12-01"}
    assert student.post(path, invalid, format="json").status_code == 400
    assert second_device.get(path).json() == filters
    assert second_device.post(path, {"query": ""}, format="json").json() == {"query": ""}
    assert student.get(path).json() == {"query": ""}
    assert parent.get(path).json() == parent_filters
