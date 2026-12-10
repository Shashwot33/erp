from django.db import models
from django.utils.translation import gettext_lazy as _
from kernel.people.models import Person
from kernel.tenancy.models import BaseModel


class Account(BaseModel):
    class Kind(models.TextChoices):
        ASSET = "asset", _("Asset")
        LIABILITY = "liability", _("Liability")
        INCOME = "income", _("Income")
        EXPENSE = "expense", _("Expense")
        EQUITY = "equity", _("Equity")

    code = models.SlugField(max_length=40)
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=12, choices=Kind)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="finance_account_code_unique")
        ]


class FiscalYear(BaseModel):
    code = models.SlugField(max_length=20)
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="finance_fiscal_code_unique"),
            models.CheckConstraint(
                condition=models.Q(starts_on__lte=models.F("ends_on")),
                name="finance_fiscal_dates_ordered",
            ),
        ]


class NumberSequence(BaseModel):
    year = models.ForeignKey(FiscalYear, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10)
    current = models.PositiveBigIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "year", "kind"], name="finance_sequence_unique"
            )
        ]


class JournalEntry(BaseModel):
    date = models.DateField(db_index=True)
    source = models.SlugField(max_length=40)
    reference = models.UUIDField()
    memo = models.CharField(max_length=200, blank=True)
    reverses = models.OneToOneField(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="reversal"
    )

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "source", "reference"], name="finance_entry_source_unique"
            )
        ]


class JournalLine(BaseModel):
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    debit = models.PositiveBigIntegerField(default=0)
    credit = models.PositiveBigIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(debit__gt=0, credit=0) | models.Q(credit__gt=0, debit=0),
                name="finance_line_single_side",
            ),
        ]


class TaxRule(BaseModel):
    name = models.CharField(max_length=150)
    basis_points = models.PositiveIntegerField()
    liability_account = models.ForeignKey(Account, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(basis_points__lte=10000), name="finance_tax_rate_range"
            ),
        ]


class ChargeItem(BaseModel):
    name = models.CharField(max_length=150)
    default_price = models.PositiveBigIntegerField()
    income_account = models.ForeignKey(Account, on_delete=models.PROTECT)
    tax_rule = models.ForeignKey(TaxRule, on_delete=models.PROTECT, null=True, blank=True)


class DiscountRule(BaseModel):
    class Kind(models.TextChoices):
        FIXED = "fixed", _("Fixed")
        PERCENTAGE = "percentage", _("Percentage")
        SIBLING = "sibling", _("Sibling")
        SCHOLARSHIP = "scholarship", _("Scholarship")

    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=12, choices=Kind)
    fixed_paisa = models.PositiveBigIntegerField(default=0)
    basis_points = models.PositiveIntegerField(default=0)
    requires_approval = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(basis_points__lte=10000), name="finance_discount_rate_range"
            ),
        ]


class PaymentMethod(BaseModel):
    class Kind(models.TextChoices):
        CASH = "cash", _("Cash")
        CHEQUE = "cheque", _("Cheque")
        BANK = "bank", _("Bank")
        ESEWA = "esewa", _("eSewa")
        KHALTI = "khalti", _("Khalti")
        CONNECTIPS = "connectips", _("ConnectIPS")
        FONEPAY = "fonepay", _("Fonepay")

    kind = models.CharField(max_length=12, choices=Kind)
    label = models.CharField(max_length=150)
    asset_account = models.ForeignKey(Account, on_delete=models.PROTECT)


class Invoice(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        ISSUED = "issued", _("Issued")
        PARTIAL = "partially_paid", _("Partially paid")
        PAID = "paid", _("Paid")
        VOID = "void", _("Void")

    customer = models.ForeignKey(Person, on_delete=models.PROTECT)
    number = models.CharField(max_length=60, null=True, blank=True)
    due_on = models.DateField()
    issued_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status, default=Status.DRAFT)
    total = models.PositiveBigIntegerField(default=0)
    issued_entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT, null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "number"], name="finance_invoice_number_unique"
            )
        ]


