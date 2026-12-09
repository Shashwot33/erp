from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_transport", "0001_initial")]
    operations = [
        enable("school_transport_bus"),
        enable("school_transport_rider"),
        enable("school_transport_trip"),
    ]
