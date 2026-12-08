from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.db import IntegrityError, connection, transaction
from django.test import override_settings
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.finance.models import Account
from shared.hr.bank import export_bank, set_bank_details
from shared.hr.calculation import rule_amount
from shared.hr.documents import render_payslip
from shared.hr.models import Contract, Employee, PayrollRule, Payslip, SalaryStructure
from shared.hr.services import approve_payslip, generate_payslip, lock_payslip
from test_kernel import add_member
from test_people import MEMORY_STORAGE


def test_progressive_slabs_and_explicit_ceiling() -> None:
    rule = PayrollRule(
        basis_points=0,
        base_ceiling=25000,
        slabs=[
            {"up_to": 10000, "basis_points": 0},
            {"up_to": 20000, "basis_points": 1000},
            {"up_to": None, "basis_points": 2000},
        ],
    )
    assert rule_amount(10000, rule) == 0
    assert rule_amount(10001, rule) == 0
    assert rule_amount(20000, rule) == 1000
    assert rule_amount(30000, rule) == 2000


@pytest.mark.django_db
@override_settings(STORAGES=MEMORY_STORAGE)
def test_mid_month_join_approval_and_database_lock() -> None:
    tenant = Tenant.objects.create(slug="mid-month", name="Payroll")
    owner = add_member(tenant, "mid-owner@example.test", role="owner")
    preparer = add_member(tenant, "mid-payroll@example.test", role="accountant")
    month = date(2026, 2, 1)
    with tenant_scope(tenant.pk) as active:
        active.actor_id = preparer.user_id
        person = create_person({"first_name": "Payroll", "last_name": "Sample"})
        employee = Employee.objects.create(person=person, code="sample-10")
        Contract.objects.create(employee=employee, starts_on=date(2026, 2, 15), title="Sample")
        expense = Account.objects.create(code="salary", name="Salary", kind=Account.Kind.EXPENSE)
        liability = Account.objects.create(
            code="payable", name="Payable", kind=Account.Kind.LIABILITY
        )
        SalaryStructure.objects.create(
            employee=employee,
            effective_from=month,
            earnings=[{"paisa": 28000}],
            expense_account=expense,
            payable_account=liability,
            attendance_policy={"workdays": list(range(7))},
        )
        draft = generate_payslip(employee.pk, month)
        assert draft.status == Payslip.Status.DRAFT and draft.net == 14000
        assert generate_payslip(employee.pk, month).pk == draft.pk
        with pytest.raises(ValidationError):
            lock_payslip(draft.pk)
        with pytest.raises(ValidationError):
            approve_payslip(draft.pk, preparer.user)
        active.actor_id = owner.user_id
        approve_payslip(draft.pk, owner.user)
        locked = lock_payslip(draft.pk)
        assert locked.status == Payslip.Status.LOCKED
        assert lock_payslip(draft.pk).journal_entry_id == locked.journal_entry_id
        set_bank_details(employee.pk, bank="Test Bank", account_number="TEST-0001")
        assert b"TEST-0001,14000" in export_bank(month).content
        employee.refresh_from_db()
        assert "TEST-0001" not in employee.bank_details
        for language in ("en", "ne"):
            asset = render_payslip(locked.pk, language, owner.user)
            with storages["default"].open(asset.key) as document:
                assert document.read(5) == b"%PDF-"
        with pytest.raises(IntegrityError, match="locked"), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("UPDATE hr_payslip SET net = 1 WHERE id = %s", [draft.pk])
