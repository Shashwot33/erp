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
from packs.school.wallet.selectors import (
    approved_credit_guardian,
    approved_credit_limit,
    credit_limits_enabled,
    daily_limit,
    spending_limits_enabled,
)
from packs.school.wallet.services import (
    block_card,
    cash_topup,
    issue_card,
    update_credit_limit,
    update_daily_limit,
)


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


class CreditLimitOutput(DailyLimitOutput):
    school_ceiling_tokens = serializers.CharField()


class WalletLimitView(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.wallet.card_manage"
    guardian = False
    credit = False

    def wallet(self, request: Request, student_id: UUID) -> tuple[Wallet, UUID | None]:
        enabled = credit_limits_enabled() if self.credit else spending_limits_enabled()
        if not enabled:
            raise Http404
        guardian_id = None
        if self.guardian:
            guardians = primary_guardians(cast(User, request.user), student_id)
            if request.method == "POST":
                guardians = guardians.select_for_update(of=("self",))
            guardian_id = guardians.values_list("pk", flat=True).first()
            if guardian_id is None:
                raise PermissionDenied()
        wallet = Wallet.objects.get(
            student_id=student_id, student__is_void=False, student__status="active", is_void=False
        )
        return wallet, guardian_id

    @transaction.atomic
    def save_limit(self, request: Request, student_id: UUID) -> Wallet:
        wallet, guardian_id = self.wallet(request, student_id)
        value = data_for(DailyLimitInput, request)["limit_tokens"]
        if self.credit:
            return update_credit_limit(wallet.pk, value or 0, guardian_id=guardian_id)
        return update_daily_limit(wallet.pk, value, guardian=self.guardian)


class WalletDailyLimit(WalletLimitView):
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
        wallet, _guardian_id = self.wallet(request, student_id)
        record("read_sensitive", "school_wallet.spending_limit", wallet.pk)
        return self.limit_response(wallet)

    @extend_schema(request=DailyLimitInput, responses=DailyLimitOutput)
    def post(self, request: Request, student_id: UUID) -> Response:
        return self.limit_response(self.save_limit(request, student_id))


class GuardianWalletDailyLimit(WalletDailyLimit):
    permission_code = "school.portal.read"
    guardian = True


class WalletCreditLimit(WalletLimitView):
    credit = True

    def limit_response(self, wallet: Wallet) -> Response:
        own_limit = wallet.school_credit_limit_tokens
        if self.guardian:
            own_limit = (
                wallet.guardian_credit_limit_tokens if approved_credit_guardian(wallet) else 0
            )
        return Response(
            CreditLimitOutput(
                {
                    "limit_tokens": own_limit,
                    "effective_limit_tokens": approved_credit_limit(wallet),
                    "school_ceiling_tokens": wallet.school_credit_limit_tokens,
                }
            ).data
        )

    @extend_schema(responses=CreditLimitOutput)
    def get(self, request: Request, student_id: UUID) -> Response:
        wallet, _guardian_id = self.wallet(request, student_id)
        record("read_sensitive", "school_wallet.credit_approval", wallet.pk)
        return self.limit_response(wallet)

    @extend_schema(request=DailyLimitInput, responses=CreditLimitOutput)
    def post(self, request: Request, student_id: UUID) -> Response:
        return self.limit_response(self.save_limit(request, student_id))


class GuardianWalletCreditLimit(WalletCreditLimit):
    permission_code = "school.portal.read"
    guardian = True
