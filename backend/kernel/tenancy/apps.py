from django.apps import AppConfig


class TenancyConfig(AppConfig):
    name = "kernel.tenancy"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("tenant.configure", default_roles=("owner", "admin", "principal"))
