from django.apps import AppConfig


class NotifyConfig(AppConfig):
    name = "shared.notify"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("notify.send", default_roles=("owner", "admin"))
        register_permissions("notify.send", default_roles=("principal", "coordinator"))
        register_permissions("notify.credit", default_roles=("owner",))
