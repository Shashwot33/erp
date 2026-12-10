from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from typing import Protocol
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.i18n.numbers import Money
from kernel.people.models import Person
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import Tenant, TenantSetting

from shared.finance.idempotency import idempotent
from shared.finance.models import (
    Account,
    ChargeItem,
    DiscountRule,
    EmiAllocation,
    EmiInstallment,
    EmiPlan,
    FiscalYear,
    Invoice,
    InvoiceLine,
    JournalEntry,
    JournalLine,
    LateFee,
    LateFeeRule,
    NumberSequence,
    Payment,
    PaymentAllocation,
    PaymentMethod,
    Refund,
)


class ApprovalHook(Protocol):
    def approved(self, rule: DiscountRule, approval_id: UUID | None) -> bool: ...


@dataclass(frozen=True)
class LineInput:
    charge_id: UUID
    quantity: int = 1
    unit_price: int | None = None
    discount_rule_id: UUID | None = None
    eligible: bool = False
    approval_id: UUID | None = None


@dataclass(frozen=True)
class ReceivableLineInput:
    description: str
    day: date
    quantity: int
    unit_price: int
    credit_amount: int
    asset_account_id: UUID


@dataclass(frozen=True)
class Posting:
    account_id: UUID
    debit: int = 0
    credit: int = 0


@dataclass(frozen=True)
class Allocation:
    invoice_id: UUID
    amount: int


def checked_paisa(value: int, *, positive: bool = False) -> int:
    try:
        Money(value)
    except (OverflowError, TypeError) as exc:
        raise ValidationError(_("Enter a valid amount in integer paisa.")) from exc
    if value < 0 or (positive and value == 0):
        raise ValidationError(_("Enter a positive amount in integer paisa."))
    return value


def basis_amount(amount: int, basis_points: int) -> int:
    return (amount * basis_points + 5000) // 10000


FISCAL_LOCK_SETTING = "finance-fiscal-year-locked-until"


def fiscal_year_locked_until() -> date | None:
    setting = TenantSetting.objects.filter(key=FISCAL_LOCK_SETTING, is_void=False).first()
    if setting is None:
        return None
    value = setting.value
    if not isinstance(value, str):
        raise ValidationError(_("The fiscal lock date setting is invalid."))
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(_("The fiscal lock date setting is invalid.")) from exc


@transaction.atomic
def set_fiscal_year_lock(locked_until: date | None) -> None:
    setting = TenantSetting.objects.select_for_update().filter(key=FISCAL_LOCK_SETTING).first()
    if setting is None:
        if locked_until is not None:
            TenantSetting.objects.create(
                key=FISCAL_LOCK_SETTING,
                value=locked_until.isoformat(),
            )
        return
    if locked_until is None:
        setting.is_void = True
    else:
        setting.value = locked_until.isoformat()
        setting.is_void = False
    setting.save()


def ensure_fiscal_date_open(day: date) -> None:
    locked_until = fiscal_year_locked_until()
    if locked_until is not None and day <= locked_until:
        raise ValidationError(_("This fiscal date is locked. Post a reversal in an open period."))


def calculate_discount(
    amount: int,
    rule: DiscountRule,
    *,
    eligible: bool,
    approval_id: UUID | None = None,
    approval_hook: ApprovalHook | None = None,
) -> int:
    if rule.is_void:
        raise ValidationError(_("Choose an active discount rule."))
    if rule.kind in (DiscountRule.Kind.SIBLING, DiscountRule.Kind.SCHOLARSHIP) and not eligible:
        return 0
    if rule.requires_approval and (
        approval_hook is None or not approval_hook.approved(rule, approval_id)
    ):
        raise ValidationError(_("This discount requires approval."))
    raw = (
        rule.fixed_paisa
        if rule.kind == DiscountRule.Kind.FIXED
        else basis_amount(amount, rule.basis_points)
    )
    return min(amount, checked_paisa(raw))


