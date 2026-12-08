from django.apps import AppConfig


class FilesConfig(AppConfig):
    name = "kernel.files"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("files.read", "files.upload", default_roles=("owner", "admin"))
        register_permissions("files.upload", default_roles=("teacher",))
