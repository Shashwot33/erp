from django.db import migrations
from kernel.tenancy.rls import enable


class Migration(migrations.Migration):
    dependencies = [("school_gate", "0001_initial")]
    operations = [
        enable("school_gate_biometricconsent"),
        enable("school_gate_gatescan", append_only=True),
        migrations.RunSQL(
            """
            CREATE TRIGGER school_gate_immutable_scan
            BEFORE UPDATE OR DELETE ON school_gate_gatescan
            FOR EACH ROW EXECUTE FUNCTION finance_prevent_ledger_mutation()
            """,
            "DROP TRIGGER school_gate_immutable_scan ON school_gate_gatescan",
        ),
    ]
