from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("hr", "0006_staffqualification")]
    operations = [enable("hr_staffqualification")]
