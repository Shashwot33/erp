import json
from hashlib import sha256
from typing import TypedDict
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from shared.finance.services import checked_paisa

from packs.school.shop.models import Product, Purchase, PurchaseLine, Shop
from packs.school.shop.selectors import shops_for
from packs.school.wallet.services import policy as wallet_policy
from packs.school.wallet.services import spend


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


class CheckoutItem(TypedDict):
    product_id: UUID
    quantity: int


@transaction.atomic
def checkout(
    actor: User,
    shop_id: UUID,
    card_id: UUID,
    idempotency_key: UUID,
    items: list[CheckoutItem],
) -> Purchase:
    if not 1 <= len(items) <= 50:
        raise ValidationError(_("Choose between one and 50 products."))
    shop = shops_for(actor).select_for_update(of=("self",)).get(pk=shop_id)
    quantities: dict[UUID, int] = {}
    for item in items:
        product_id = item["product_id"]
        if product_id in quantities:
            raise ValidationError(_("List each product once."))
        quantities[product_id] = item["quantity"]
    if not quantities or any(quantity < 1 for quantity in quantities.values()):
        raise ValidationError(_("Choose products and quantities."))
    packed = [str(card_id), [(str(key), quantities[key]) for key in sorted(quantities)]]
    digest = sha256(json.dumps(packed).encode()).hexdigest()
    replay = Purchase.objects.filter(shop=shop, idempotency_key=idempotency_key).first()
    if replay is not None:
        if replay.request_digest != digest:
            raise ValidationError(_("That request key was already used for a different purchase."))
        return replay
    products = list(
        Product.objects.select_for_update()
        .filter(shop=shop, id__in=quantities, is_void=False)
        .order_by("pk")
    )
    if len(products) != len(quantities):
        raise ValidationError(_("Choose products from this shop."))
    if any(product.stock < quantities[product.pk] for product in products):
        raise ValidationError(_("There is insufficient stock."))
    total = checked_paisa(
        sum(product.price_paisa * quantities[product.pk] for product in products), positive=True
    )
    accounts = wallet_policy().get("shop_income_accounts")
    if not isinstance(accounts, dict):
        raise ValidationError(_("Configure the shop income account first."))
    income = accounts.get(shop.code)
    if not isinstance(income, str) or not income:
        raise ValidationError(_("Configure the shop income account first."))
    debit = spend(card_id, total, income, idempotency_key)
    purchase = Purchase.objects.create(
        shop=shop,
        wallet_transaction=debit,
        idempotency_key=idempotency_key,
        request_digest=digest,
        total_paisa=total,
    )
    prepaid_remaining = total - debit.credit_paisa
    for product in products:
        quantity = quantities[product.pk]
        line_total = quantity * product.price_paisa
        prepaid = min(prepaid_remaining, line_total)
        prepaid_remaining -= prepaid
        PurchaseLine.objects.create(
            purchase=purchase,
            product=product,
            item_name=product.name,
            quantity=quantity,
            unit_price_paisa=product.price_paisa,
            credit_paisa=line_total - prepaid,
        )
        product.stock -= quantity
        product.save()
    return purchase
