from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from shared.finance.gateways import FakeGateway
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
from packs.school.fees.models import (
    FeeAssignment,
    FeeBill,
    FeeLine,
    FeeRun,
    FeeStructure,
    OnlineCheckout,
)
from packs.school.students.models import Enrollment, GuardianLink, StudentProfile
from packs.school.students.selectors import visible_students

fake_gateway = FakeGateway()


@dataclass(frozen=True)
class FeePrice:
    charge_id: UUID
    amount: int
    discount_id: UUID | None = None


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
        )
    return structure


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


def charges_for(assignment: FeeAssignment) -> list[LineInput]:
    rows = []
    for line in assignment.structure.lines.filter(is_void=False).select_related("discount"):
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
def prepare_run(structure_id: UUID, period: str, due_on: date) -> FeeRun:
    structure = FeeStructure.objects.get(pk=structure_id, is_void=False)
    run, _created = FeeRun.objects.get_or_create(
        structure=structure, period=period, defaults={"due_on": due_on}
    )
    if run.due_on != due_on:
        raise ValidationError(_("This billing period already has a different due date."))
    return run


@transaction.atomic
def generate_fees(run_id: UUID) -> FeeRun:
    run = FeeRun.objects.select_for_update().get(pk=run_id, is_void=False)
    if run.status == "done":
        return run
    assignments = FeeAssignment.objects.filter(
        structure_id=run.structure_id,
        is_void=False,
        student__is_void=False,
        student__status=StudentProfile.Status.ACTIVE,
    ).select_related("student")
    count = 0
    for assignment in assignments.order_by("id"):
        if not FeeBill.objects.filter(run=run, assignment=assignment).exists():
            lines = charges_for(assignment)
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
