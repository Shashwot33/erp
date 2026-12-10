from datetime import date

from django.db.models import QuerySet, Sum
from kernel.tenancy.models import FeatureFlag

from packs.school.students.models import StudentProfile
from packs.school.wallet.models import Wallet, WalletTransaction


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="wallet", enabled=True, is_void=False).exists()


def spending_limits_enabled() -> bool:
    return (
        enabled()
        and FeatureFlag.objects.filter(
            code="school-wallet-spending-limits", enabled=True, is_void=False
        ).exists()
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
