from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


class Command(BaseCommand):
    help = "Provision the local/Postgres CI runtime role."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError(
                "Provision this role through your production database administrator."
            )
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(27673904)")
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = 'sansar_runtime'")
            if cursor.fetchone() is None:
                cursor.execute(
                    "CREATE ROLE sansar_runtime NOLOGIN NOSUPERUSER NOBYPASSRLS "
                    "NOCREATEDB NOCREATEROLE"
                )
            cursor.execute("GRANT USAGE ON SCHEMA public TO sansar_runtime")
            cursor.execute(
                "GRANT SELECT, INSERT, UPDATE, DELETE "
                "ON ALL TABLES IN SCHEMA public TO sansar_runtime"
            )
            cursor.execute(
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sansar_runtime"
            )
            cursor.execute("REVOKE UPDATE, DELETE ON audit_auditevent FROM sansar_runtime")
