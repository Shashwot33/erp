from django.db.models import QuerySet
from kernel.accounts.models import User
from kernel.rbac.services import has_permission
from kernel.tenancy.models import FeatureFlag

from packs.school.shop.models import Product, Shop


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="school-pos", enabled=True, is_void=False).exists()


def shops_for(user: User) -> QuerySet[Shop]:
    rows = Shop.objects.filter(is_void=False)
    if not has_permission(user, "school.shop.manage"):
        rows = rows.filter(vendor__user=user, vendor__is_void=False)
    return rows.order_by("name", "pk")


def products_for(shop: Shop, barcode: str) -> QuerySet[Product]:
    rows = Product.objects.filter(shop=shop, is_void=False)
    if barcode:
        rows = rows.filter(barcode=barcode)
    return rows.order_by("name", "pk")
