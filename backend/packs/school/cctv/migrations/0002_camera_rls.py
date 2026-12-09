from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_cctv", "0001_initial")]
    operations = [enable("school_cctv_camera")]
