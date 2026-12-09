from django.apps import AppConfig


class TransportConfig(AppConfig):
    name = "packs.school.transport"
    label = "school_transport"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("school.transport.manage", default_roles=("owner", "admin"))
        register_permissions("school.transport.report", default_roles=("owner", "admin"))
