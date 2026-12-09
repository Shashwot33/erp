from calendar import monthrange
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import Tenant

from shared.finance.models import Account
from shared.finance.services import Posting, checked_paisa, post_journal
from shared.hr.calculation import adjusted_gross, rule_amount
from shared.hr.models import (
    Employee,
    LeaveRequest,
    LeaveType,
    PayrollRule,
    Payslip,
    SalaryStructure,
    StaffQualification,
)
from shared.workflow.services import start_workflow


@transaction.atomic
def set_staff_membership(person_id: UUID, identifier: str) -> None:
    employee = Employee.objects.select_for_update().get(
        person_id=person_id, person__is_void=False, is_void=False
    )
    member = None
    if identifier:
        members = Membership.objects.select_for_update(of=("self",)).filter(
            is_void=False, user__is_active=True
        )
        member = members.filter(
            Q(user__email=identifier.lower()) | Q(user__phone=identifier)
        ).first()
        if member is None:
            raise ValidationError(_("Enter an active account from this school."))
        if Employee.objects.filter(membership=member).exclude(pk=employee.pk).exists():
            raise ValidationError(_("This account is already linked to a staff record."))
    if employee.membership != member:
        employee.membership = member
        employee.save()


@transaction.atomic
def configure_rule(values: dict[str, Any]) -> PayrollRule:
    current = tenant_id()
    if current is None:
        raise ValidationError(_("An active tenant is required."))
    Tenant.objects.select_for_update().get(pk=current)
    account = Account.objects.get(
        pk=values["account_id"], kind=Account.Kind.LIABILITY, is_void=False
    )
    starts = values["effective_from"]
    ends = values.get("effective_until")
    if ends is not None and ends < starts:
        raise ValidationError(_("Payroll rule dates are out of order."))
    if PayrollRule.objects.filter(code=values["code"], effective_from=starts).exists():
        raise ValidationError(_("That payroll rule revision already exists."))
    rule = PayrollRule(**values)
    rule.account = account
    slabs = rule.slabs
    if slabs and slabs[-1]["up_to"] is not None and rule.base_ceiling is None:
        raise ValidationError(_("Set a wage ceiling or add an open-ended payroll slab."))
    rule_amount(rule.base_ceiling or 0, rule)
    rule.save()
    return rule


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
                .filter(Q(effective_until__isnull=True) | Q(effective_until__gte=day))
                .select_related("account")
                .order_by("-effective_from")
                .first()
            )
            if rule is None:
                raise ValidationError(_("The configured payroll rule is unavailable."))
            account = rule.account
            amount = rule_amount(gross, rule)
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
    full = checked_paisa(earnings_total(structure.earnings), positive=True)
    gross, attendance = adjusted_gross(structure, month, full)
    deductions = calculate_deductions(structure.deductions, gross, day)
    deducted = sum(amount for _, amount, _ in deductions)
    net = checked_paisa(gross - deducted)
    ref = uuid4()
    return Payslip.objects.create(
        id=ref,
        employee=employee,
        month=month,
        gross=gross,
        deductions=deducted,
        net=net,
        components={
            "earnings": structure.earnings,
            "deductions": [
                {"paisa": amount, "label": label, "account_id": str(account.pk)}
                for account, amount, label in deductions
            ],
            "attendance": attendance,
            "expense_account_id": str(structure.expense_account_id),
            "payable_account_id": str(structure.payable_account_id),
        },
    )


@transaction.atomic
def approve_payslip(payslip_id: UUID, approver: User) -> Payslip:
    slip = Payslip.objects.select_for_update().get(pk=payslip_id, is_void=False)
    if slip.status != Payslip.Status.DRAFT:
        return slip
    if slip.created_by_id == approver.pk:
        raise ValidationError(_("Another authorized user must approve this payslip."))
    slip.status = Payslip.Status.APPROVED
    slip.approved_by = approver
    slip.save()
    return slip


@transaction.atomic
def lock_payslip(payslip_id: UUID) -> Payslip:
    slip = Payslip.objects.select_for_update().get(pk=payslip_id, is_void=False)
    if slip.status == Payslip.Status.LOCKED:
        return slip
    if slip.status != Payslip.Status.APPROVED:
        raise ValidationError(_("Approve this payslip before locking it."))
    if slip.gross:
        postings = [Posting(UUID(slip.components["expense_account_id"]), debit=slip.gross)]
        postings.extend(
            Posting(UUID(row["account_id"]), credit=row["paisa"])
            for row in slip.components["deductions"]
            if row["paisa"]
        )
        if slip.net:
            postings.append(Posting(UUID(slip.components["payable_account_id"]), credit=slip.net))
        day = slip.month.replace(day=monthrange(slip.month.year, slip.month.month)[1])
        slip.journal_entry = post_journal(postings, source="payroll", reference=slip.pk, day=day)
    slip.status = Payslip.Status.LOCKED
    slip.locked_at = timezone.now()
    slip.save()
    return slip


@transaction.atomic
def add_qualification(
    person_id: UUID, *, title: str, institution: str, awarded_on: date | None
) -> StaffQualification:
    person = Employee.objects.select_for_update().get(
        person_id=person_id, person__is_void=False, is_void=False
    )
    if awarded_on and awarded_on > timezone.localdate():
        raise ValidationError(_("The qualification date cannot be in the future."))
    qualification, _created = StaffQualification.objects.get_or_create(
        employee=person, title=title, institution=institution, awarded_on=awarded_on, is_void=False
    )
    return qualification


@transaction.atomic
def void_qualification(person_id: UUID, qualification_id: UUID) -> None:
    qualification = StaffQualification.objects.select_for_update().get(
        pk=qualification_id,
        employee__person_id=person_id,
        employee__is_void=False,
        employee__person__is_void=False,
    )
    if not qualification.is_void:
        qualification.is_void = True
        qualification.save()
