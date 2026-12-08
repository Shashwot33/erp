from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_homework", "0001_initial"), ("tenancy", "0002_row_security")]
    operations = [
        enable("school_homework_homework"),
    ]
