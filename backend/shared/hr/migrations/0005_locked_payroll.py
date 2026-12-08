from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("hr", "0004_employee_bank_details_leavetype_unpaid_and_more")]

    operations = [
        migrations.RunSQL(
            """
            ALTER TABLE hr_payslip NO FORCE ROW LEVEL SECURITY;
            UPDATE hr_payslip SET status = 'locked', locked_at = updated_at
             WHERE journal_entry_id IS NOT NULL;
            ALTER TABLE hr_payslip FORCE ROW LEVEL SECURITY;

            CREATE FUNCTION hr_prevent_locked_payslip_mutation() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                IF OLD.status = 'locked' THEN
                    RAISE EXCEPTION 'A locked payslip cannot be changed'
                        USING ERRCODE = '23514', CONSTRAINT = 'hr_locked_payslip_immutable';
                END IF;
                IF TG_OP = 'DELETE' THEN
                    RETURN OLD;
                END IF;
                RETURN NEW;
            END;
            $$;
            CREATE TRIGGER hr_locked_payslip_immutable
            BEFORE UPDATE OR DELETE ON hr_payslip
            FOR EACH ROW EXECUTE FUNCTION hr_prevent_locked_payslip_mutation();
            """,
            """
            DROP TRIGGER hr_locked_payslip_immutable ON hr_payslip;
            DROP FUNCTION hr_prevent_locked_payslip_mutation();
            """,
        ),
    ]
