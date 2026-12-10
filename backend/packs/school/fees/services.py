from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.i18n.calendars import convert_date
from kernel.tenancy.models import TenantSetting
from shared.finance.gateways import FakeGateway
from shared.finance.idempotency import idempotent
from shared.finance.models import ChargeItem, DiscountRule, Invoice, PaymentMethod
from shared.finance.services import (
    LineInput,
    checked_paisa,
    draft_invoice,
    invoice_paid,
    issue_invoice,
)
from shared.notify.models import Channel, Template
from shared.notify.services import enqueue
from shared.workflow.services import WorkflowApproval

from packs.school.academics.models import AcademicYear, Class
from packs.school.attendance.services import due_schedule, guardian_phone
from packs.school.fees.credit_billing import bill_closed_wallet_credit
from packs.school.fees.models import (
    FeeAssignment,
    FeeBill,
    FeeLine,
    FeeRun,
    FeeStructure,
    MonthlyBillingRun,
    OnlineCheckout,
)
from packs.school.shop.statements import month_bounds
from packs.school.students.models import Enrollment, GuardianLink, StudentProfile
from packs.school.students.selectors import visible_students

fake_gateway = FakeGateway()


@dataclass(frozen=True)
class FeePrice:
    charge_id: UUID
    amount: int
    discount_id: UUID | None = None
    frequency: str = FeeLine.Frequency.MONTHLY


@transaction.atomic
def configure_structure(
    *,
    year_id: UUID,
    classroom_id: UUID,
    name: str,
    lines: list[FeePrice],
) -> FeeStructure:
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    classroom = Class.objects.select_for_update().get(pk=classroom_id, is_void=False)
    if FeeStructure.objects.filter(year=year, classroom=classroom, is_void=False).exists():
        raise ValidationError(_("This class already has an active fee structure for the year."))
    if not lines or len({line.charge_id for line in lines}) != len(lines):
        raise ValidationError(_("Provide one price per distinct charge item."))
    if any(line.frequency not in FeeLine.Frequency.values for line in lines):
        raise ValidationError(_("Choose a supported fee frequency."))
    structure = FeeStructure.objects.create(year=year, classroom=classroom, name=name)
    for price in lines:
        charge = ChargeItem.objects.get(pk=price.charge_id, is_void=False)
        rule = (
            DiscountRule.objects.get(pk=price.discount_id, is_void=False)
            if price.discount_id
            else None
        )
        FeeLine.objects.create(
            structure=structure,
            charge=charge,
            amount=checked_paisa(price.amount),
            discount=rule,
            frequency=price.frequency,
        )
    return structure


@transaction.atomic
def assign_admission_structure(student_id: UUID, year_id: UUID, classroom_id: UUID) -> None:
    structure = (
        FeeStructure.objects.select_for_update()
        .filter(year_id=year_id, classroom_id=classroom_id, is_void=False)
        .first()
    )
    if (
        structure is not None
        and not FeeAssignment.objects.filter(
            structure=structure, student_id=student_id, is_void=False
        ).exists()
    ):
        assign_structure(
            structure_id=structure.pk, student_id=student_id, overrides={}, scholarship=False
        )


@transaction.atomic
def assign_structure(
    *,
    structure_id: UUID,
    student_id: UUID,
    overrides: dict[str, int],
    scholarship: bool,
) -> FeeAssignment:
    structure = FeeStructure.objects.select_for_update().get(pk=structure_id, is_void=False)
    student = StudentProfile.objects.get(pk=student_id, is_void=False)
    if not Enrollment.objects.filter(
        academic_year_id=structure.year_id,
        student=student,
        section__classroom_id=structure.classroom_id,
        is_void=False,
    ).exists():
        raise ValidationError(_("Choose a student enrolled in this fee structure's class."))
    charges = {
        str(value)
        for value in structure.lines.filter(is_void=False).values_list("charge_id", flat=True)
    }
    if overrides.keys() - charges:
        raise ValidationError(_("One or more override charge items are unavailable."))
    for value in overrides.values():
        checked_paisa(value)
    assignment, created = FeeAssignment.objects.get_or_create(
        structure=structure,
        student=student,
        is_void=False,
        defaults={"overrides": overrides, "scholarship": scholarship},
    )
    if not created:
        assignment.overrides = overrides
        assignment.scholarship = scholarship
        assignment.save()
    return assignment


def has_sibling(student: StudentProfile) -> bool:
    guardian_ids = GuardianLink.objects.filter(student=student, is_void=False).values(
        "relation__person_id"
    )
    return (
        GuardianLink.objects.filter(
            relation__person_id__in=guardian_ids,
            is_void=False,
            student__status=StudentProfile.Status.ACTIVE,
            student__is_void=False,
        )
        .exclude(student=student)
        .exists()
    )


