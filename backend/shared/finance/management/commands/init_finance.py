from datetime import date
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant, TenantSetting

from shared.finance.models import Account, FiscalYear, PaymentMethod
from shared.finance.services import create_fiscal_year


class Command(BaseCommand):
    help = "Create starter ledger control accounts and record an explicitly chosen fiscal period."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("tenant")
        parser.add_argument("period")
        parser.add_argument("start", type=date.fromisoformat)
        parser.add_argument("end", type=date.fromisoformat)

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        tenant = Tenant.objects.get(slug=options["tenant"])
        with tenant_scope(tenant.pk):
            for code, name, kind, setting in (
                ("receivable", "Accounts receivable", Account.Kind.ASSET, "finance-receivable"),
                ("advances", "Customer advances", Account.Kind.LIABILITY, "finance-advances"),
                ("cash", "Cash on hand", Account.Kind.ASSET, None),
                ("fees-income", "Fees income", Account.Kind.INCOME, None),
            ):
                account, _created = Account.objects.get_or_create(
                    code=code, defaults={"name": name, "kind": kind}
                )
                if setting:
                    TenantSetting.objects.get_or_create(key=setting, defaults={"value": code})
                if code == "cash":
                    PaymentMethod.objects.get_or_create(
                        kind=PaymentMethod.Kind.CASH,
                        defaults={"label": "Cash", "asset_account": account},
                    )
            year = FiscalYear.objects.filter(code=options["period"]).first()
            if year is None:
                create_fiscal_year(options["period"], options["start"], options["end"])
            elif (year.starts_on, year.ends_on) != (options["start"], options["end"]):
                raise ValueError("The fiscal code already exists with different dates.")
