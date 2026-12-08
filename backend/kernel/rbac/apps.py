from django.apps import AppConfig


class RbacConfig(AppConfig):
    name = "kernel.rbac"

    def ready(self) -> None:
        from kernel.rbac.registry import owns_class, register_policy

        register_policy("owns_class", owns_class)