@transaction.atomic
def post_journal(
    postings: list[Posting],
    *,
    source: str,
    reference: UUID,
    day: date,
    memo: str = "",
    reverses: JournalEntry | None = None,
) -> JournalEntry:
    ensure_fiscal_date_open(day)
    if len(postings) < 2 or sum(line.debit for line in postings) != sum(
        line.credit for line in postings
    ):
        raise ValidationError(_("Journal debit and credit must balance."))
    for line in postings:
        checked_paisa(line.debit)
        checked_paisa(line.credit)
        if bool(line.debit) == bool(line.credit):
            raise ValidationError(_("Each journal line must debit or credit a single account."))
    account_ids = {line.account_id for line in postings}
    accounts = Account.objects.filter(pk__in=account_ids, is_void=False)
    if accounts.count() != len(account_ids):
        raise ValidationError(_("Choose active ledger accounts."))
    entry = JournalEntry.objects.create(
        date=day, source=source, reference=reference, memo=memo, reverses=reverses
    )
    for posting in postings:
        JournalLine.objects.create(
            entry=entry, account_id=posting.account_id, debit=posting.debit, credit=posting.credit
        )
    return entry


@transaction.atomic
def reverse_journal(
    entry: JournalEntry, *, source: str, reference: UUID, day: date
) -> JournalEntry:
    entry = JournalEntry.objects.select_for_update().get(pk=entry.pk, is_void=False)
    if hasattr(entry, "reversal"):
        raise ValidationError(_("This journal entry has already been reversed."))
    return post_journal(
        [
            Posting(line.account_id, debit=line.credit, credit=line.debit)
            for line in entry.lines.all()
        ],
        source=source,
        reference=reference,
        day=day,
        reverses=entry,
    )


@transaction.atomic
def create_fiscal_year(code: str, starts_on: date, ends_on: date) -> FiscalYear:
    key = tenant_id()
    if key is None:
        raise ValidationError(_("An active tenant is required."))
    Tenant.objects.select_for_update().get(pk=key)
    if (
        starts_on > ends_on
        or FiscalYear.objects.filter(
            is_void=False, starts_on__lte=ends_on, ends_on__gte=starts_on
        ).exists()
    ):
        raise ValidationError(_("Fiscal periods must be valid and must not overlap."))
    return FiscalYear.objects.create(code=code, starts_on=starts_on, ends_on=ends_on)


def next_number(kind: str, day: date) -> str:
    try:
        year = FiscalYear.objects.get(starts_on__lte=day, ends_on__gte=day, is_void=False)
    except FiscalYear.DoesNotExist as exc:
        raise ValidationError(_("Configure the fiscal period for this date.")) from exc
    sequence, _created = NumberSequence.objects.select_for_update().get_or_create(
        kind=kind, year=year
    )
    sequence.current += 1
    sequence.save()
    return f"{kind}-{year.code}-{sequence.current:06d}"


def control_account(key: str, kind: Account.Kind) -> Account:
    setting = TenantSetting.objects.filter(key=f"finance-{key}", is_void=False).first()
    code = setting.value if setting is not None else None
    if isinstance(code, str):
        account = Account.objects.filter(code=code, kind=kind, is_void=False).first()
        if account:
            return account
    raise ValidationError(_("Configure active finance control accounts for this tenant."))


@transaction.atomic
def draft_invoice(
    customer_id: UUID,
    due_on: date,
    lines: list[LineInput],
    *,
    approval_hook: ApprovalHook | None = None,
) -> Invoice:
    if not lines:
        raise ValidationError(_("At least one invoice line is required."))
    customer = Person.objects.get(pk=customer_id, is_void=False)
    invoice = Invoice.objects.create(customer=customer, due_on=due_on)
    total = 0
    for item in lines:
        charge = ChargeItem.objects.select_related("income_account").get(
            pk=item.charge_id, is_void=False
        )
        quantity = item.quantity
        if type(quantity) is not int or quantity < 1:
            raise ValidationError(_("Quantity must be positive."))
        price = checked_paisa(charge.default_price if item.unit_price is None else item.unit_price)
        gross = checked_paisa(price * quantity)
        rule = DiscountRule.objects.get(pk=item.discount_rule_id) if item.discount_rule_id else None
        discount = (
            calculate_discount(
                gross,
                rule,
                eligible=item.eligible,
                approval_id=item.approval_id,
                approval_hook=approval_hook,
            )
            if rule is not None
            else 0
        )
        tax_account_id = None
        tax = 0
        if charge.tax_rule_id:
            tax_rule = charge.tax_rule
            if (
                tax_rule is None
                or tax_rule.is_void
                or tax_rule.liability_account.kind != Account.Kind.LIABILITY
            ):
                raise ValidationError(_("Choose an active liability tax account."))
            tax_account_id = tax_rule.liability_account_id
            tax = basis_amount(gross - discount, tax_rule.basis_points)
        if charge.income_account.kind != Account.Kind.INCOME:
            raise ValidationError(_("Charge items require an income account."))
        InvoiceLine.objects.create(
            invoice=invoice,
            charge=charge,
            description=charge.name,
            quantity=quantity,
            unit_price=price,
            discount=discount,
            discount_rule=rule,
            tax=tax,
            income_account_id=charge.income_account_id,
            tax_account_id=tax_account_id,
        )
        total = checked_paisa(total + gross - discount + tax)
    invoice.total = total
    invoice.save()
    return invoice


