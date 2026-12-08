from typing import Any

from config.backup import backup_database
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create a private PostgreSQL custom-format backup."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(str(backup_database()))
