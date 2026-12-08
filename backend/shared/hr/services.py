from calendar import monthrange
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import User

from shared.finance.models import Account
from shared.finance.services import Posting, basis_amount, checked_paisa, post_journal
from shared.hr.models import (
    Employee,
    LeaveRequest,
    LeaveType,
    PayrollRule,
    Payslip,
    SalaryStructure,
)
from shared.workflow.services import start_workflow


@transaction.atomic
def request_leave(
    employee_id: UUID,
    type_id: UUID,
    starts_on: date,
    ends_on: date,
    reason: str,
    requested_by: User,
) -> LeaveRequest:
    if starts_on > ends_on:
        raise ValidationError(_("The leave dates are out of order."))
    employee = Employee.objects.select_for_update().get(pk=employee_id, is_void=False)
    leave_type = LeaveType.objects.get(pk=type_id, is_void=False)
    if (
        LeaveRequest.objects.filter(
            employee=employee, is_void=False, starts_on__lte=ends_on, ends_on__gte=starts_on
        )
        .exclude(workflow__status="rejected")
        .exists()
    ):
        raise ValidationError(_("An active leave request already covers these dates."))
    request = LeaveRequest.objects.create(
        employee=employee,
        leave_type=leave_type,
        starts_on=starts_on,
        ends_on=ends_on,
        reason=reason,
    )
    request.workflow = start_workflow(leave_type.workflow_code, request, requested_by)
    request.save()
    return request


def earnings_total(components: Any) -> int:
    if not isinstance(components, list):
        raise ValidationError(_("Configure salary earnings as a list of amounts."))
    return sum(checked_paisa(row["paisa"]) for row in components)


def calculate_deductions(
    components: Any,
    gross: int,
    day: date,
) -> list[tuple[Account, int, str]]:
    result = []
    if not isinstance(components, list):
        raise ValidationError(_("Configure salary deductions as a list."))
    for row in components:
        if code := row.get("rule"):
            rule = (
                PayrollRule.objects.filter(code=code, effective_from__lte=day, is_void=False)
                .select_related("account")
                .order_by("-effective_from")
                .first()
            )
            if rule is None:
                raise ValidationError(_("The configured payroll rule is unavailable."))
            account = rule.account
            amount = basis_amount(gross, rule.basis_points)
        else:
            account = Account.objects.get(code=row["account"], is_void=False)
            amount = checked_paisa(row["paisa"])
        if account.kind != Account.Kind.LIABILITY:
            raise ValidationError(_("Payroll deductions require liability accounts."))
        result.append((account, amount, row.get("label", account.name)))
    return result


@transaction.atomic
def generate_payslip(employee_id: UUID, month: date) -> Payslip:
    month = month.replace(day=1)
    employee = Employee.objects.select_for_update().get(pk=employee_id, is_void=False)
    existing = Payslip.objects.filter(employee=employee, month=month).first()
    if existing:
        return existing
    day = month.replace(day=monthrange(month.year, month.month)[1])
    structure = (
        SalaryStructure.objects.filter(employee=employee, effective_from__lte=day, is_void=False)
        .select_related("payable_account", "expense_account")
        .order_by("-effective_from")
        .first()
    )
    if structure is None:
        raise ValidationError(_("Configure an active salary structure for the employee."))
    if (
        structure.expense_account.kind != Account.Kind.EXPENSE
        or structure.payable_account.kind != Account.Kind.LIABILITY
    ):
        raise ValidationError(_("Configure payroll expense and liability accounts."))
    gross = checked_paisa(earnings_total(structure.earnings), positive=True)
    deductions = calculate_deductions(structure.deductions, gross, day)
    deducted = sum(amount for _, amount, _ in deductions)
    net = checked_paisa(gross - deducted)
    postings = [Posting(structure.expense_account_id, debit=gross)]
    postings.extend(
        Posting(account.pk, credit=amount) for account, amount, _ in deductions if amount
    )
    if net:
        postings.append(Posting(structure.payable_account_id, credit=net))
    ref = uuid4()
    journal = post_journal(postings, source="payroll", reference=ref, day=day)
    return Payslip.objects.create(
        id=ref,
        employee=employee,
        month=month,
        gross=gross,
        deductions=deducted,
        net=net,
        components={
            "earnings": structure.earnings,
            "deductions": [{"paisa": amount, "label": label} for _, amount, label in deductions],
        },
        journal_entry=journal,
    )
