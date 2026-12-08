from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("school_attendance", "0001_initial"),
    ]
    operations = [
        enable("school_attendance_attendancerecord"),
        enable("school_attendance_deviceevent"),
        enable("school_attendance_studentleave"),
    ]
