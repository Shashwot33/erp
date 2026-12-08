from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from typing import NamedTuple, TypedDict
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.db import IntegrityError, connection, connections, transaction
from django.test import override_settings
from django.utils import timezone
from hypothesis import given
from hypothesis import settings as property_settings
from hypothesis import strategies as st
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant, TenantSetting
from shared.finance.documents import render_document
from shared.finance.models import (
    Account,
    ChargeItem,
    EmiInstallment,
    EmiPlan,
    Invoice,
    JournalEntry,
    JournalLine,
    PaymentMethod,
)
from shared.finance.selectors import receivables_ageing, trial_balance
from shared.finance.services import (
    Allocation,
    LineInput,
    Posting,
    allocate_credit,
    create_emi_plan,
    create_fiscal_year,
    draft_invoice,
    issue_invoice,
    next_number,
    payment_credit,
    post_journal,
    record_payment,
    refresh_emi_plan_status,
    refund_credit,
    set_fiscal_year_lock,
    void_invoice,
)
from test_kernel import add_member, authenticate, tenant_client
from test_people import MEMORY_STORAGE


class Setup(NamedTuple):
    customer: UUID
    charge: ChargeItem
    method: PaymentMethod
    cash: Account
    income: Account


class PaymentRequest(TypedDict):
    customer_id: UUID
    method_id: UUID
    amount: int
    key: str
    allocations: list[Allocation]


def setup_finance() -> Setup:
    today = timezone.localdate()
    create_fiscal_year("local", date(today.year, 1, 1), date(today.year, 12, 31))
    customer = create_person({"first_name": "Maya", "last_name": "Shah"})
    cash = Account.objects.create(name="Cash", code="cash", kind=Account.Kind.ASSET)
    Account.objects.create(name="Receivable", code="ar", kind=Account.Kind.ASSET)
    Account.objects.create(name="Advance", code="advance", kind=Account.Kind.LIABILITY)
    income = Account.objects.create(name="Income", code="income", kind=Account.Kind.INCOME)
    TenantSetting.objects.create(key="finance-receivable", value="ar")
    TenantSetting.objects.create(key="finance-advances", value="advance")
    charge = ChargeItem.objects.create(name="Tuition", default_price=10000, income_account=income)
    method = PaymentMethod.objects.create(
        kind=PaymentMethod.Kind.CASH, label="Cash", asset_account=cash
    )
    return Setup(customer.pk, charge, method, cash, income)


@pytest.mark.django_db
@override_settings(STORAGES=MEMORY_STORAGE)
def test_issue_allocate_refund_void_and_render() -> None:
    school = Tenant.objects.create(name="Finance", slug="finance")
    member = add_member(school, "owner-finance@example.test", role="owner")
    with tenant_scope(school.pk):
        setup = setup_finance()
        today = timezone.localdate()
        invoice = draft_invoice(setup.customer, today, [LineInput(setup.charge.pk)])
        issue_invoice(invoice.pk)
        assert receivables_ageing(today)[0]["outstanding"] == 10000
        pdf = render_document("invoice", invoice.pk, "ne", member.user)
        with storages["default"].open(pdf.key) as document:
            assert document.read(5) == b"%PDF-"
        assert render_document("invoice", invoice.pk, "ne", member.user).pk == pdf.pk
        parameters: PaymentRequest = {
            "customer_id": setup.customer,
            "method_id": setup.method.pk,
            "amount": 12000,
            "key": "test-payment",
            "allocations": [Allocation(invoice.pk, 8000)],
        }
        payment = record_payment(**parameters)
        assert record_payment(**parameters).pk == payment.pk
        parameters["amount"] = 15000
        with pytest.raises(ValidationError):
            record_payment(**parameters)
        invoice.refresh_from_db()
        assert invoice.status == Invoice.Status.PARTIAL
        assert receivables_ageing(today)[0]["outstanding"] == 2000
        with pytest.raises(ValidationError):
            allocate_credit(payment.pk, invoice.pk, 3000)
        refund_credit(payment.pk, 1000, "Advance refund")
        void_invoice(invoice.pk)
        assert payment_credit(payment) == 11000
        assert receivables_ageing(today) == []
        reversal = JournalEntry.objects.get(source="invoice-void", reference=invoice.pk)
        assert reversal.reverses_id == invoice.issued_entry_id
        trial = trial_balance(today)
        assert sum(row["debit_total"] for row in trial) == sum(row["credit_total"] for row in trial)


