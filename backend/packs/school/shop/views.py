from typing import cast
from uuid import UUID

from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.shop.models import Product, Shop
from packs.school.shop.selectors import enabled, products_for, shops_for
from packs.school.shop.services import add_product, checkout, open_shop


class ShopInput(InputSerializer):
    code = serializers.SlugField(max_length=50)
    name = serializers.CharField(max_length=150)
    vendor_id = serializers.UUIDField(default=None, allow_null=True)


class ShopOutput(serializers.ModelSerializer[Shop]):
    class Meta:
        model = Shop
        fields = ("id", "code", "name")


class ProductInput(InputSerializer):
    name = serializers.CharField(max_length=150)
    barcode = serializers.CharField(max_length=80)
    category = serializers.CharField(default="", allow_blank=True, max_length=100)
    price_paisa = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    stock = serializers.IntegerField(default=0, min_value=0, max_value=2**31 - 1)


class ProductOutput(serializers.ModelSerializer[Product]):
    price_paisa = serializers.CharField()

    class Meta:
        model = Product
        fields = ("id", "name", "barcode", "category", "price_paisa", "stock")


class ProductFilter(InputSerializer):
    barcode = serializers.CharField(default="", allow_blank=True, max_length=80)


class ShopRead(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.shop.read"

    @extend_schema(responses=ShopOutput(many=True))
    def get(self, request: Request) -> Response:
        rows = shops_for(cast(User, request.user)) if enabled() else Shop.objects.none()
        return Response(ShopOutput(rows, many=True).data)


class ProductRead(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.shop.read"

    @extend_schema(parameters=[ProductFilter], responses=ProductOutput(many=True))
    def get(self, request: Request, shop_id: UUID) -> Response:
        if not enabled():
            raise NotFound()
        shop = shops_for(cast(User, request.user)).get(pk=shop_id)
        filters = ProductFilter(data=request.query_params)
        filters.is_valid(raise_exception=True)
        rows = products_for(shop, filters.validated_data["barcode"])
        return Response(ProductOutput(rows[:100], many=True).data)


class ShopCreate(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.shop.manage"

    @extend_schema(request=ShopInput, responses={201: ShopOutput})
    def post(self, request: Request) -> Response:
        if not enabled():
            raise NotFound()
        row = open_shop(**data_for(ShopInput, request))
        return Response(ShopOutput(row).data, status=201)


class ProductCreate(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.shop.manage"

    @extend_schema(request=ProductInput, responses={201: ProductOutput})
    def post(self, request: Request, shop_id: UUID) -> Response:
        if not enabled():
            raise NotFound()
        row = add_product(shop_id, **data_for(ProductInput, request))
        return Response(ProductOutput(row).data, status=201)


class CheckoutLine(InputSerializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=999)


class PosCheckoutInput(InputSerializer):
    card_id = serializers.UUIDField()
    idempotency_key = serializers.UUIDField()
    items = CheckoutLine(many=True, allow_empty=False)


class PosCheckoutOutput(InputSerializer):
    id = serializers.UUIDField()
    total_paisa = serializers.CharField()
    balance_tokens = serializers.CharField()
    credit_paisa = serializers.CharField()


class Checkout(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.shop.checkout"

    @extend_schema(request=PosCheckoutInput, responses={200: PosCheckoutOutput})
    def post(self, request: Request, shop_id: UUID) -> Response:
        if not enabled():
            raise NotFound()
        purchase = checkout(
            cast(User, request.user), shop_id, **data_for(PosCheckoutInput, request)
        )
        return Response(
            {
                "id": purchase.pk,
                "total_paisa": str(purchase.total_paisa),
                "balance_tokens": str(purchase.wallet_transaction.balance_after_tokens),
                "credit_paisa": str(purchase.wallet_transaction.credit_paisa),
            }
        )
