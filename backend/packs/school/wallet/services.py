from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.tenancy.models import TenantSetting
from shared.finance.models import Account
from shared.finance.services import Posting, checked_paisa, post_journal

from packs.school.students.models import StudentProfile
from packs.school.wallet.models import Wallet, WalletCard, WalletTransaction
from packs.school.wallet.selectors import (
    approved_credit_limit,
    credit_checkout_enabled,
    credit_guardians,
    credit_limits_enabled,
    daily_limit,
    enabled,
    outstanding_credit,
    spending_limits_enabled,
    spent_on,
)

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
            if previous.kind != WalletTransaction.Kind.CASH or previous.tokens != tokens:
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


@transaction.atomic
def prepare_admission_card(student_id: UUID) -> None:
    if not enabled():
        return
    settings = (
        TenantSetting.objects.filter(key=SETTINGS_KEY, is_void=False)
        .values_list("value", flat=True)
        .first()
    )
    if not isinstance(settings, dict):
        return
    student = StudentProfile.objects.select_for_update().get(pk=student_id, is_void=False)
    rate = settings.get("paisa_per_token", 100)
    if type(rate) is not int:
        raise ValidationError(_("Enter the wallet token rate in whole paisa."))
    wallet, _created = Wallet.objects.get_or_create(
        student=student, defaults={"paisa_per_token": checked_paisa(rate, positive=True)}
    )
    if not wallet.is_void and not WalletCard.objects.filter(wallet=wallet).exists():
        issue_card(student_id)


@transaction.atomic
def issue_card(student_id: UUID) -> WalletCard:
    if not enabled():
        raise ValidationError(_("The wallet is disabled for this school."))
    wallet = Wallet.objects.select_for_update(of=("self",)).get(
        student_id=student_id,
        student__status=StudentProfile.Status.ACTIVE,
        student__is_void=False,
        is_void=False,
    )
    card, _created = WalletCard.objects.get_or_create(wallet=wallet, blocked=False, is_void=False)
    return card


@transaction.atomic
def block_card(student_id: UUID, card_id: UUID) -> None:
    card = WalletCard.objects.select_for_update(of=("self",)).get(
        pk=card_id, wallet__student_id=student_id, is_void=False
    )
    if not card.blocked:
        card.blocked = True
        card.save()


@transaction.atomic
def update_daily_limit(wallet_id: UUID, limit: int | None, *, guardian: bool) -> Wallet:
    wallet = Wallet.objects.select_for_update().get(pk=wallet_id, is_void=False)
    if limit is not None:
        checked_paisa(limit)
    if guardian:
        if wallet.guardian_daily_limit_tokens == limit:
            return wallet
        wallet.guardian_daily_limit_tokens = limit
    else:
        if wallet.school_daily_limit_tokens == limit:
            return wallet
        wallet.school_daily_limit_tokens = limit
    wallet.save()
    return wallet


@transaction.atomic
def update_credit_limit(wallet_id: UUID, limit: int, *, guardian_id: UUID | None = None) -> Wallet:
    if not credit_limits_enabled():
        raise ValidationError(_("Wallet credit approval is disabled for this school."))
    wallet = Wallet.objects.select_for_update().get(pk=wallet_id, is_void=False)
    checked_paisa(limit)
    if guardian_id is not None:
        if not credit_guardians(wallet).filter(pk=guardian_id).exists():
            raise ValidationError(_("Choose an active primary guardian."))
        if limit > wallet.school_credit_limit_tokens:
            raise ValidationError(_("The guardian limit cannot exceed the school credit limit."))
        if (
            wallet.credit_approval_guardian_id == guardian_id
            and wallet.guardian_credit_limit_tokens == limit
        ):
            return wallet
        wallet.credit_approval_guardian_id = guardian_id
        wallet.guardian_credit_limit_tokens = limit
    else:
        if wallet.school_credit_limit_tokens == limit:
            return wallet
        wallet.school_credit_limit_tokens = limit
        wallet.guardian_credit_limit_tokens = min(wallet.guardian_credit_limit_tokens, limit)
    wallet.save()
    return wallet


@transaction.atomic
def spend(card_id: UUID, amount_paisa: int, income_code: str, key: UUID) -> WalletTransaction:
    if not enabled():
        raise ValidationError(_("The wallet is disabled for this school."))
    card = WalletCard.objects.select_for_update().get(pk=card_id, blocked=False, is_void=False)
    wallet = Wallet.objects.select_for_update(of=("self",)).get(
        pk=card.wallet_id,
        is_void=False,
        student__is_void=False,
        student__status=StudentProfile.Status.ACTIVE,
    )
    tokens, remainder = divmod(checked_paisa(amount_paisa, positive=True), wallet.paisa_per_token)
    if remainder:
        raise ValidationError(_("The total must convert to whole wallet tokens."))
    if WalletTransaction.objects.filter(wallet=wallet, idempotency_key=key).exists():
        raise ValidationError(_("That request key has already been used."))
    day = timezone.localdate()
    limit = daily_limit(wallet) if spending_limits_enabled() else None
    if limit is not None and spent_on(wallet, day) + tokens > limit:
        raise ValidationError(_("This purchase would exceed the daily wallet spending limit."))
    prepaid_tokens = min(tokens, wallet.balance_tokens)
    credit_tokens = tokens - prepaid_tokens
    settings = policy()
    postings = []
    payer_id = None
    customer_id = None
    if credit_tokens:
        allowed = approved_credit_limit(wallet) if credit_checkout_enabled() else 0
        guardian_id = wallet.credit_approval_guardian_id
        if allowed == 0 or guardian_id is None:
            raise ValidationError(_("The wallet has insufficient tokens."))
        if outstanding_credit(wallet).tokens + credit_tokens > allowed:
            raise ValidationError(_("This purchase would exceed the approved wallet credit limit."))
        debtor = (
            credit_guardians(wallet)
            .filter(pk=guardian_id)
            .values_list("account_id", "relation__person_id")
            .first()
        )
        if debtor is None:
            raise ValidationError(_("The wallet has no active credit approval."))
        payer_id, customer_id = debtor
        clearing = Account.objects.get(
            code=account_code(settings, "credit_receivable_account"),
            kind=Account.Kind.ASSET,
            is_void=False,
        )
        postings.append(Posting(clearing.pk, debit=credit_tokens * wallet.paisa_per_token))
    if prepaid_tokens:
        liability = Account.objects.get(
            code=account_code(settings, "liability_account"),
            kind=Account.Kind.LIABILITY,
            is_void=False,
        )
        postings.append(Posting(liability.pk, debit=prepaid_tokens * wallet.paisa_per_token))
    income = Account.objects.get(code=income_code, kind=Account.Kind.INCOME, is_void=False)
    postings.append(Posting(income.pk, credit=amount_paisa))
    reference = uuid4()
    journal = post_journal(
        postings,
        source="school-wallet-pos",
        reference=reference,
        day=day,
    )
    wallet.balance_tokens -= prepaid_tokens
    row = WalletTransaction.objects.create(
        id=reference,
        wallet=wallet,
        tokens=tokens,
        cash_paisa=0,
        credit_tokens=credit_tokens,
        credit_paisa=credit_tokens * wallet.paisa_per_token,
        credit_guardian_id=wallet.credit_approval_guardian_id if credit_tokens else None,
        credit_payer_id=payer_id,
        credit_customer_id=customer_id,
        balance_after_tokens=wallet.balance_tokens,
        kind=WalletTransaction.Kind.PURCHASE,
        idempotency_key=key,
        journal=journal,
    )
    wallet.save()
    return row
