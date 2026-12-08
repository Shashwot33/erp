from typing import Any

from django.core.management.base import BaseCommand, CommandError

from kernel.rbac.services import seed_default_roles
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant


class Command(BaseCommand):
    help = "Seed default roles for an existing tenant."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("tenant")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            tenant = Tenant.objects.get(slug=options["tenant"])
        except Tenant.DoesNotExist as exc:
            raise CommandError("Unknown tenant.") from exc
        with tenant_scope(tenant.pk):
            seed_default_roles()
