import pytest
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.students.services import link_guardian, register_student
from packs.school.wallet.models import Wallet, WalletTransaction
from packs.school.wallet.selectors import approved_credit_limit
from shared.finance.models import JournalEntry
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_credit_approval_requires_current_guardian_and_never_increases_automatically() -> None:
    school = Tenant.objects.create(slug="credit-school", name="Credit school")
    other = Tenant.objects.create(slug="credit-other", name="Other school")
    add_member(school, "credit-admin@example.test", role="admin")
    add_member(other, "credit-outsider@example.test", role="admin")
    parent = add_member(school, "credit-parent@example.test", role="parent")
    successor = add_member(school, "credit-successor@example.test", role="parent")
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        student = register_student(
            {"first_name": "Maya", "last_name": "Shah"}, year_id=year.pk, section_id=section.pk
        )
        guardian = create_person({"first_name": "Parent", "last_name": "Shah"})
        replacement = create_person({"first_name": "Replacement", "last_name": "Shah"})
        link = link_guardian(student.pk, guardian.pk, parent.pk, primary=True)
        link_guardian(student.pk, replacement.pk, successor.pk)
        wallet = Wallet.objects.create(student=student, paisa_per_token=100)
        FeatureFlag.objects.create(code="wallet", enabled=True)
    with tenant_scope(other.pk):
        FeatureFlag.objects.create(code="wallet", enabled=True)
        FeatureFlag.objects.create(code="school-wallet-credit-approval", enabled=True)

    staff = tenant_client(school)
    authenticate(staff, "credit-admin@example.test")
    guardian_client = tenant_client(school)
    authenticate(guardian_client, "credit-parent@example.test")
    replacement_client = tenant_client(school)
    authenticate(replacement_client, "credit-successor@example.test")
    outsider = tenant_client(other)
    authenticate(outsider, "credit-outsider@example.test")
    staff_path = f"/api/v1/school/students/{student.pk}/wallet/credit-limit/"
    family_path = f"/api/v1/school/portal/children/{student.pk}/wallet/credit-limit/"
    assert staff.get(staff_path).status_code == 404
    assert outsider.get(staff_path).status_code == 404
    with tenant_scope(school.pk):
        FeatureFlag.objects.create(code="school-wallet-credit-approval", enabled=True)

    assert guardian_client.post(staff_path, {"limit_tokens": 100}).status_code == 403
    assert replacement_client.get(family_path).status_code == 403
    assert staff.post(staff_path, {"limit_tokens": 100}).json()["effective_limit_tokens"] == "0"
    assert guardian_client.post(family_path, {"limit_tokens": 101}).status_code == 400
    assert (
        guardian_client.post(family_path, {"limit_tokens": 70}).json()["effective_limit_tokens"]
        == "70"
    )
    assert staff.post(staff_path, {"limit_tokens": 40}).json()["effective_limit_tokens"] == "40"
    assert staff.post(staff_path, {"limit_tokens": 120}).json()["effective_limit_tokens"] == "40"
    with tenant_scope(school.pk):
        wallet.refresh_from_db()
        assert wallet.credit_approval_guardian_id == link.pk
        assert approved_credit_limit(wallet) == 40
        assert AuditEvent.objects.filter(
            object_id=wallet.pk, action="update", created_by_id=parent.user_id
        ).exists()
        link.is_primary = False
        link.save()
        new_link = student.guardians.get(account=successor.user)
        new_link.is_primary = True
        new_link.save()
        assert approved_credit_limit(wallet) == 0
        assert not WalletTransaction.objects.exists()
        assert not JournalEntry.objects.exists()
    assert guardian_client.get(family_path).status_code == 403
    assert replacement_client.get(family_path).json()["limit_tokens"] == "0"
    assert (
        replacement_client.post(family_path, {"limit_tokens": 50}).json()["effective_limit_tokens"]
        == "50"
    )
    assert (
        replacement_client.post(family_path, {"limit_tokens": None}, format="json").json()[
            "effective_limit_tokens"
        ]
        == "0"
    )
