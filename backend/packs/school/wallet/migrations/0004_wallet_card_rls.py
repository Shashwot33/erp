from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_wallet", "0003_walletcard_and_more")]
    operations = [enable("school_wallet_walletcard")]