@transaction.atomic
def draft_receivable_invoice(
    customer_id: UUID, due_on: date, lines: list[ReceivableLineInput]
) -> Invoice:
    if not lines:
        raise ValidationError(_("At least one invoice line is required."))
    invoice = Invoice.objects.create(customer_id=customer_id, due_on=due_on)
    assets = set(
        Account.objects.filter(
            pk__in={line.asset_account_id for line in lines}, kind=Account.Kind.ASSET, is_void=False
        ).values_list("pk", flat=True)
    )
    total = 0
    for line in lines:
        price = checked_paisa(line.unit_price, positive=True)
        amount = checked_paisa(line.credit_amount, positive=True)
        gross = checked_paisa(line.quantity * price, positive=True)
        if line.asset_account_id not in assets or line.quantity < 1 or amount > gross:
            raise ValidationError(_("Enter a valid wallet receivable line."))
        InvoiceLine.objects.create(
            invoice=invoice,
            description=line.description,
            quantity=line.quantity,
            unit_price=price,
            discount=gross - amount,
            service_day=line.day,
            transfer_account_id=line.asset_account_id,
        )
        total = checked_paisa(total + amount)
    invoice.total = total
    invoice.save()
    return invoice


@transaction.atomic
def issue_invoice(invoice_id: UUID, *, day: date | None = None) -> Invoice:
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id, is_void=False)
    if invoice.status != Invoice.Status.DRAFT:
        return invoice
    today = day or timezone.localdate()
    if invoice.due_on < today:
        raise ValidationError(_("The due date cannot precede invoice issue."))
    invoice.number = next_number("INV", today)
    invoice.issued_on = today
    invoice.status = Invoice.Status.ISSUED if invoice.total else Invoice.Status.PAID
    if invoice.total:
        receivable = control_account("receivable", Account.Kind.ASSET)
        lines = [Posting(receivable.pk, debit=invoice.total)]
        for line in invoice.lines.filter(is_void=False):
            net = line.quantity * line.unit_price - line.discount
            account_id = line.transfer_account_id or line.income_account_id
            if account_id is None:
                raise ValidationError(_("An invoice line is missing its ledger account."))
            if net:
                lines.append(Posting(account_id, credit=net))
            if line.tax and line.tax_account_id is not None:
                lines.append(Posting(line.tax_account_id, credit=line.tax))
        invoice.issued_entry = post_journal(
            lines, source="invoice", reference=invoice.pk, day=today
        )
    invoice.save()
    return invoice


def sum_amount(manager: object) -> int:
    # Callers use tenant-scoped related managers or querysets.
    from django.db.models import QuerySet

    if not isinstance(manager, QuerySet):
        raise TypeError("A tenant-scoped queryset is required.")
    return int(manager.aggregate(total=Sum("amount"))["total"] or 0)


def invoice_paid(invoice: Invoice) -> int:
    return sum_amount(invoice.allocations.filter(is_void=False))


def payment_credit(payment: Payment) -> int:
    return (
        payment.amount
        - sum_amount(payment.allocations.filter(is_void=False))
        - sum_amount(payment.refunds.filter(is_void=False))
    )


def refresh_invoice_status(invoice: Invoice) -> None:
    paid = invoice_paid(invoice)
    if paid == invoice.total:
        invoice.status = Invoice.Status.PAID
    elif paid:
        invoice.status = Invoice.Status.PARTIAL
    else:
        invoice.status = Invoice.Status.ISSUED
    invoice.save()


