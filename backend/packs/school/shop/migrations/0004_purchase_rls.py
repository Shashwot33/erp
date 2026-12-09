from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [
        ("school_shop", "0003_purchase_purchaseline_and_more"),
        ("school_wallet", "0004_wallet_card_rls"),
    ]
    operations = [
        enable("school_shop_purchase", append_only=True),
        enable("school_shop_purchaseline", append_only=True),
        migrations.RunSQL(
            """
            CREATE TRIGGER school_shop_purchase_immutable BEFORE UPDATE OR DELETE
            ON school_shop_purchase FOR EACH ROW EXECUTE FUNCTION finance_prevent_ledger_mutation();
            CREATE TRIGGER school_shop_purchase_line_immutable BEFORE UPDATE OR DELETE
            ON school_shop_purchaseline FOR EACH ROW
            EXECUTE FUNCTION finance_prevent_ledger_mutation();
            """,
            """
            DROP TRIGGER school_shop_purchase_line_immutable ON school_shop_purchaseline;
            DROP TRIGGER school_shop_purchase_immutable ON school_shop_purchase;
            """,
        ),
    ]
