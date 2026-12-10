from uuid import uuid4

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.fees.models import FeeBill
from packs.school.pilot.demo import demo_user
from packs.school.shop.models import Purchase
from packs.school.shop.services import add_product, open_shop
from packs.school.wallet.models import Wallet, WalletTransaction
from rest_framework.test import APIClient
from shared.finance.models import Account, PaymentMethod
from shared.finance.services import Allocation, record_payment
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True, DEV_ROLE_HOSTS=["testserver"])
def test_checkout_replay_atomic_posting_stock_and_card_block() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="checkout-other", name="Other")
    email = "checkout-outsider@example.test"
    add_member(other, email, role="admin")
    with tenant_scope(other.pk):
        FeatureFlag.objects.create(code="wallet", enabled=True)
        FeatureFlag.objects.create(code="school-pos", enabled=True)
        FeatureFlag.objects.create(code="school-wallet-spending-limits", enabled=True)

    def client_for(role: str) -> APIClient:
        client = tenant_client(school)
        token = client.post("/api/v1/dev/role-login/", {"role": role}, format="json")
        assert token.status_code == 200, token.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.json()['access']}")
        return client

    with tenant_scope(school.pk):
        vendor = Membership.objects.get(user=demo_user("canteen_vendor"))
        shop = open_shop("lunch", "Lunch", vendor.pk)
        item = add_product(
            shop.pk, name="Notebook", barcode="001", category="", price_paisa=2500, stock=3
        )
        for code, kind in (
            ("pos-cash", Account.Kind.ASSET),
            ("pos-wallet", Account.Kind.LIABILITY),
            ("pos-income", Account.Kind.INCOME),
        ):
            Account.objects.create(code=code, name=code, kind=kind)
        TenantSetting.objects.create(
            key="school-wallet",
            value={
                "cash_account": "pos-cash",
                "liability_account": "pos-wallet",
                "shop_income_accounts": {"lunch": "pos-income"},
            },
        )
        FeatureFlag.objects.create(code="wallet", enabled=True)
        FeatureFlag.objects.create(code="school-pos", enabled=True)
        FeatureFlag.objects.create(code="school-wallet-spending-limits", enabled=True)

    parent = client_for("parent")
    student_id = parent.get("/api/v1/school/portal/children/").json()[0]["id"]
    base = f"/api/v1/school/students/{student_id}/wallet/"
    topup = client_for("accountant").post(
        f"{base}cash-topups/", {"tokens": 50, "idempotency_key": str(uuid4())}, format="json"
    )
    assert topup.status_code == 200, topup.content
    admin = client_for("admin")
    assert parent.post(f"{base}cards/").status_code == 403
    card = admin.post(f"{base}cards/")
    assert card.status_code == 200, card.content
    card_id = card.json()["id"]
    assert admin.post(f"{base}cards/").json()["id"] == card_id

    checkout = f"/api/v1/school/pos/shops/{shop.pk}/checkout/"
    operator = client_for("canteen_vendor")
    payload = {
        "card_id": card_id,
        "idempotency_key": str(uuid4()),
        "items": [{"product_id": str(item.pk), "quantity": 2}],
    }
    assert parent.post(checkout, payload, format="json").status_code == 403
    outsider = tenant_client(other)
    authenticate(outsider, email)
    assert outsider.post(checkout, payload, format="json").status_code == 404
    family_limit = f"/api/v1/school/portal/children/{student_id}/wallet/daily-limit/"
    staff_limit = f"{base}daily-limit/"
    assert parent.post(staff_limit, {"limit_tokens": 80}, format="json").status_code == 403
    assert (
        client_for("student").post(family_limit, {"limit_tokens": 80}, format="json").status_code
        == 403
    )
    assert outsider.get(staff_limit).status_code == 404
    assert (
        admin.post(staff_limit, {"limit_tokens": 50}, format="json").json()[
            "effective_limit_tokens"
        ]
        == "50"
    )
    assert (
        parent.post(family_limit, {"limit_tokens": "49"}, format="json").json()[
            "effective_limit_tokens"
        ]
        == "49"
    )
    denied = operator.post(checkout, payload, format="json")
    assert denied.status_code == 400
    assert "daily wallet spending limit" in str(denied.data)
    with tenant_scope(school.pk):
        assert not Purchase.objects.exists()
        assert Wallet.objects.get(student_id=student_id).balance_tokens == 50
        item.refresh_from_db()
        assert item.stock == 3
    assert (
        parent.post(family_limit, {"limit_tokens": 70}, format="json").json()[
            "effective_limit_tokens"
        ]
        == "50"
    )
    response = operator.post(checkout, payload, format="json")
    assert response.status_code == 200, response.content
    assert response.json()["balance_tokens"] == "0"
    additional_topup = client_for("accountant").post(
        f"{base}cash-topups/", {"tokens": 25, "idempotency_key": str(uuid4())}, format="json"
    )
    assert additional_topup.status_code == 200
    cumulative_checkout = {
        **payload,
        "idempotency_key": str(uuid4()),
        "items": [{"product_id": str(item.pk), "quantity": 1}],
    }
    cumulative_denied = operator.post(checkout, cumulative_checkout, format="json")
    assert cumulative_denied.status_code == 400
    assert "daily wallet spending limit" in str(cumulative_denied.data)
    assert (
        parent.post(family_limit, {"limit_tokens": 0}, format="json").json()[
            "effective_limit_tokens"
        ]
        == "0"
    )
    assert operator.post(checkout, payload, format="json").json() == response.json()
    assert (
        operator.post(
            checkout,
            {**payload, "items": [{"product_id": str(item.pk), "quantity": 1}]},
            format="json",
        ).status_code
        == 400
    )
    second = {
        **payload,
        "idempotency_key": str(uuid4()),
        "items": [{"product_id": str(item.pk), "quantity": 1}],
    }
    assert operator.post(checkout, second, format="json").status_code == 400
    assert admin.post(f"{base}cards/{card_id}/block/").status_code == 204
    assert operator.post(checkout, second, format="json").status_code == 404
    assert operator.post(checkout, payload, format="json").json() == response.json()

    with tenant_scope(school.pk):
        invoice = FeeBill.objects.get(assignment__student_id=student_id).invoice
        method = PaymentMethod.objects.create(
            label="Statement cash",
            kind=PaymentMethod.Kind.CASH,
            asset_account=Account.objects.get(code="pos-cash"),
        )
        record_payment(
            customer_id=invoice.customer_id,
            method_id=method.pk,
            amount=3000,
            key="statement-partial",
            allocations=[Allocation(invoice.pk, 3000)],
        )
    statement_url = f"/api/v1/school/portal/children/{student_id}/wallet/statement/"
    statement = parent.get(statement_url)
    assert statement.status_code == 200, statement.content
    data = statement.json()
    assert data["total_paisa"] == "5000"
    assert len(data["invoices"]) == 1
    invoice_summary = data["invoices"][0]
    assert invoice_summary["total_paisa"] == "100000"
    assert invoice_summary["paid_paisa"] == "3000"
    assert invoice_summary["due_paisa"] == "97000"
    assert invoice_summary["lines"][0]["item"] == "EXAMPLE tuition"
    assert data["lines"] == [
        {
            "date": timezone.localdate().isoformat(),
            "shop": "Lunch",
            "item": "Notebook",
            "quantity": 2,
            "unit_price_paisa": "2500",
            "total_paisa": "5000",
        }
    ]
    assert parent.get(statement_url, {"date": data["ends_before"]}).json()["lines"] == []
    assert parent.get(statement_url, {"date": data["ends_before"]}).json()["invoices"] == []
    assert b"Lunch,Notebook,2,2500,5000" in parent.get(f"{statement_url}export/").content
    assert operator.get(statement_url).status_code == 403
    with tenant_scope(school.pk):
        item.refresh_from_db()
        assert item.stock == 1
        assert Wallet.objects.get(student_id=student_id).balance_tokens == 25
        assert WalletTransaction.objects.count() == 3
        receipt = Purchase.objects.get()
        assert receipt.total_paisa == 5000
        assert receipt.items.get().quantity == 2
        assert set(
            receipt.wallet_transaction.journal.lines.values_list("account__code", "debit", "credit")
        ) == {("pos-wallet", 5000, 0), ("pos-income", 0, 5000)}
