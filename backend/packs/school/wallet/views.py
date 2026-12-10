from typing import cast
from uuid import UUID

from django.db import transaction
from django.http import Http404
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.gate.selectors import primary_guardians
from packs.school.wallet.models import Wallet, WalletTransaction
from packs.school.wallet.selectors import daily_limit, spending_limits_enabled
from packs.school.wallet.services import block_card, cash_topup, issue_card, update_daily_limit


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


class CardOutput(InputSerializer):
    id = serializers.UUIDField()


class IssueCard(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.wallet.card_manage"

    @extend_schema(request=None, responses={200: CardOutput})
    def post(self, request: Request, student_id: UUID) -> Response:
        card = issue_card(student_id)
        record("read_sensitive", "school_wallet.card", card.pk)
        return Response({"id": card.pk})


class BlockCard(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.wallet.card_manage"

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, student_id: UUID, card_id: UUID) -> Response:
        block_card(student_id, card_id)
        return Response(status=204)


class DailyLimitInput(InputSerializer):
    limit_tokens = serializers.IntegerField(min_value=0, max_value=2**63 - 1, allow_null=True)


class DailyLimitOutput(InputSerializer):
    limit_tokens = serializers.CharField(allow_null=True)
    effective_limit_tokens = serializers.CharField(allow_null=True)


class WalletDailyLimit(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.wallet.card_manage"
    guardian = False

    def wallet(self, request: Request, student_id: UUID) -> Wallet:
        if not spending_limits_enabled():
            raise Http404
        if self.guardian:
            guardians = primary_guardians(cast(User, request.user), student_id)
            if request.method == "POST":
                guardians = guardians.select_for_update(of=("self",))
            if not guardians.exists():
                raise PermissionDenied()
        return Wallet.objects.get(
            student_id=student_id, student__is_void=False, student__status="active", is_void=False
        )

    def limit_response(self, wallet: Wallet) -> Response:
        own_limit = (
            wallet.guardian_daily_limit_tokens
            if self.guardian
            else wallet.school_daily_limit_tokens
        )
        return Response(
            DailyLimitOutput(
                {
                    "limit_tokens": own_limit,
                    "effective_limit_tokens": daily_limit(wallet),
                }
            ).data
        )

    @extend_schema(responses=DailyLimitOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        wallet = self.wallet(request, student_id)
        record("read_sensitive", "school_wallet.spending_limit", wallet.pk)
        return self.limit_response(wallet)

    @extend_schema(request=DailyLimitInput, responses=DailyLimitOutput)
    @transaction.atomic
    def post(self, request: Request, student_id: UUID) -> Response:
        wallet = self.wallet(request, student_id)
        value = data_for(DailyLimitInput, request)["limit_tokens"]
        return self.limit_response(update_daily_limit(wallet.pk, value, guardian=self.guardian))


class GuardianWalletDailyLimit(WalletDailyLimit):
    permission_code = "school.portal.read"
    guardian = True
