from django.apps import AppConfig


class PilotConfig(AppConfig):
    name = "packs.school.pilot"
    label = "school_pilot"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("pilot.onboard", default_roles=("super_admin",))
        register_permissions("pilot.import", default_roles=("owner", "principal"))
