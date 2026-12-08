from django.apps import AppConfig


class PeopleConfig(AppConfig):
    name = "kernel.people"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("people.read", "people.write", default_roles=("owner", "admin"))