def allocate(payment: Payment, invoice: Invoice, amount: int, *, day: date) -> PaymentAllocation:
    # Callers lock the invoice before the payment.
    checked_paisa(amount, positive=True)
    if (
        invoice.customer_id != payment.customer_id
        or invoice.status not in (Invoice.Status.ISSUED, Invoice.Status.PARTIAL)
        or invoice.issued_on is None
        or day < max(invoice.issued_on, payment.date)
        or amount > invoice.total - invoice_paid(invoice)
        or amount > payment_credit(payment)
    ):
        raise ValidationError(_("The allocation exceeds the balance or is not available."))
    issued_entry = invoice.issued_entry
    if issued_entry is None:
        raise ValidationError(_("The invoice is missing its journal posting."))
    receivable_id = issued_entry.lines.get(debit__gt=0).account_id
    advances_id = payment.entry.lines.get(credit__gt=0).account_id
    ref = uuid4()
    entry = post_journal(
        [Posting(advances_id, debit=amount), Posting(receivable_id, credit=amount)],
        source="allocation",
        reference=ref,
        day=day,
    )
    result = PaymentAllocation.objects.create(
        id=ref, payment=payment, invoice=invoice, amount=amount, entry=entry
    )
    _allocate_emi_amount(result)
    refresh_invoice_status(invoice)
    return result


def _allocate_emi_amount(allocation: PaymentAllocation) -> None:
    plan = (
        EmiPlan.objects.select_for_update()
        .filter(invoice_id=allocation.invoice_id, is_void=False)
        .first()
    )
    if plan is None:
        return
    plan.balance = max(0, plan.balance - allocation.amount)
    plan.save()
    remaining = allocation.amount
    installments = list(plan.installments.select_for_update().order_by("number", "id"))
    for installment in installments:
        paid = sum_amount(installment.allocations.filter(is_void=False))
        due = installment.amount - paid
        applied = min(remaining, due)
        if applied:
            EmiAllocation.objects.create(
                installment=installment,
                payment_allocation=allocation,
                amount=applied,
            )
            remaining -= applied
        if remaining == 0:
            break
    refresh_emi_plan_status(plan)


def send_emi_reminders(today: date) -> int:
    from kernel.people.models import PersonContact

    from shared.notify.models import Channel, Template
    from shared.notify.services import enqueue

    setting = TenantSetting.objects.filter(key="finance-emi-reminder", is_void=False).first()
    if setting is None:
        return 0
    if not isinstance(setting.value, dict):
        raise ValidationError(_("Configure finance EMI reminder settings as an object."))
    template_code = setting.value.get("template")
    language = setting.value.get("language")
    if not isinstance(template_code, str) or not isinstance(language, str):
        raise ValidationError(_("Configure an EMI reminder template and language."))
    template = Template.objects.filter(
        code=template_code,
        language=language,
        channel=Channel.SMS,
        is_void=False,
    ).first()
    if template is None:
        raise ValidationError(_("The configured EMI reminder template is unavailable."))

    count = 0
    plans = EmiPlan.objects.filter(
        is_void=False,
        status__in=(EmiPlan.Status.ACTIVE, EmiPlan.Status.BROKEN),
    ).select_related("invoice", "invoice__customer")
    for plan in plans.order_by("id"):
        plan = refresh_emi_plan_status(plan, as_of=today)
        if plan.status == EmiPlan.Status.BROKEN:
            continue
        due_date = today + timedelta(days=plan.reminder_days_before)
        for installment in plan.installments.filter(due_on=due_date, is_void=False).order_by(
            "number", "id"
        ):
            paid = sum_amount(installment.allocations.filter(is_void=False))
            if paid >= installment.amount:
                continue
            phone = (
                PersonContact.objects.filter(person_id=plan.invoice.customer_id, is_void=False)
                .exclude(phone="")
                .order_by("created_at", "id")
                .values_list("phone", flat=True)
                .first()
            )
            if not phone:
                continue
            invoice_number = plan.invoice.number
            if not invoice_number:
                raise ValidationError(_("The overdue invoice is missing its number."))
            enqueue(
                template,
                key=f"emi-due:{installment.pk}:{today.isoformat()}",
                destination=phone,
                values={
                    "invoice": invoice_number,
                    "date": installment.due_on.isoformat(),
                    "amount": str(installment.amount - paid),
                },
            )
            count += 1
    return count


