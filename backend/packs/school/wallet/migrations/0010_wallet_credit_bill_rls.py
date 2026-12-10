from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_wallet", "0009_walletcreditbill_walletcreditbillpurchase")]
    operations = [
        enable("school_wallet_walletcreditbill"),
        enable("school_wallet_walletcreditbillpurchase"),
    ]
