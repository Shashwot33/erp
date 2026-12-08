from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps


def enable(table: str, *, append_only: bool = False) -> migrations.RunPython:
    def apply(apps: StateApps, editor: BaseDatabaseSchemaEditor) -> None:
        quoted = editor.quote_name(table)
        match = "tenant_id = nullif(current_setting('sansar.tenant_id', true), '')::uuid"
        editor.execute(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY")
        editor.execute(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY")
        editor.execute(f"CREATE POLICY tenant_read ON {quoted} FOR SELECT USING ({match})")
        editor.execute(f"CREATE POLICY tenant_insert ON {quoted} FOR INSERT WITH CHECK ({match})")
        if not append_only:
            editor.execute(
                f"CREATE POLICY tenant_update ON {quoted} FOR UPDATE "
                f"USING ({match}) WITH CHECK ({match})"
            )

    def reverse(apps: StateApps, editor: BaseDatabaseSchemaEditor) -> None:
        quoted = editor.quote_name(table)
        for policy in ("tenant_read", "tenant_insert", "tenant_update"):
            editor.execute(f"DROP POLICY IF EXISTS {policy} ON {quoted}")
        editor.execute(f"ALTER TABLE {quoted} NO FORCE ROW LEVEL SECURITY")
        editor.execute(f"ALTER TABLE {quoted} DISABLE ROW LEVEL SECURITY")

    return migrations.RunPython(apply, reverse)