@transaction.atomic
def configure_emi_reminders(template_id: UUID) -> TenantSetting:
    from shared.notify.models import Channel, Template

    template = Template.objects.select_for_update().get(
        pk=template_id,
        channel=Channel.SMS,
        is_void=False,
    )
    setting = (
        TenantSetting.objects.select_for_update()
        .filter(key="finance-emi-reminder", is_void=False)
        .first()
    )
    value = {"template": template.code, "language": template.language}
    if setting is None:
        return TenantSetting.objects.create(key="finance-emi-reminder", value=value)
    setting.value = value
    setting.save()
    return setting


@transaction.atomic
def allocate_credit(payment_id: UUID, invoice_id: UUID, amount: int) -> PaymentAllocation:
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id, is_void=False)
    payment = Payment.objects.select_for_update().get(pk=payment_id, is_void=False)
    return allocate(payment, invoice, amount, day=timezone.localdate())


@transaction.atomic
def create_emi_plan(
    invoice_id: UUID,
    due_dates: list[date],
    *,
    grace_days: int,
    reminder_days_before: int,
) -> EmiPlan:
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id, is_void=False)
    today = timezone.localdate()
    if invoice.due_on >= today or invoice.status not in (
        Invoice.Status.ISSUED,
        Invoice.Status.PARTIAL,
    ):
        raise ValidationError(_("An EMI plan can only cover an overdue issued invoice."))
    if (
        len(due_dates) != 3
        or due_dates != sorted(set(due_dates))
        or due_dates[0] <= today
        or type(grace_days) is not int
        or not 0 <= grace_days <= 365
        or type(reminder_days_before) is not int
        or not 0 <= reminder_days_before <= 365
    ):
        raise ValidationError(_("Enter three future due dates and valid reminder settings."))
    balance = invoice.total - invoice_paid(invoice)
    checked_paisa(balance, positive=True)
    if balance < 3:
        raise ValidationError(
            _("The overdue balance is too small to split into three installments.")
        )
    plan = EmiPlan.objects.create(
        invoice=invoice,
        balance=balance,
        grace_days=grace_days,
        reminder_days_before=reminder_days_before,
    )
    third, remainder = divmod(balance, 3)
    for number, due_on in enumerate(due_dates, start=1):
        amount = third + int(number <= remainder)
        EmiInstallment.objects.create(
            plan=plan,
            number=number,
            due_on=due_on,
            amount=amount,
        )
    return plan


@transaction.atomic
def refresh_emi_plan_status(plan: EmiPlan, *, as_of: date | None = None) -> EmiPlan:
    plan = EmiPlan.objects.select_for_update().get(pk=plan.pk, is_void=False)
    today = as_of or timezone.localdate()
    installments = list(plan.installments.select_for_update().order_by("number", "id"))
    if len(installments) != 3:
        raise ValidationError(_("An EMI plan must contain exactly three installments."))
    paid = [
        sum_amount(installment.allocations.filter(is_void=False)) for installment in installments
    ]
    if all(
        amount >= installment.amount for installment, amount in zip(installments, paid, strict=True)
    ):
        plan.status = EmiPlan.Status.COMPLETED
    elif plan.status != EmiPlan.Status.BROKEN and any(
        amount < installment.amount and today > installment.due_on + timedelta(days=plan.grace_days)
        for installment, amount in zip(installments, paid, strict=True)
    ):
        plan.status = EmiPlan.Status.BROKEN
    if plan.status != EmiPlan.Status.ACTIVE or all(
        amount >= installment.amount for installment, amount in zip(installments, paid, strict=True)
    ):
        plan.save()
    return plan


