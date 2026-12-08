from getpass import getpass
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from kernel.accounts.services import create_member
from kernel.rbac.models import Role
from kernel.rbac.services import assign_role, seed_default_roles
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant


class Command(BaseCommand):
    help = "Create an initial tenant and its first owner."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("slug")
        parser.add_argument("name")
        parser.add_argument("email")
        parser.add_argument("--owner-name", default="Owner")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        slug = options["slug"].strip().lower()
        if Tenant.objects.filter(slug=slug).exists():
            raise CommandError("This tenant already exists.")
        email = options["email"].strip().lower()
        validate_email(email)
        password = getpass("Owner password: ")
        if password != getpass("Confirm password: "):
            raise CommandError("Passwords differ.")
        tenant = Tenant(name=options["name"], slug=slug)
        tenant.full_clean()
        tenant.save()
        with tenant_scope(tenant.pk):
            seed_default_roles()
            member = create_member(
                email=email,
                phone=None,
                password=password,
                display_name=options["owner_name"],
            )
            assign_role(member.pk, Role.objects.get(code="owner").pk)
        self.stdout.write(self.style.SUCCESS(f"Created tenant {tenant.slug}."))
