from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_admissions", "0002_initial")]
    operations = [
        enable("school_admissions_inquiry"),
        enable("school_admissions_applicationform"),
        enable("school_admissions_application"),
        enable("school_admissions_entrancetest"),
        enable("school_admissions_admissiondecision"),
        enable("school_admissions_admission"),
    ]