@transaction.atomic
@idempotent("finance.payment")
def record_payment(
    *,
    customer_id: UUID,
    method_id: UUID,
    amount: int,
    key: str,
    allocations: list[Allocation],
    day: date | None = None,
) -> Payment:
    checked_paisa(amount, positive=True)
    if not key or len(key) > 128:
        raise ValidationError(_("An idempotency key of at most 128 characters is required."))
    key_scope = f"{tenant_id()}:{key}"
    lock = int.from_bytes(sha256(key_scope.encode()).digest()[:8], "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock])
    allocation_data = sorted((str(item.invoice_id), item.amount) for item in allocations)
    fingerprint = sha256(
        json.dumps(
            [
                str(customer_id),
                str(method_id),
                amount,
                allocation_data,
                day.isoformat() if day else None,
            ]
        ).encode()
    ).hexdigest()
    existing = Payment.objects.filter(idempotency_key=key).first()
    if existing:
        if existing.request_hash != fingerprint:
            raise ValidationError(_("This idempotency key is already in use for another payment."))
        return existing
    if len({item.invoice_id for item in allocations}) != len(allocations):
        raise ValidationError(_("Combine amounts for the same invoice into one allocation."))
    current_day = day or timezone.localdate()
    customer = Person.objects.get(pk=customer_id, is_void=False)
    method = PaymentMethod.objects.select_related("asset_account").get(pk=method_id, is_void=False)
    if method.asset_account.kind != Account.Kind.ASSET:
        raise ValidationError(_("Payment methods require an asset account."))
    advances = control_account("advances", Account.Kind.LIABILITY)
    invoices = {
        invoice.pk: invoice
        for invoice in Invoice.objects.select_for_update()
        .filter(pk__in=[item.invoice_id for item in allocations], is_void=False)
        .order_by("id")
    }
    if len(invoices) != len(allocations):
        raise ValidationError(_("One or more invoices are unavailable."))
    ref = uuid4()
    receipt = next_number("RCT", current_day)
    entry = post_journal(
        [Posting(method.asset_account_id, debit=amount), Posting(advances.pk, credit=amount)],
        source="payment",
        reference=ref,
        day=current_day,
    )
    payment = Payment.objects.create(
        id=ref,
        customer=customer,
        method=method,
        date=current_day,
        amount=amount,
        receipt_number=receipt,
        idempotency_key=key,
        request_hash=fingerprint,
        entry=entry,
    )
    for item in allocations:
        allocate(payment, invoices[item.invoice_id], item.amount, day=current_day)
    return payment


@transaction.atomic
def void_invoice(invoice_id: UUID) -> Invoice:
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
    if invoice.is_void:
        return invoice
    today = timezone.localdate()
    allocations = list(invoice.allocations.filter(is_void=False).select_related("entry"))
    list(
        Payment.objects.select_for_update()
        .filter(pk__in={item.payment_id for item in allocations})
        .order_by("id")
    )
    for item in allocations:
        reverse_journal(item.entry, source="allocation-void", reference=item.pk, day=today)
        item.is_void = True
        item.save()
    if invoice.issued_entry:
        reverse_journal(
            invoice.issued_entry, source="invoice-void", reference=invoice.pk, day=today
        )
    invoice.status = Invoice.Status.VOID
    invoice.is_void = True
    invoice.save()
    return invoice


@transaction.atomic
def refund_credit(payment_id: UUID, amount: int, reason: str) -> Refund:
    checked_paisa(amount, positive=True)
    payment = Payment.objects.select_for_update().select_related("entry").get(pk=payment_id)
    if amount > payment_credit(payment):
        raise ValidationError(_("Refunds cannot exceed available advance credit."))
    advance_id = payment.entry.lines.get(credit__gt=0).account_id
    cash_id = payment.entry.lines.get(debit__gt=0).account_id
    ref = uuid4()
    entry = post_journal(
        [Posting(advance_id, debit=amount), Posting(cash_id, credit=amount)],
        source="refund",
        reference=ref,
        day=timezone.localdate(),
    )
    return Refund.objects.create(id=ref, payment=payment, entry=entry, amount=amount, reason=reason)


@transaction.atomic
def apply_late_fee(invoice_id: UUID, rule_id: UUID, due_on: date) -> Invoice:
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id, is_void=False)
    existing = (
        LateFee.objects.filter(source=invoice, is_void=False).select_related("invoice").first()
    )
    if existing:
        return existing.invoice
    rule = LateFeeRule.objects.get(pk=rule_id, is_void=False)
    today = timezone.localdate()
    if invoice.status not in (
        Invoice.Status.ISSUED,
        Invoice.Status.PARTIAL,
    ) or today <= invoice.due_on + timedelta(days=rule.grace_days):
        raise ValidationError(_("This invoice is not eligible for a late fee."))
    fee = draft_invoice(invoice.customer_id, due_on, [LineInput(rule.charge_id)])
    LateFee.objects.create(source=invoice, invoice=fee, rule=rule)
    return issue_invoice(fee.pk, day=today)
