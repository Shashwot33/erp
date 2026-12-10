from dataclasses import dataclass
from datetime import date

from django.db.models import QuerySet, Sum
from kernel.accounts.models import Membership
from kernel.tenancy.models import FeatureFlag
from shared.finance.selectors import total_allocated_to

from packs.school.students.models import GuardianLink, StudentProfile
from packs.school.wallet.models import Wallet, WalletCreditBill, WalletTransaction


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="wallet", enabled=True, is_void=False).exists()


def spending_limits_enabled() -> bool:
    return (
        enabled()
        and FeatureFlag.objects.filter(
            code="school-wallet-spending-limits", enabled=True, is_void=False
        ).exists()
    )


def credit_limits_enabled() -> bool:
    return (
        enabled()
        and FeatureFlag.objects.filter(
            code="school-wallet-credit-approval", enabled=True, is_void=False
        ).exists()
    )


def credit_guardians(wallet: Wallet) -> QuerySet[GuardianLink]:
    active_users = Membership.objects.filter(is_void=False, user__is_active=True).values("user_id")
    return GuardianLink.objects.filter(
        student_id=wallet.student_id,
        is_primary=True,
        account_id__in=active_users,
        is_void=False,
        account__is_active=True,
        relation__is_void=False,
        relation__person__is_void=False,
    )


def approved_credit_guardian(wallet: Wallet) -> bool:
    return (
        wallet.credit_approval_guardian_id is not None
        and credit_guardians(wallet).filter(pk=wallet.credit_approval_guardian_id).exists()
    )


def approved_credit_limit(wallet: Wallet) -> int:
    if not credit_limits_enabled() or not approved_credit_guardian(wallet):
        return 0
    return min(wallet.school_credit_limit_tokens, wallet.guardian_credit_limit_tokens)


def credit_checkout_enabled() -> bool:
    return FeatureFlag.objects.filter(
        code="school-wallet-credit-checkout", enabled=True, is_void=False
    ).exists()


@dataclass(frozen=True)
class OutstandingCredit:
    paisa: int
    tokens: int


def outstanding_credit(wallet: Wallet) -> OutstandingCredit:
    credit = (
        wallet.transactions.filter(credit_paisa__gt=0).aggregate(total=Sum("credit_paisa"))["total"]
        or 0
    )
    invoice_ids = WalletCreditBill.objects.filter(wallet=wallet, is_void=False).values_list(
        "invoice_id", flat=True
    )
    remaining = max(0, credit - total_allocated_to(invoice_ids))
    return OutstandingCredit(
        remaining, (remaining + wallet.paisa_per_token - 1) // wallet.paisa_per_token
    )


def wallet_credit_bills() -> QuerySet[WalletCreditBill]:
    return (
        WalletCreditBill.objects.filter(is_void=False, invoice__is_void=False)
        .select_related("invoice", "wallet__student__person")
        .order_by("-invoice__issued_on", "pk")
    )


def daily_limit(wallet: Wallet) -> int | None:
    configured = (
        value
        for value in (wallet.school_daily_limit_tokens, wallet.guardian_daily_limit_tokens)
        if value is not None
    )
    return min(configured, default=None)


def spent_on(wallet: Wallet, day: date) -> int:
    return (
        WalletTransaction.objects.filter(
            wallet=wallet, kind=WalletTransaction.Kind.PURCHASE, journal__date=day
        ).aggregate(total=Sum("tokens"))["total"]
        or 0
    )


def wallet_for(student: StudentProfile) -> Wallet | None:
    return Wallet.objects.filter(student=student, is_void=False).first()


def recent_topups(wallet: Wallet) -> QuerySet[WalletTransaction]:
    return WalletTransaction.objects.filter(
        wallet=wallet, kind=WalletTransaction.Kind.CASH
    ).order_by("-created_at", "-pk")[:50]
