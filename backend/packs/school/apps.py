from django.apps import AppConfig


class SchoolConfig(AppConfig):
    name = "packs.school"

    def ready(self) -> None:
        from packs.school.permissions import register_school_permissions

        register_school_permissions()
