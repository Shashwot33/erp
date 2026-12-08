from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("hr", "0002_initial")]
    operations = [
        enable("hr_employee"),
        enable("hr_contract"),
        enable("hr_leavetype"),
        enable("hr_leaverequest"),
        enable("hr_attendancelog"),
        enable("hr_shift"),
        enable("hr_salarystructure"),
        enable("hr_payrollrule"),
        enable("hr_payslip"),
    ]
