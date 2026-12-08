from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("notify", "0001_initial")]
    operations = [
        enable("notify_template"),
        enable("notify_message"),
        enable("notify_deliveryattempt"),
        enable("notify_userpreference"),
        enable("notify_smscredit"),
        enable("notify_smsusage"),
    ]
