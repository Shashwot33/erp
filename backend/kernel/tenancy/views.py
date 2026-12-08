from decimal import Decimal
from typing import Any, cast

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from kernel.accounts.serializers import InputSerializer
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from kernel.tenancy.models import Tenant
from kernel.tenancy.services import current_tenant, update_tenant_profile


class TenantProfileInput(InputSerializer):
    pan_vat_no = serializers.CharField(max_length=30, allow_blank=True)
    address = serializers.CharField(max_length=1000, allow_blank=True)
    logo_id = serializers.UUIDField(allow_null=True)
    campus_wifi_ips = serializers.ListField(
        child=serializers.CharField(max_length=64), max_length=50
    )
    campus_lat = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal("-90"),
        max_value=Decimal("90"),
        allow_null=True,
    )
    campus_lng = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal("-180"),
        max_value=Decimal("180"),
        allow_null=True,
    )
    geofence_radius_m = serializers.IntegerField(min_value=1, max_value=100000)


class TenantProfileOutput(serializers.ModelSerializer[Tenant]):
    class Meta:
        model = Tenant
        fields = (
            "id",
            "name",
            "slug",
            "pan_vat_no",
            "address",
            "logo_id",
            "campus_wifi_ips",
            "campus_lat",
            "campus_lng",
            "geofence_radius_m",
        )


class TenantProfile(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "tenant.configure"

    @extend_schema(responses=TenantProfileOutput)
    def get(self, request: Request) -> Response:
        tenant = current_tenant()
        record("read_sensitive", "tenancy.tenant", tenant.pk)
        return Response(TenantProfileOutput(tenant).data)

    @extend_schema(request=TenantProfileInput, responses=TenantProfileOutput)
    def patch(self, request: Request) -> Response:
        payload = TenantProfileInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        tenant = update_tenant_profile(cast(dict[str, Any], payload.validated_data))
        return Response(TenantProfileOutput(tenant).data)
