from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.shop.models import Purchase
from packs.school.shop.services import CheckoutItem, add_product, checkout, open_shop
from packs.school.students.services import link_guardian, register_student
from packs.school.wallet.services import cash_topup, issue_card, update_credit_limit
from shared.finance.models import Account
from test_finance import setup_finance
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_credit_checkout_posts_a_balanced_split_and_enforces_remaining_credit() -> None:
    school = Tenant.objects.create(slug="credit-checkout", name="Credit checkout school")
    vendor = add_member(school, "credit-vendor@example.test", role="canteen_vendor")
    parent = add_member(school, "credit-buyer@example.test", role="parent")
    with tenant_scope(school.pk):
        finance = setup_finance()
        year, _, section, _ = setup_school()
        student = register_student(
            {"first_name": "Maya", "last_name": "Shah"}, year_id=year.pk, section_id=section.pk
        )
        person = create_person({"first_name": "Guardian", "last_name": "Shah"})
        guardian = link_guardian(student.pk, person.pk, parent.pk, primary=True)
        liability = Account.objects.create(
            code="wallet-liability", name="Wallet", kind=Account.Kind.LIABILITY
        )
        clearing = Account.objects.create(
            code="wallet-credit", name="Wallet credit", kind=Account.Kind.ASSET
        )
        TenantSetting.objects.create(
            key="school-wallet",
            value={
                "cash_account": finance.cash.code,
                "liability_account": liability.code,
                "credit_receivable_account": clearing.code,
                "shop_income_accounts": {"store": finance.income.code},
            },
        )
        for code in ("wallet", "school-pos", "school-wallet-credit-approval"):
            FeatureFlag.objects.create(code=code, enabled=True)
        shop = open_shop("store", "School Store", vendor.pk)
        product = add_product(
            shop.pk, name="Notebook", barcode="001", category="", price_paisa=1500, stock=5
        )
        topup = cash_topup(student.pk, 10, uuid4())
        card = issue_card(student.pk)
        update_credit_limit(topup.wallet_id, 20)
        update_credit_limit(topup.wallet_id, 20, guardian_id=guardian.pk)
        line: list[CheckoutItem] = [{"product_id": product.pk, "quantity": 1}]
        request_id = uuid4()
        with pytest.raises(ValidationError, match="insufficient tokens"):
            checkout(vendor.user, shop.pk, card.pk, request_id, line)
        FeatureFlag.objects.create(code="school-wallet-credit-checkout", enabled=True)

        receipt = checkout(vendor.user, shop.pk, card.pk, request_id, line)
        debit = receipt.wallet_transaction
        assert debit.credit_guardian_id == guardian.pk
        assert (debit.credit_tokens, debit.credit_paisa, debit.balance_after_tokens) == (5, 500, 0)
        assert receipt.items.get().credit_paisa == 500
        assert set(debit.journal.lines.values_list("account__code", "debit", "credit")) == {
            (finance.income.code, 0, 1500),
            (liability.code, 1000, 0),
            (clearing.code, 500, 0),
        }
        second = checkout(vendor.user, shop.pk, card.pk, uuid4(), line)
        assert second.wallet_transaction.credit_tokens == 15
        with pytest.raises(ValidationError, match="approved wallet credit limit"):
            checkout(vendor.user, shop.pk, card.pk, uuid4(), line)
        update_credit_limit(topup.wallet_id, 0)
        assert checkout(vendor.user, shop.pk, card.pk, request_id, line).pk == receipt.pk
        assert Purchase.objects.count() == 2
        product.refresh_from_db()
        assert product.stock == 3

    family = tenant_client(school)
    authenticate(family, "credit-buyer@example.test")
    path = f"/api/v1/school/portal/children/{student.pk}/wallet/"
    wallet = family.get(path).json()
    assert wallet["outstanding_credit_tokens"] == "20"
    statement = family.get(f"{path}statement/").json()
    assert statement["credit_total_paisa"] == "2000"
    assert statement["total_paisa"] == "1000"
    assert {line["prepaid_paisa"] for line in statement["credit_lines"]} == {"0", "1000"}
    assert b"credit_paisa,prepaid_paisa" in family.get(f"{path}statement/export/").content
