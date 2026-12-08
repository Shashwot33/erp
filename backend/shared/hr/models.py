from django.db import models
from kernel.people.models import Person
from kernel.tenancy.models import BaseModel

from shared.finance.models import Account, JournalEntry
from shared.workflow.models import WorkflowInstance


class Employee(BaseModel):
    person = models.OneToOneField(Person, on_delete=models.PROTECT)
    code = models.SlugField(max_length=60)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="hr_employee_code_unique")
        ]


class Contract(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="contracts")
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)
    title = models.CharField(max_length=150)


class LeaveType(BaseModel):
    name = models.CharField(max_length=100)
    workflow_code = models.SlugField(max_length=70)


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
    kind = models.CharField(max_length=3, choices=[("tax", "Tax"), ("ssf", "SSF")])
    effective_from = models.DateField()
    basis_points = models.PositiveIntegerField()
    account = models.ForeignKey(Account, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(basis_points__lte=10000), name="hr_payroll_rate_bounds"
            ),
        ]


class SalaryStructure(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    effective_from = models.DateField()
    earnings = models.JSONField(default=list)
    deductions = models.JSONField(default=list)
    expense_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    payable_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["employee", "effective_from"], name="hr_salary_date")
        ]


class Payslip(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    month = models.DateField()
    gross = models.PositiveBigIntegerField()
    deductions = models.PositiveBigIntegerField()
    net = models.PositiveBigIntegerField()
    components = models.JSONField(default=dict)
    journal_entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["employee", "month"], name="hr_payslip_month")
        ]