def charges_for(assignment: FeeAssignment, *, monthly_only: bool = False) -> list[LineInput]:
    rows = []
    lines = assignment.structure.lines.filter(is_void=False).select_related("discount")
    if monthly_only:
        lines = lines.filter(frequency=FeeLine.Frequency.MONTHLY)
    for line in lines:
        rule = line.discount
        eligible = bool(
            rule
            and (
                rule.kind == DiscountRule.Kind.SIBLING
                and has_sibling(assignment.student)
                or rule.kind == DiscountRule.Kind.SCHOLARSHIP
                and assignment.scholarship
            )
        )
        approval_id = None
        if rule and rule.requires_approval:
            from shared.workflow.models import WorkflowInstance

            approval_id = (
                WorkflowInstance.objects.filter(
                    object_type=rule._meta.label_lower,
                    object_id=rule.pk,
                    status="approved",
                    is_void=False,
                )
                .values_list("id", flat=True)
                .first()
            )
        rows.append(
            LineInput(
                charge_id=line.charge_id,
                unit_price=assignment.overrides.get(str(line.charge_id), line.amount),
                discount_rule_id=line.discount_id,
                eligible=eligible,
                approval_id=approval_id,
            )
        )
    return rows


@transaction.atomic
def prepare_run(
    structure_id: UUID,
    period: str,
    due_on: date,
    *,
    cycle: str = FeeRun.Cycle.MANUAL,
) -> FeeRun:
    structure = FeeStructure.objects.get(pk=structure_id, is_void=False)
    run, _created = FeeRun.objects.get_or_create(
        structure=structure,
        period=period,
        defaults={"due_on": due_on, "cycle": cycle},
    )
    if run.due_on != due_on or run.cycle != cycle:
        raise ValidationError(_("This billing period already has a different due date."))
    return run


def monthly_billing_due_days() -> int:
    setting = TenantSetting.objects.filter(
        key="finance-monthly-billing-due-days", is_void=False
    ).first()
    value = setting.value if setting is not None else None
    if type(value) is not int or not 0 <= value <= 90:
        raise ValidationError(_("Configure monthly billing due days as an integer from 0 to 90."))
    return value


@transaction.atomic
def set_monthly_billing_due_days(days: int) -> TenantSetting:
    if type(days) is not int or not 0 <= days <= 90:
        raise ValidationError(_("Monthly billing due days must be from 0 to 90."))
    setting = (
        TenantSetting.objects.select_for_update()
        .filter(key="finance-monthly-billing-due-days", is_void=False)
        .first()
    )
    if setting is None:
        return TenantSetting.objects.create(key="finance-monthly-billing-due-days", value=days)
    setting.value = days
    setting.save()
    return setting


@transaction.atomic
@idempotent("school.bs-monthly-billing")
def request_bs_monthly_billing(
    *,
    period: str,
    due_days_after_issue: int,
    dry_run: bool,
    key: str,
) -> MonthlyBillingRun:
    if len(period) != 7 or period[4] != "-" or not period[:4].isdigit() or not period[5:].isdigit():
        raise ValidationError(_("Enter a Bikram Sambat month in YYYY-MM format."))
    issued_on = convert_date(f"{period}-01", "BS").ad
    if type(due_days_after_issue) is not int or not 0 <= due_days_after_issue <= 90:
        raise ValidationError(_("Monthly billing due days must be from 0 to 90."))
    due_on = issued_on + timedelta(days=due_days_after_issue)
    return MonthlyBillingRun.objects.create(
        period=period,
        due_on=due_on,
        dry_run=dry_run,
        status="pending",
        idempotency_key=key,
    )


@transaction.atomic
def process_bs_monthly_billing(run_id: UUID) -> MonthlyBillingRun:
    billing_run = MonthlyBillingRun.objects.select_for_update().get(pk=run_id, is_void=False)
    if billing_run.status != "pending":
        return billing_run
    report: list[dict[str, int | str]] = []
    count = 0
    structures = (
        FeeStructure.objects.filter(
            year__active=True,
            year__is_void=False,
            is_void=False,
        )
        .select_related("year", "classroom")
        .order_by("id")
    )
    for structure in structures:
        assignments = FeeAssignment.objects.filter(
            structure=structure,
            is_void=False,
            student__is_void=False,
            student__status=StudentProfile.Status.ACTIVE,
            structure__lines__frequency=FeeLine.Frequency.MONTHLY,
        ).distinct()
        assignment_count = assignments.count()
        line_count = structure.lines.filter(
            is_void=False, frequency=FeeLine.Frequency.MONTHLY
        ).count()
        if not assignment_count or not line_count:
            continue
        if billing_run.dry_run:
            created_count = assignment_count
        else:
            run = prepare_run(
                structure.pk,
                f"BS-{billing_run.period}",
                billing_run.due_on,
                cycle=FeeRun.Cycle.BS_MONTHLY,
            )
            generate_fees(run.pk)
            created_count = FeeBill.objects.filter(run=run, is_void=False).count()
        count += created_count
        report.append(
            {
                "structure_id": str(structure.pk),
                "students": assignment_count,
                "monthly_charge_lines": line_count,
                "bills": created_count,
            }
        )
    cutoff = min(
        convert_date(f"{billing_run.period}-01", "BS").ad, month_bounds(timezone.localdate())[1]
    )
    credit_count = bill_closed_wallet_credit(
        billing_run.period, cutoff, billing_run.due_on, dry_run=billing_run.dry_run
    )
    if credit_count:
        report.append({"kind": "wallet_credit", "bills": credit_count})
    count += credit_count
    billing_run.status = "preview" if billing_run.dry_run else "done"
    billing_run.count = count
    billing_run.report = report
    billing_run.save()
    return billing_run


