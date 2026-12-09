from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.test import override_settings
from django.utils import timezone
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.wallet.models import Wallet, WalletTransaction
from rest_framework.test import APIClient
from shared.finance.models import Account
from shared.finance.services import set_fiscal_year_lock
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_cash_topups_post_once_with_balanced_journal_and_family_scope() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="wallet-other-school", name="Other")
    external = "outside-accountant@example.test"
    add_member(other, external, role="accountant")

    def demo_client(role: str) -> APIClient:
        client = tenant_client(school)
        response = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return client

    base = "/api/v1/school/portal/children/"
    parent = demo_client("parent")
    student_id = parent.get(base).json()[0]["id"]
    read = f"{base}{student_id}/wallet/"
    topup = f"/api/v1/school/students/{student_id}/wallet/cash-topups/"
    payload = {"tokens": 20, "idempotency_key": str(uuid4())}
    accountant = demo_client("accountant")
    assert parent.get(read).json()["enabled"] is False
    assert parent.post(topup, payload, format="json").status_code == 403
    assert accountant.post(topup, payload, format="json").status_code == 400
    with tenant_scope(school.pk):
        cash = Account.objects.create(
            code="wallet-cash", name="Wallet Cash", kind=Account.Kind.ASSET
        )
        liability = Account.objects.create(
            code="wallet-credit", name="Wallet Credit", kind=Account.Kind.LIABILITY
        )
        TenantSetting.objects.create(
            key="school-wallet",
            value={
                "cash_account": cash.code,
                "liability_account": liability.code,
                "paisa_per_token": 125,
            },
        )
        FeatureFlag.objects.create(code="wallet", enabled=True)
        set_fiscal_year_lock(timezone.localdate())
    assert accountant.post(topup, payload, format="json").status_code == 400
    with tenant_scope(school.pk):
        assert not Wallet.objects.exists()
        set_fiscal_year_lock(timezone.localdate() - timedelta(days=1))

    result = accountant.post(topup, payload, format="json")
    assert result.status_code == 200, result.content
    assert result.json()["cash_paisa"] == "2500"
    assert accountant.post(topup, payload, format="json").json() == result.json()
    assert accountant.post(topup, {**payload, "tokens": 21}, format="json").status_code == 400
    assert parent.get(read).json()["balance_tokens"] == "20"

    outsider = tenant_client(other)
    authenticate(outsider, external)
    assert outsider.post(topup, payload, format="json").status_code == 404
    with tenant_scope(school.pk):
        row = WalletTransaction.objects.get()
        assert (
            row.wallet.balance_tokens
            == WalletTransaction.objects.aggregate(Sum("tokens"))["tokens__sum"]
        )
        assert set(row.journal.lines.values_list("account_id", "debit", "credit")) == {
            (cash.pk, 2500, 0),
            (liability.pk, 0, 2500),
        }
        with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "UPDATE school_wallet_wallettransaction SET tokens = 9 WHERE id = %s", [row.pk]
            )
