from importlib import import_module

from django.apps import AppConfig


class AuditConfig(AppConfig):
    name = "kernel.audit"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("audit.read")
        import_module("kernel.audit.signals")
