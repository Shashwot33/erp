from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_shop", "0001_initial")]
    operations = [enable("school_shop_shop"), enable("school_shop_product")]
