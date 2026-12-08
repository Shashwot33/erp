from importlib import import_module

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "kernel.accounts"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("users.read", "users.write", "roles.read", "roles.write")
        import_module("kernel.accounts.schema")
