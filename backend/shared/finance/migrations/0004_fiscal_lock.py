from django.db import migrations

FISCAL_LOCK = """
CREATE FUNCTION finance_enforce_fiscal_lock() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    previous_tenant text;
    locked_until date;
    locked_value text;
BEGIN
    previous_tenant := current_setting('sansar.tenant_id', true);
    PERFORM set_config('sansar.tenant_id', NEW.tenant_id::text, true);
    SELECT setting.value #>> '{}'
      INTO locked_value
      FROM public.tenancy_tenantsetting AS setting
     WHERE setting.tenant_id = NEW.tenant_id
       AND setting.key = 'finance-fiscal-year-locked-until'
       AND NOT setting.is_void;
    PERFORM set_config('sansar.tenant_id', coalesce(previous_tenant, ''), true);
    IF locked_value IS NOT NULL THEN
        locked_until := locked_value::date;
        IF NEW.date <= locked_until THEN
            RAISE EXCEPTION 'This fiscal date is locked'
                USING ERRCODE = '23514', CONSTRAINT = 'finance_fiscal_lock';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER finance_fiscal_lock
BEFORE INSERT ON public.finance_journalentry
FOR EACH ROW EXECUTE FUNCTION finance_enforce_fiscal_lock();
"""

UNINSTALL = """
DROP TRIGGER finance_fiscal_lock ON public.finance_journalentry;
DROP FUNCTION finance_enforce_fiscal_lock();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0003_emiplan_emiinstallment_gatewaywebhookdelivery_and_more"),
        ("tenancy", "0002_row_security"),
    ]

    operations = [migrations.RunSQL(FISCAL_LOCK, UNINSTALL)]
