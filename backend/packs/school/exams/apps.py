from django.apps import AppConfig


class ExamsConfig(AppConfig):
    name = "packs.school.exams"
    label = "school_exams"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions(
            "school.questions.draft",
            default_roles=("owner", "admin", "principal", "coordinator", "teacher"),
        )
        register_permissions(
            "school.questions.review", default_roles=("owner", "admin", "principal", "coordinator")
        )
