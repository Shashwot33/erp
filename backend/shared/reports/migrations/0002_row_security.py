from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("reports", "0001_initial")]
    operations = [
        enable("reports_savedreport"),
    ]
