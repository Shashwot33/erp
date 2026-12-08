from typing import Any

from django.core.management.base import BaseCommand

from config.backup import backup_database


class Command(BaseCommand):
    help = "Create a private PostgreSQL custom-format backup."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(str(backup_database()))
