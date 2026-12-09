from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_identity", "0001_initial")]
    operations = [enable("school_identity_mailbox"), enable("school_identity_fakemailbox")]
