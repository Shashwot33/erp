from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.tenancy.models import TenantSetting
from shared.finance.models import Account
from shared.finance.services import Posting, checked_paisa, post_journal

from packs.school.students.models import StudentProfile
from packs.school.wallet.models import Wallet, WalletTransaction
from packs.school.wallet.selectors import enabled

SETTINGS_KEY = "school-wallet"


def policy() -> dict[str, object]:
    settings = TenantSetting.objects.filter(key=SETTINGS_KEY, is_void=False).first()
    if settings is None or not isinstance(settings.value, dict):
        raise ValidationError(_("Configure the wallet cash and liability accounts first."))
    return settings.value


def account_code(settings: dict[str, object], field: str) -> str:
    value = settings.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(_("Configure the wallet cash and liability accounts first."))
    return value


@transaction.atomic
def cash_topup(student_id: UUID, tokens: int, idempotency_key: UUID) -> WalletTransaction:
    student = StudentProfile.objects.select_for_update().get(pk=student_id, is_void=False)
    wallet = Wallet.objects.select_for_update().filter(student=student).first()
    if wallet is not None:
        previous = WalletTransaction.objects.filter(
            wallet=wallet, idempotency_key=idempotency_key
        ).first()
        if previous is not None:
            if previous.tokens != tokens:
                raise ValidationError(
                    _("That request key was already used for a different amount.")
                )
            return previous
        if wallet.is_void:
            raise ValidationError(_("This wallet is closed."))
    if not enabled():
        raise ValidationError(_("The wallet is disabled for this school."))
    checked_paisa(tokens, positive=True)
    settings = policy()
    if wallet is None:
        rate = settings.get("paisa_per_token", 100)
        if type(rate) is not int:
            raise ValidationError(_("Enter the wallet token rate in whole paisa."))
        wallet = Wallet.objects.create(
            student=student, paisa_per_token=checked_paisa(rate, positive=True)
        )
    amount = checked_paisa(tokens * wallet.paisa_per_token, positive=True)
    cash = Account.objects.get(
        code=account_code(settings, "cash_account"), kind=Account.Kind.ASSET, is_void=False
    )
    liability = Account.objects.get(
        code=account_code(settings, "liability_account"), kind=Account.Kind.LIABILITY, is_void=False
    )
    after = checked_paisa(wallet.balance_tokens + tokens, positive=True)
    key = uuid4()
    journal = post_journal(
        [Posting(cash.pk, debit=amount), Posting(liability.pk, credit=amount)],
        source="school-wallet-cash",
        reference=key,
        day=timezone.localdate(),
    )
    row = WalletTransaction.objects.create(
        id=key,
        wallet=wallet,
        tokens=tokens,
        cash_paisa=amount,
        balance_after_tokens=after,
        idempotency_key=idempotency_key,
        journal=journal,
    )
    wallet.balance_tokens = after
    wallet.save()
    return row
