from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_students", "0004_directorylink")]
    operations = [enable("school_students_directorylink")]
