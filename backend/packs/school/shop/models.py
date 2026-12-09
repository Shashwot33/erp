from django.db import models
from kernel.accounts.models import Membership
from kernel.tenancy.models import BaseModel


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