class InvoiceLine(BaseModel):
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    charge = models.ForeignKey(ChargeItem, on_delete=models.PROTECT, null=True)
    description = models.CharField(max_length=150)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.PositiveBigIntegerField()
    discount = models.PositiveBigIntegerField(default=0)
    discount_rule = models.ForeignKey(DiscountRule, on_delete=models.PROTECT, null=True)
    tax = models.PositiveBigIntegerField(default=0)
    income_account = models.ForeignKey(Account, on_delete=models.PROTECT, null=True)
    tax_account = models.ForeignKey(Account, on_delete=models.PROTECT, null=True, related_name="+")
    transfer_account = models.ForeignKey(
        Account, on_delete=models.PROTECT, null=True, related_name="+"
    )
    service_day = models.DateField(null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    transfer_account__isnull=True,
                    charge__isnull=False,
                    income_account__isnull=False,
                )
                | models.Q(
                    transfer_account__isnull=False,
                    charge__isnull=True,
                    income_account__isnull=True,
                    discount_rule__isnull=True,
                    tax_account__isnull=True,
                    tax=0,
                    service_day__isnull=False,
                ),
                name="finance_invoice_line_posting_kind",
            )
        ]


class Payment(BaseModel):
    customer = models.ForeignKey(Person, on_delete=models.PROTECT)
    method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT)
    date = models.DateField(db_index=True)
    amount = models.PositiveBigIntegerField()
    receipt_number = models.CharField(max_length=60)
    idempotency_key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "idempotency_key"], name="finance_payment_key_unique"
            ),
            models.UniqueConstraint(
                fields=["tenant", "receipt_number"], name="finance_receipt_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="finance_payment_positive"
            ),
        ]


class PaymentAllocation(BaseModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="allocations")
    amount = models.PositiveBigIntegerField()
    entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="finance_allocation_positive"
            ),
        ]


class IdempotencyKey(BaseModel):
    namespace = models.SlugField(max_length=60)
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    result_type = models.CharField(max_length=100, blank=True)
    result_id = models.UUIDField(null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "namespace", "key"], name="finance_idempotency_unique"
            ),
        ]


class GatewayWebhookDelivery(BaseModel):
    provider = models.CharField(max_length=20)
    event_key = models.CharField(max_length=200, blank=True)
    payload = models.BinaryField()
    signature = models.CharField(max_length=512, blank=True)
    verified = models.BooleanField(default=False)
    outcome = models.CharField(max_length=20, default="received")
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, null=True)


class EmiPlan(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        BROKEN = "broken", _("Broken")
        COMPLETED = "completed", _("Completed")

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="emi_plans")
    balance = models.PositiveBigIntegerField()
    grace_days = models.PositiveSmallIntegerField()
    reminder_days_before = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=12, choices=Status, default=Status.ACTIVE)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["invoice"],
                condition=models.Q(is_void=False),
                name="finance_active_emi_invoice_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(balance__gt=0), name="finance_emi_balance_positive"
            ),
        ]


class EmiInstallment(BaseModel):
    plan = models.ForeignKey(EmiPlan, on_delete=models.PROTECT, related_name="installments")
    number = models.PositiveSmallIntegerField()
    due_on = models.DateField()
    amount = models.PositiveBigIntegerField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "number"], name="finance_emi_installment_number"
            ),
            models.CheckConstraint(
                condition=models.Q(number__gte=1, number__lte=3, amount__gt=0),
                name="finance_emi_installment_bounds",
            ),
        ]


class EmiAllocation(BaseModel):
    installment = models.ForeignKey(
        EmiInstallment, on_delete=models.PROTECT, related_name="allocations"
    )
    payment_allocation = models.ForeignKey(
        PaymentAllocation, on_delete=models.PROTECT, related_name="emi_allocations"
    )
    amount = models.PositiveBigIntegerField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["installment", "payment_allocation"],
                name="finance_emi_allocation_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="finance_emi_allocation_positive"
            ),
        ]


class Refund(BaseModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=200)
    entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)


class LateFeeRule(BaseModel):
    charge = models.ForeignKey(ChargeItem, on_delete=models.PROTECT)
    grace_days = models.PositiveSmallIntegerField(default=0)


class LateFee(BaseModel):
    source = models.OneToOneField(Invoice, on_delete=models.PROTECT, related_name="late_fee")
    invoice = models.OneToOneField(Invoice, on_delete=models.PROTECT, related_name="late_fee_bill")
    rule = models.ForeignKey(LateFeeRule, on_delete=models.PROTECT)
