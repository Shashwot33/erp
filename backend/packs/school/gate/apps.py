from django.apps import AppConfig


class GateConfig(AppConfig):
    name = "packs.school.gate"
    label = "school_gate"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("school.gate.scan", default_roles=("owner", "admin", "gate_operator"))
