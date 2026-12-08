from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

from config.backup import restore_database


class Command(BaseCommand):
    help = "Restore a PostgreSQL archive to a dedicated empty database."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("archive", type=Path)

    def handle(self, *args: Any, **options: Any) -> None:
        restore_database(options["archive"], settings.RESTORE_DATABASE_URL)
        self.stdout.write("Database restore completed.")
