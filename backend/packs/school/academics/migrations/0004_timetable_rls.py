from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_academics", "0003_timetableslot")]
    operations = [enable("school_academics_timetableslot")]
