from django.apps import AppConfig


class IdentityConfig(AppConfig):
    name = "packs.school.identity"
    label = "school_identity"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        from packs.school.identity import signals  # noqa: F401

        register_permissions(
            "school.identity.manage", default_roles=("owner", "admin", "principal")
        )
        register_permissions("school.workspace.preview", default_roles=("owner", "admin"))
