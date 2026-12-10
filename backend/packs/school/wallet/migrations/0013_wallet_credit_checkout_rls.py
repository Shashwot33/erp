from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_wallet", "0012_walletcreditcheckout")]
    operations = [enable("school_wallet_walletcreditcheckout")]
