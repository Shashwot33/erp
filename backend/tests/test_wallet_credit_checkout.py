from datetime import date
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.fees.services import process_bs_monthly_billing, request_bs_monthly_billing
from packs.school.shop.models import Purchase
from packs.school.shop.services import CheckoutItem, add_product, checkout, open_shop
from packs.school.shop.statements import month_bounds
from packs.school.students.services import link_guardian, register_student
from packs.school.wallet.models import (
    WalletCreditBill,
    WalletCreditBillPurchase,
    WalletCreditCheckout,
)
from packs.school.wallet.services import cash_topup, issue_card, update_credit_limit
from packs.school.wallet.tasks import check_credit_payments
from shared.finance.credit_gateways import GatewayUnavailable, Handoff, Verification
from shared.finance.models import Account, Payment, PaymentMethod
from shared.finance.services import create_fiscal_year, void_invoice
from test_finance import setup_finance
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


class FakeHostedCredit:
    result = Verification("pending")

    def initiate(self, order: str, amount: int, return_url: str) -> Handoff:
        assert amount == 2000
        assert return_url.endswith(f"/wallet/payment/{order}")
        return Handoff("fake-provider-reference", "https://provider.example.test/pay")

    def verify(self, reference: str, amount: int) -> Verification:
        assert reference == "fake-provider-reference"
        assert amount == 2000
        return self.result


