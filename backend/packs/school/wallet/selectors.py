from django.db.models import QuerySet
from kernel.tenancy.models import FeatureFlag

from packs.school.students.models import StudentProfile
from packs.school.wallet.models import Wallet, WalletTransaction


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="wallet", enabled=True, is_void=False).exists()


def wallet_for(student: StudentProfile) -> Wallet | None:
    return Wallet.objects.filter(student=student, is_void=False).first()


def recent_topups(wallet: Wallet) -> QuerySet[WalletTransaction]:
    return WalletTransaction.objects.filter(
        wallet=wallet, kind=WalletTransaction.Kind.CASH
    ).order_by("-created_at", "-pk")[:50]