@pytest.mark.django_db
def test_database_rejects_journal_entries_in_locked_period() -> None:
    tenant = Tenant.objects.create(name="Locked Finance", slug="locked-finance")
    with tenant_scope(tenant.pk):
        setup_finance()
        locked_until = timezone.localdate()
        set_fiscal_year_lock(locked_until)
        with pytest.raises(IntegrityError), transaction.atomic():
            JournalEntry.objects.create(
                date=locked_until,
                source="test",
                reference=uuid4(),
            )


@pytest.mark.django_db
def test_emi_plan_splits_balance_and_applies_configured_grace_period() -> None:
    tenant = Tenant.objects.create(name="EMI Finance", slug="emi-finance")
    with tenant_scope(tenant.pk):
        setup = setup_finance()
        today = timezone.localdate()
        invoice = draft_invoice(
            setup.customer,
            today - timedelta(days=1),
            [LineInput(setup.charge.pk)],
        )
        issue_invoice(invoice.pk, day=today - timedelta(days=1))
        due_dates = [today + timedelta(days=2 * index) for index in (1, 2, 3)]
        plan = create_emi_plan(
            invoice.pk,
            due_dates,
            grace_days=3,
            reminder_days_before=2,
        )
        installments = list(EmiInstallment.objects.filter(plan=plan).order_by("number"))
        assert [row.amount for row in installments] == [3334, 3333, 3333]
        assert [row.due_on for row in installments] == due_dates
        refresh_emi_plan_status(plan, as_of=due_dates[0] + timedelta(days=3))
        plan.refresh_from_db()
        assert plan.status == EmiPlan.Status.ACTIVE
        refresh_emi_plan_status(plan, as_of=due_dates[0] + timedelta(days=4))
        plan.refresh_from_db()
        assert plan.status == EmiPlan.Status.BROKEN


@pytest.mark.django_db
def test_unbalanced_insert_fails_database_check() -> None:
    school = Tenant.objects.create(name="Database", slug="db-balance")
    with tenant_scope(school.pk):
        setup = setup_finance()
        with pytest.raises(IntegrityError), transaction.atomic():
            entry = JournalEntry.objects.create(
                date=timezone.localdate(), source="direct", reference=uuid4()
            )
            JournalLine.objects.create(entry=entry, account=setup.cash, debit=100)
            with connection.cursor() as cursor:
                cursor.execute(
                    "SET CONSTRAINTS finance_entry_balance, finance_line_balance IMMEDIATE"
                )


@pytest.mark.django_db
@property_settings(max_examples=15, deadline=None)
@given(st.integers(min_value=1, max_value=10**12), st.integers(min_value=1, max_value=10**12))
def test_journal_property(left: int, right: int) -> None:
    school = Tenant.objects.create(name="Property", slug=f"ledger-{uuid4().hex[:8]}")
    with tenant_scope(school.pk):
        setup = setup_finance()
        entry = post_journal(
            [
                Posting(setup.cash.pk, debit=left + right),
                Posting(setup.income.pk, credit=left),
                Posting(setup.income.pk, credit=right),
            ],
            source="test",
            reference=uuid4(),
            day=timezone.localdate(),
        )
        assert sum(line.debit - line.credit for line in entry.lines.all()) == 0
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS finance_entry_balance, finance_line_balance IMMEDIATE")
            cursor.execute("SET CONSTRAINTS finance_entry_balance, finance_line_balance DEFERRED")


@pytest.mark.django_db
def test_invoice_api_is_tenant_scoped() -> None:
    school = Tenant.objects.create(name="Tenant A", slug="finance-a")
    other = Tenant.objects.create(name="Tenant B", slug="finance-b")
    add_member(school, "finance-a@example.test", role="owner")
    add_member(other, "finance-b@example.test", role="owner")
    with tenant_scope(school.pk):
        setup = setup_finance()
        invoice = draft_invoice(setup.customer, timezone.localdate(), [LineInput(setup.charge.pk)])
    client = tenant_client(other)
    authenticate(client, "finance-b@example.test")
    assert client.get(f"/api/v1/finance/invoices/{invoice.pk}/").status_code == 404
    assert client.get("/api/v1/finance/invoices/").json()["count"] == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_receipt_sequence_is_gap_free() -> None:
    school = Tenant.objects.create(name="Numbering", slug="receipt-numbers")
    with tenant_scope(school.pk):
        setup_finance()
    barrier = Barrier(4)

    def allocate(_index: int) -> str:
        try:
            barrier.wait(timeout=10)
            with tenant_scope(school.pk):
                return next_number("RCT", timezone.localdate())
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=4) as pool:
        numbers = sorted(pool.map(allocate, range(4)))
    assert numbers == [f"RCT-local-{index:06d}" for index in range(1, 5)]
