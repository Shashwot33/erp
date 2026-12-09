from django.db import migrations

from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("events", "0001_initial")]
    operations = [enable("events_outboxevent")]
