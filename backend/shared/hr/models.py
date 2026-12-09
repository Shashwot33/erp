from django.db import models
from kernel.accounts.models import Membership
from kernel.people.models import Person
from kernel.tenancy.models import BaseModel

from shared.finance.models import Account, JournalEntry
from shared.workflow.models import WorkflowInstance


class Employee(BaseModel):
    person = models.OneToOneField(Person, on_delete=models.PROTECT)
    membership = models.OneToOneField(Membership, on_delete=models.PROTECT, null=True, blank=True)
    code = models.SlugField(max_length=60)
    bank_details = models.TextField(blank=True, editable=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="hr_employee_code_unique")
        ]


class StaffQualification(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="qualifications")
    title = models.CharField(max_length=150)
    institution = models.CharField(max_length=150, blank=True)
    awarded_on = models.DateField(null=True, blank=True)


class Contract(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="contracts")
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)
    title = models.CharField(max_length=150)


class LeaveType(BaseModel):
    name = models.CharField(max_length=100)
    workflow_code = models.SlugField(max_length=70)
    unpaid = models.BooleanField(default=False)


class LeaveRequest(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    starts_on = models.DateField()
    ends_on = models.DateField()
    reason = models.CharField(max_length=300)
    workflow = models.OneToOneField(WorkflowInstance, on_delete=models.PROTECT, null=True)


class Shift(BaseModel):
    name = models.CharField(max_length=100)
    starts_at = models.TimeField()
    ends_at = models.TimeField()


class AttendanceLog(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, null=True)
    recorded_at = models.DateTimeField()
    source = models.CharField(
        max_length=10,
        choices=[
            ("manual", "Manual"),
            ("biometric", "Biometric"),
            ("mobile", "Mobile"),
        ],
    )
    direction = models.CharField(max_length=3, choices=[("in", "In"), ("out", "Out")])
    external_key = models.CharField(max_length=120)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "external_key"], name="hr_attendance_event")
        ]


class PayrollRule(BaseModel):
    code = models.SlugField(max_length=60)
    kind = models.CharField(
        max_length=3, choices=[("tax", "Tax"), ("ssf", "SSF"), ("cit", "CIT"), ("tds", "TDS")]
    )
    effective_from = models.DateField()
    effective_until = models.DateField(null=True, blank=True)
    basis_points = models.PositiveIntegerField()
    base_ceiling = models.PositiveBigIntegerField(null=True, blank=True)
    slabs = models.JSONField(default=list)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(basis_points__lte=10000), name="hr_payroll_rate_bounds"
            ),
            models.CheckConstraint(
                condition=models.Q(effective_until__isnull=True)
                | models.Q(effective_until__gte=models.F("effective_from")),
                name="hr_payroll_rule_dates",
            ),
            models.UniqueConstraint(
                fields=["tenant", "code", "effective_from"], name="hr_payroll_rule_revision"
            ),
        ]


class SalaryStructure(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    effective_from = models.DateField()
    earnings = models.JSONField(default=list)
    deductions = models.JSONField(default=list)
    attendance_policy = models.JSONField(default=dict, blank=True)
    expense_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    payable_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["employee", "effective_from"], name="hr_salary_date")
        ]


class Payslip(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        LOCKED = "locked", "Locked"

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    month = models.DateField()
    gross = models.PositiveBigIntegerField()
    deductions = models.PositiveBigIntegerField()
    net = models.PositiveBigIntegerField()
    components = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status, default=Status.DRAFT)
    approved_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, related_name="+"
    )
    locked_at = models.DateTimeField(null=True)
    journal_entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT, null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["employee", "month"], name="hr_payslip_month")
        ]
