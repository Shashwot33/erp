from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION audit_prevent_event_mutation() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Audit events are append-only'
                    USING ERRCODE = '23514', CONSTRAINT = 'audit_events_immutable';
            END;
            $$;
            CREATE TRIGGER audit_events_immutable
            BEFORE UPDATE OR DELETE ON audit_auditevent
            FOR EACH ROW EXECUTE FUNCTION audit_prevent_event_mutation();
            """,
            """
            DROP TRIGGER audit_events_immutable ON audit_auditevent;
            DROP FUNCTION audit_prevent_event_mutation();
            """,
        )
    ]