@pytest.mark.django_db
@pytest.mark.parametrize("provider", ["esewa", "khalti"])
def test_credit_checkout_posts_a_balanced_split_and_enforces_remaining_credit(
    provider: str,
) -> None:
    school = Tenant.objects.create(slug="credit-checkout", name="Credit checkout school")
    vendor = add_member(school, "credit-vendor@example.test", role="canteen_vendor")
    parent = add_member(school, "credit-buyer@example.test", role="parent")
    replacement = add_member(school, "credit-replacement@example.test", role="parent")
    add_member(school, "credit-cashier@example.test", role="accountant")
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
        assert debit.credit_payer_id == parent.user_id
        assert debit.credit_customer_id == person.pk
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
        guardian.account_id = replacement.user_id
        guardian.save()
        link_guardian(student.pk, person.pk, parent.pk)

    family = tenant_client(school)
    authenticate(family, "credit-buyer@example.test")
    replacement_client = tenant_client(school)
    authenticate(replacement_client, "credit-replacement@example.test")
    path = f"/api/v1/school/portal/children/{student.pk}/wallet/"
    wallet = family.get(path).json()
    assert wallet["outstanding_credit_tokens"] == "20"
    statement = family.get(f"{path}statement/").json()
    assert statement["credit_total_paisa"] == "2000"
    assert statement["total_paisa"] == "1000"
    assert {line["prepaid_paisa"] for line in statement["credit_lines"]} == {"0", "1000"}
    assert b"credit_paisa,prepaid_paisa" in family.get(f"{path}statement/export/").content

    purchase_day = timezone.localdate()
    _, _, cutoff = month_bounds(purchase_day)
    period = month_bounds(cutoff)[0]
    credit_invoices = f"{path}credit-invoices/"
    cashier = tenant_client(school)
    authenticate(cashier, "credit-cashier@example.test")
    with tenant_scope(school.pk):
        if cutoff.year != purchase_day.year:
            create_fiscal_year("next", date(cutoff.year, 1, 1), date(cutoff.year, 12, 31))

    with patch("django.utils.timezone.localdate", return_value=cutoff):
        with tenant_scope(school.pk):
            preview = request_bs_monthly_billing(
                period=period, due_days_after_issue=10, dry_run=True, key="credit-preview"
            )
            assert process_bs_monthly_billing(preview.pk).count == 1
            assert not WalletCreditBill.objects.exists()
            billing = request_bs_monthly_billing(
                period=period, due_days_after_issue=10, dry_run=False, key="credit-billing"
            )
            assert process_bs_monthly_billing(billing.pk).count == 1
            assert process_bs_monthly_billing(billing.pk).count == 1
            second_run = request_bs_monthly_billing(
                period=period, due_days_after_issue=10, dry_run=False, key="credit-billing-retry"
            )
            assert process_bs_monthly_billing(second_run.pk).count == 0
            bill = WalletCreditBill.objects.get()
            invoice = bill.invoice
            assert invoice.customer_id == person.pk
            assert invoice.total == 2000
            assert set(invoice.lines.values_list("service_day", "quantity", "unit_price")) == {
                (purchase_day, 1, 1500)
            }
            assert WalletCreditBillPurchase.objects.count() == 2
            assert invoice.issued_entry is not None
            assert (
                sum(
                    invoice.issued_entry.lines.filter(account=clearing).values_list(
                        "credit", flat=True
                    )
                )
                == 2000
            )
            assert not invoice.issued_entry.lines.filter(account=finance.income).exists()

        assert family.get(credit_invoices).json()[0]["due_paisa"] == "2000"
        assert replacement_client.get(credit_invoices).json() == []
        collection = "/api/v1/school/fees/credit-bills/"
        assert family.get(collection).status_code == 403
        assert cashier.get(collection).json()["results"][0]["due"] == "2000"
        payments = "/api/v1/finance/payments/"
        for key, amount, remaining, remaining_tokens in (
            ("credit-partial", 550, "1450", "15"),
            ("credit-final", 1450, "0", "0"),
        ):
            payload = {
                "customer_id": str(person.pk),
                "method_id": str(finance.method.pk),
                "amount": amount,
                "allocations": [{"invoice_id": str(invoice.pk), "amount": amount}],
            }
            payment = cashier.post(payments, payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
            assert payment.status_code == 201, payment.content
            replay = cashier.post(payments, payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
            assert replay.json()["id"] == payment.json()["id"]
            assert family.get(credit_invoices).json()[0]["due_paisa"] == remaining
            assert family.get(path).json()["outstanding_credit_tokens"] == remaining_tokens
            assert family.get(path).json()["outstanding_credit_paisa"] == remaining
        assert cashier.get(collection).json()["results"] == []

        with tenant_scope(school.pk):
            void_invoice(invoice.pk)
        assert family.get(path).json()["outstanding_credit_tokens"] == "20"
        assert family.get(credit_invoices).json() == []
        with tenant_scope(school.pk):
            reissued_run = request_bs_monthly_billing(
                period=period, due_days_after_issue=10, dry_run=False, key="credit-reissue"
            )
            assert process_bs_monthly_billing(reissued_run.pk).count == 1
            assert WalletCreditBill.objects.filter(invoice__is_void=False).count() == 1
            online_bill = WalletCreditBill.objects.get(invoice__is_void=False)
            method = PaymentMethod.objects.create(
                label=provider, kind=provider, asset_account=finance.cash
            )
            FeatureFlag.objects.create(code="school-wallet-credit-online", enabled=True)

        fake = FakeHostedCredit()

        def provider_config(name: str) -> tuple[FakeHostedCredit, str, UUID]:
            if name != provider:
                raise GatewayUnavailable
            return fake, "https://school.example.test", method.pk

        with patch("packs.school.wallet.credit_payments.provider_for", side_effect=provider_config):
            start = f"{credit_invoices}{online_bill.invoice_id}/checkout/"
            assert family.get(credit_invoices).json()[0]["payment_providers"] == [provider]
            assert replacement_client.post(start, {"provider": provider}).status_code == 404
            handoff = family.post(start, {"provider": provider})
            assert handoff.status_code == 201, handoff.content
            key = handoff.json()["id"]
            assert family.post(start, {"provider": provider}).json()["id"] == key
            verify = f"/api/v1/school/portal/wallet/credit-checkouts/{key}/confirm/"
            assert replacement_client.post(verify).status_code == 404
            assert (
                family.post(verify, {"status": "paid", "amount": 2000}).json()["status"]
                == "pending"
            )
            fake.result = Verification("paid", 1999, "provider-receipt")
            assert family.post(verify).status_code == 503
            assert family.get(path).json()["outstanding_credit_paisa"] == "2000"
            fake.result = Verification("paid", 2000, "provider-receipt")
            with tenant_scope(school.pk):
                attempt = WalletCreditCheckout.objects.get(pk=key)
                attempt.next_check = timezone.now()
                attempt.save()
            check_credit_payments(str(school.pk))
            assert family.post(verify).json()["status"] == "paid"
            assert family.post(verify).json()["status"] == "paid"
            assert family.get(path).json()["outstanding_credit_paisa"] == "0"
            with tenant_scope(school.pk):
                assert Payment.objects.filter(method=method).count() == 1
                assert WalletCreditCheckout.objects.get(pk=key).payment_id is not None
