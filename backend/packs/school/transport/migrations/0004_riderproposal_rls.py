from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_transport", "0003_riderproposal")]
    operations = [enable("school_transport_riderproposal")]
