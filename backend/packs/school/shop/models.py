from django.db import models
from kernel.accounts.models import Membership
from kernel.tenancy.models import BaseModel

from packs.school.wallet.models import WalletTransaction


class Shop(BaseModel):
    code = models.SlugField(max_length=50)
    name = models.CharField(max_length=150)
    vendor = models.ForeignKey(Membership, null=True, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="school_shop_code_unique")
        ]


class Product(BaseModel):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    barcode = models.CharField(max_length=80)
    category = models.CharField(max_length=100, blank=True)
    price_paisa = models.PositiveBigIntegerField()
    stock = models.PositiveIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["shop", "barcode"], name="school_shop_barcode_unique"),
            models.CheckConstraint(
                condition=models.Q(price_paisa__gt=0), name="school_shop_product_positive_price"
            ),
        ]


class Purchase(BaseModel):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT)
    wallet_transaction = models.OneToOneField(WalletTransaction, on_delete=models.PROTECT)
    idempotency_key = models.UUIDField()
    request_digest = models.CharField(max_length=64)
    total_paisa = models.PositiveBigIntegerField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "idempotency_key"], name="school_shop_purchase_replay"
            )
        ]


class PurchaseLine(BaseModel):
    purchase = models.ForeignKey(Purchase, on_delete=models.PROTECT, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    item_name = models.CharField(max_length=150)
    quantity = models.PositiveIntegerField()
    unit_price_paisa = models.PositiveBigIntegerField()
    credit_paisa = models.PositiveBigIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0, unit_price_paisa__gt=0),
                name="school_shop_purchase_line_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    credit_paisa__lte=models.F("quantity") * models.F("unit_price_paisa")
                ),
                name="school_shop_purchase_line_credit",
            ),
        ]
