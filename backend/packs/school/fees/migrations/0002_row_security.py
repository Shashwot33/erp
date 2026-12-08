from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("school_fees", "0001_initial"),
    ]
    operations = [
        enable("school_fees_feestructure"),
        enable("school_fees_feeline"),
        enable("school_fees_feeassignment"),
        enable("school_fees_feerun"),
        enable("school_fees_feebill"),
        enable("school_fees_onlinecheckout"),
    ]
