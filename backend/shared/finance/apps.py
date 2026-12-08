from django.apps import AppConfig


class FinanceConfig(AppConfig):
    name = "shared.finance"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("finance.configure", "finance.reverse", default_roles=("owner",))
        register_permissions("finance.read", default_roles=("principal",))
        register_permissions(
            "finance.read", "finance.write", default_roles=("owner", "admin", "accountant")
        )
