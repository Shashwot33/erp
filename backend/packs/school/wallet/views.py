from uuid import UUID

from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.wallet.models import WalletTransaction
from packs.school.wallet.services import cash_topup


class TopupInput(InputSerializer):
    tokens = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    idempotency_key = serializers.UUIDField()


class TopupOutput(serializers.ModelSerializer[WalletTransaction]):
    tokens = serializers.CharField()
    cash_paisa = serializers.CharField()
    balance_after_tokens = serializers.CharField()

    class Meta:
        model = WalletTransaction
        fields = ("id", "tokens", "cash_paisa", "balance_after_tokens", "created_at")


class CashTopup(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.wallet.cash_topup"

    @extend_schema(request=TopupInput, responses={200: TopupOutput})
    def post(self, request: Request, student_id: UUID) -> Response:
        row = cash_topup(student_id, **data_for(TopupInput, request))
        return Response(TopupOutput(row).data)
