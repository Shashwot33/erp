from django.apps import AppConfig


class StudentsConfig(AppConfig):
    name = "packs.school.students"
    label = "school_students"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("school.students.print_id", default_roles=("owner", "admin"))
        register_permissions(
            "school.analytics.student",
            default_roles=("owner", "admin", "principal", "coordinator", "teacher"),
        )
