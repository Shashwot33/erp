from django.db import migrations
from kernel.tenancy.rls import enable

CHECK_BALANCE = """
CREATE FUNCTION finance_require_balanced_journal() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    target_entry uuid;
    previous_tenant text;
    line_count bigint;
    debits numeric;
    credits numeric;
BEGIN
    IF TG_TABLE_NAME = 'finance_journalentry' THEN
        target_entry := NEW.id;
    ELSE
        target_entry := NEW.entry_id;
    END IF;
    previous_tenant := current_setting('sansar.tenant_id', true);
    PERFORM set_config('sansar.tenant_id', NEW.tenant_id::text, true);
    SELECT count(*), coalesce(sum(line.debit), 0), coalesce(sum(line.credit), 0)
      INTO line_count, debits, credits
      FROM public.finance_journalline AS line
     WHERE line.entry_id = target_entry
       AND line.tenant_id = NEW.tenant_id AND NOT line.is_void;
    PERFORM set_config('sansar.tenant_id', coalesce(previous_tenant, ''), true);
    IF line_count < 2 OR debits <> credits THEN
        RAISE EXCEPTION 'Unbalanced journal entry %', target_entry
            USING ERRCODE = '23514', CONSTRAINT = 'finance_balanced_journal';
    END IF;
    RETURN NULL;
END;
$$;
CREATE CONSTRAINT TRIGGER finance_entry_balance
AFTER INSERT ON finance_journalentry DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION finance_require_balanced_journal();
CREATE CONSTRAINT TRIGGER finance_line_balance
AFTER INSERT ON finance_journalline DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION finance_require_balanced_journal();

CREATE FUNCTION finance_prevent_ledger_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Ledger rows are append-only' USING ERRCODE = '23514';
END;
$$;
CREATE TRIGGER finance_immutable_entry BEFORE UPDATE OR DELETE ON finance_journalentry
FOR EACH ROW EXECUTE FUNCTION finance_prevent_ledger_mutation();
CREATE TRIGGER finance_immutable_line BEFORE UPDATE OR DELETE ON finance_journalline
FOR EACH ROW EXECUTE FUNCTION finance_prevent_ledger_mutation();
"""

UNINSTALL = """
DROP TRIGGER finance_immutable_line ON finance_journalline;
DROP TRIGGER finance_immutable_entry ON finance_journalentry;
DROP TRIGGER finance_line_balance ON finance_journalline;
DROP TRIGGER finance_entry_balance ON finance_journalentry;
DROP FUNCTION finance_prevent_ledger_mutation();
DROP FUNCTION finance_require_balanced_journal();
"""


class Migration(migrations.Migration):
    dependencies = [("finance", "0001_initial"), ("people", "0002_seed_and_scope")]
    operations = [
        enable("finance_account"),
        enable("finance_taxrule"),
        enable("finance_chargeitem"),
        enable("finance_discountrule"),
        enable("finance_fiscalyear"),
        enable("finance_numbersequence"),
        enable("finance_journalentry", append_only=True),
        enable("finance_journalline", append_only=True),
        enable("finance_invoice"),
        enable("finance_invoiceline"),
        enable("finance_paymentmethod"),
        enable("finance_payment"),
        enable("finance_paymentallocation"),
        enable("finance_refund"),
        enable("finance_latefeerule"),
        enable("finance_latefee"),
        migrations.RunSQL(CHECK_BALANCE, UNINSTALL),
    ]
