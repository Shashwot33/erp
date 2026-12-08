from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from packs.school.pilot.demo import seed_demo_school


class Command(BaseCommand):
    help = "Create a synthetic school for local role switching."

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            tenant = seed_demo_school()
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc
        self.stdout.write(self.style.SUCCESS(f"Demo school ready: {tenant.slug}"))
