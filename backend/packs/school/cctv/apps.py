from django.apps import AppConfig


class CctvConfig(AppConfig):
    name = "packs.school.cctv"
    label = "school_cctv"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions(
            "school.cctv.read", default_roles=("owner", "admin", "principal", "gate_operator")
        )
        register_permissions("school.cctv.manage", default_roles=("owner", "admin"))
