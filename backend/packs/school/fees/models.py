from django.db import models
from django.utils.translation import gettext_lazy as _
from kernel.tenancy.models import BaseModel
from shared.finance.models import ChargeItem, DiscountRule, Invoice, PaymentMethod

from packs.school.academics.models import AcademicYear, Class
from packs.school.students.models import StudentProfile


class FeeStructure(BaseModel):
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    classroom = models.ForeignKey(Class, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["year", "classroom"],
                condition=models.Q(is_void=False),
                name="school_active_class_fee_structure",
            )
        ]


class FeeLine(BaseModel):
    class Frequency(models.TextChoices):
        MONTHLY = "monthly", _("Monthly")
        ONE_TIME = "one_time", _("One time")

    structure = models.ForeignKey(FeeStructure, on_delete=models.PROTECT, related_name="lines")
    charge = models.ForeignKey(ChargeItem, on_delete=models.PROTECT)
    amount = models.PositiveBigIntegerField()
    discount = models.ForeignKey(DiscountRule, on_delete=models.PROTECT, null=True)
    frequency = models.CharField(
        max_length=10, choices=Frequency.choices, default=Frequency.MONTHLY
    )

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["structure", "charge"], name="school_fee_structure_charge"
            )
        ]


class FeeAssignment(BaseModel):
    structure = models.ForeignKey(FeeStructure, on_delete=models.PROTECT)
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT)
    overrides = models.JSONField(default=dict)
    scholarship = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["structure", "student"],
                condition=models.Q(is_void=False),
                name="school_active_fee_assignment",
            )
        ]


class FeeRun(BaseModel):
    class Cycle(models.TextChoices):
        MANUAL = "manual", _("Manual")
        BS_MONTHLY = "bs_monthly", _("BS monthly")

    structure = models.ForeignKey(FeeStructure, on_delete=models.PROTECT)
    period = models.SlugField(max_length=40)
    due_on = models.DateField()
    cycle = models.CharField(max_length=10, choices=Cycle.choices, default=Cycle.MANUAL)
    status = models.CharField(max_length=10, default="pending")
    count = models.PositiveIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["structure", "period"], name="school_fee_run_period")
        ]


class FeeBill(BaseModel):
    run = models.ForeignKey(FeeRun, on_delete=models.PROTECT)
    assignment = models.ForeignKey(FeeAssignment, on_delete=models.PROTECT)
    invoice = models.OneToOneField(Invoice, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["run", "assignment"], name="school_student_period_bill")
        ]


class OnlineCheckout(BaseModel):
    bill = models.ForeignKey(FeeBill, on_delete=models.PROTECT)
    method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT)
    reference = models.CharField(max_length=120)
    amount = models.PositiveBigIntegerField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "reference"], name="school_checkout_ref")
        ]


class MonthlyBillingRun(BaseModel):
    period = models.CharField(max_length=10)
    due_on = models.DateField()
    dry_run = models.BooleanField(default=False)
    status = models.CharField(max_length=10, default="pending")
    count = models.PositiveIntegerField(default=0)
    report = models.JSONField(default=list)
    idempotency_key = models.CharField(max_length=128)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "idempotency_key"],
                name="school_monthly_billing_idempotency",
            ),
        ]
