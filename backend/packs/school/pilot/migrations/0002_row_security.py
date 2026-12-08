from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_pilot", "0001_initial")]
    operations = [enable("school_pilot_openingbalance")]
