from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_portal", "0001_initial"), ("tenancy", "0002_row_security")]
    operations = [
        enable("school_portal_pushsubscription"),
        enable("school_portal_thread"),
        enable("school_portal_threadmessage"),
    ]
