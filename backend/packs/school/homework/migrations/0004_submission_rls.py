from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_homework", "0003_submissions")]
    operations = [enable("school_homework_submission")]
