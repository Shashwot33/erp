from django.apps import AppConfig


class WalletConfig(AppConfig):
    name = "packs.school.wallet"
    label = "school_wallet"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("school.wallet.cash_topup", default_roles=("owner", "accountant"))
        register_permissions("school.wallet.card_manage", default_roles=("owner", "admin"))
