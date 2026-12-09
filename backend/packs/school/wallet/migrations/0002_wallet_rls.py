from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_wallet", "0001_initial")]
    operations = [
        enable("school_wallet_wallet"),
        enable("school_wallet_wallettransaction", append_only=True),
        migrations.RunSQL(
            """
            CREATE TRIGGER school_wallet_immutable_transaction
            BEFORE UPDATE OR DELETE ON school_wallet_wallettransaction
            FOR EACH ROW EXECUTE FUNCTION finance_prevent_ledger_mutation()
            """,
            "DROP TRIGGER school_wallet_immutable_transaction ON school_wallet_wallettransaction",
        ),
    ]
