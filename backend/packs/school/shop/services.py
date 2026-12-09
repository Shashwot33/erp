from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership
from shared.finance.services import checked_paisa

from packs.school.shop.models import Product, Shop


@transaction.atomic
def open_shop(code: str, name: str, vendor_id: UUID | None) -> Shop:
    if vendor_id is not None:
        Membership.objects.get(pk=vendor_id, is_void=False, user__is_active=True)
    try:
        with transaction.atomic():
            return Shop.objects.create(code=code, name=name, vendor_id=vendor_id)
    except IntegrityError as exc:
        raise ValidationError(_("This shop code already exists.")) from exc


@transaction.atomic
def add_product(
    shop_id: UUID, *, name: str, barcode: str, category: str, price_paisa: int, stock: int
) -> Product:
    checked_paisa(price_paisa, positive=True)
    shop = Shop.objects.select_for_update().get(pk=shop_id, is_void=False)
    if Product.objects.filter(shop=shop, barcode=barcode).exists():
        raise ValidationError(_("This barcode already exists in the shop."))
    return Product.objects.create(
        shop=shop,
        name=name,
        barcode=barcode,
        category=category,
        price_paisa=price_paisa,
        stock=stock,
    )
