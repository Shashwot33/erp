from django.apps import AppConfig


class WorkflowConfig(AppConfig):
    name = "shared.workflow"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("workflow.configure", default_roles=("owner",))