@transaction.atomic
@idempotent(
    "school.fee-run",
    key_from=lambda arguments: f"fee-run:{arguments.arguments['run_id']}",
)
def generate_fees(run_id: UUID) -> FeeRun:
    run = FeeRun.objects.select_for_update().get(pk=run_id, is_void=False)
    if run.status == "done":
        return run
    assignments = (
        FeeAssignment.objects.filter(
            structure_id=run.structure_id,
            is_void=False,
            student__is_void=False,
            student__status=StudentProfile.Status.ACTIVE,
            **(
                {"structure__lines__frequency": FeeLine.Frequency.MONTHLY}
                if run.cycle == FeeRun.Cycle.BS_MONTHLY
                else {}
            ),
        )
        .select_related("student")
        .distinct()
    )
    count = 0
    for assignment in assignments.order_by("id"):
        if not FeeBill.objects.filter(run=run, assignment=assignment).exists():
            lines = charges_for(
                assignment,
                monthly_only=run.cycle == FeeRun.Cycle.BS_MONTHLY,
            )
            if not lines:
                continue
            invoice = draft_invoice(
                assignment.student.person_id, run.due_on, lines, approval_hook=WorkflowApproval()
            )
            issue_invoice(invoice.pk)
            FeeBill.objects.create(run=run, assignment=assignment, invoice=invoice)
        count += 1
    run.status = "done"
    run.count = count
    run.save()
    return run


@transaction.atomic
def start_checkout(user: User, bill_id: UUID, method_id: UUID) -> OnlineCheckout:
    if not settings.SCHOOL_FAKE_GATEWAY_ENABLED:
        raise ValidationError(_("Configure a payment provider before taking online payment."))
    bill = FeeBill.objects.get(
        pk=bill_id, assignment__student_id__in=visible_students(user).values("pk"), is_void=False
    )
    invoice = Invoice.objects.select_for_update().get(pk=bill.invoice_id, is_void=False)
    method = PaymentMethod.objects.get(pk=method_id, is_void=False)
    if method.kind not in (
        PaymentMethod.Kind.ESEWA,
        PaymentMethod.Kind.KHALTI,
        PaymentMethod.Kind.CONNECTIPS,
    ):
        raise ValidationError(_("Choose an online payment method."))
    amount = invoice.total - invoice_paid(invoice)
    if amount <= 0:
        raise ValidationError(_("This bill has no balance due."))
    result = fake_gateway.initiate(f"{bill.tenant_id}:{bill.pk}:{method.pk}:{amount}", amount)
    checkout, _created = OnlineCheckout.objects.get_or_create(
        reference=result.reference, defaults={"bill": bill, "method": method, "amount": amount}
    )
    return checkout


def send_fee_reminders(now: datetime) -> int:
    settings_row = due_schedule("school-fee-sms", now)
    if settings_row is None:
        return 0
    template = Template.objects.filter(
        code=settings_row["template"],
        language=settings_row["language"],
        channel=Channel.SMS,
        is_void=False,
    ).first()
    if not template:
        return 0
    bills = FeeBill.objects.filter(
        invoice__due_on__lte=now.date(),
        is_void=False,
        invoice__status__in=[Invoice.Status.ISSUED, Invoice.Status.PARTIAL],
        invoice__is_void=False,
    ).select_related("invoice", "assignment__student__person")
    total = 0
    for bill in bills:
        student = bill.assignment.student
        guardian = guardian_phone(student.pk)
        if not guardian:
            continue
        phone, account = guardian
        enqueue(
            template,
            key=f"fee-due:{bill.pk}:{now.date()}",
            user_id=account,
            destination=phone,
            values={
                "student": student.person.first_name,
                "date": bill.invoice.due_on.isoformat(),
                "amount": str(bill.invoice.total - invoice_paid(bill.invoice)),
            },
        )
        total += 1
    return total
