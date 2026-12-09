from django.apps import AppConfig


class ShopConfig(AppConfig):
    name = "packs.school.shop"
    label = "school_shop"

    def ready(self) -> None:
        from kernel.rbac.registry import register_permissions

        register_permissions("school.shop.read", default_roles=("owner", "admin", "canteen_vendor"))
        register_permissions("school.shop.manage", default_roles=("owner", "admin"))
        register_permissions(
            "school.shop.checkout", default_roles=("owner", "admin", "canteen_vendor")
        )
