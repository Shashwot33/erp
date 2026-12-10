from typing import Any

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils.translation import gettext as _
from kernel.tenancy.models import BaseModel
from shared.finance.models import JournalEntry

from packs.school.students.models import StudentProfile


class Wallet(BaseModel):
    student = models.OneToOneField(StudentProfile, on_delete=models.PROTECT)
    balance_tokens = models.PositiveBigIntegerField(default=0)
    paisa_per_token = models.PositiveBigIntegerField()
    school_daily_limit_tokens = models.PositiveBigIntegerField(null=True, blank=True)
    guardian_daily_limit_tokens = models.PositiveBigIntegerField(null=True, blank=True)
    school_credit_limit_tokens = models.PositiveBigIntegerField(default=0)
    guardian_credit_limit_tokens = models.PositiveBigIntegerField(default=0)
    credit_approval_guardian = models.ForeignKey(
        "school_students.GuardianLink", on_delete=models.PROTECT, null=True, blank=True
    )

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(paisa_per_token__gt=0), name="school_wallet_positive_token_rate"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    guardian_credit_limit_tokens__lte=models.F("school_credit_limit_tokens")
                ),
                name="school_wallet_credit_within_ceiling",
            ),
            models.CheckConstraint(
                condition=models.Q(guardian_credit_limit_tokens=0)
                | models.Q(credit_approval_guardian__isnull=False),
                name="school_wallet_credit_requires_guardian",
            ),
        ]


class WalletCard(BaseModel):
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT)
    blocked = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["wallet"],
                condition=models.Q(blocked=False, is_void=False),
                name="school_wallet_one_active_card",
            )
        ]


class WalletTransaction(BaseModel):
    class Kind(models.TextChoices):
        CASH = "cash", _("Cash top-up")
        PURCHASE = "purchase", _("Purchase")

    kind = models.CharField(max_length=12, choices=Kind, default=Kind.CASH)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="transactions")
    idempotency_key = models.UUIDField()
    tokens = models.PositiveBigIntegerField()
    balance_after_tokens = models.PositiveBigIntegerField()
    cash_paisa = models.PositiveBigIntegerField()
    credit_tokens = models.PositiveBigIntegerField(default=0)
    credit_paisa = models.PositiveBigIntegerField(default=0)
    credit_guardian = models.ForeignKey(
        "school_students.GuardianLink", on_delete=models.PROTECT, null=True, blank=True
    )
    credit_payer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )
    credit_customer = models.ForeignKey(
        "people.Person", on_delete=models.PROTECT, null=True, blank=True
    )
    journal = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["wallet", "idempotency_key"], name="school_wallet_transaction_replay"
            ),
            models.CheckConstraint(
                condition=models.Q(tokens__gt=0, is_void=False)
                & (
                    models.Q(kind="cash", cash_paisa__gt=0)
                    | models.Q(kind="purchase", cash_paisa=0)
                ),
                name="school_wallet_transaction_amounts",
            ),
            models.CheckConstraint(
                condition=models.Q(credit_tokens=0, credit_paisa=0, credit_guardian__isnull=True)
                | models.Q(
                    kind="purchase",
                    credit_tokens__gt=0,
                    credit_paisa__gt=0,
                    credit_tokens__lte=models.F("tokens"),
                    credit_guardian__isnull=False,
                ),
                name="school_wallet_transaction_credit",
            ),
            models.CheckConstraint(
                condition=models.Q(credit_payer__isnull=True, credit_customer__isnull=True)
                | models.Q(
                    credit_payer__isnull=False, credit_customer__isnull=False, credit_tokens__gt=0
                ),
                name="school_wallet_credit_debtor_pair",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise PermissionDenied(_("Wallet transactions are append-only."))
        super().save(*args, **kwargs)


class WalletCreditBill(BaseModel):
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT)
    invoice = models.OneToOneField("finance.Invoice", on_delete=models.PROTECT)
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    period = models.CharField(max_length=7)


class WalletCreditBillPurchase(BaseModel):
    bill = models.ForeignKey(WalletCreditBill, on_delete=models.PROTECT)
    purchase = models.ForeignKey(
        WalletTransaction, on_delete=models.PROTECT, related_name="credit_bills"
    )

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["bill", "purchase"], name="school_wallet_credit_bill_purchase_unique"
            )
        ]


class WalletCreditCheckout(BaseModel):
    bill = models.ForeignKey(WalletCreditBill, on_delete=models.PROTECT)
    method = models.ForeignKey("finance.PaymentMethod", on_delete=models.PROTECT)
    payment = models.OneToOneField("finance.Payment", on_delete=models.PROTECT, null=True)
    provider = models.CharField(max_length=8)
    reference = models.CharField(max_length=128)
    provider_transaction = models.CharField(max_length=128, blank=True)
    handoff_url = models.URLField(max_length=1000)
    handoff_fields = models.JSONField(default=dict)
    amount = models.PositiveBigIntegerField()
    next_check = models.DateTimeField()
    status = models.CharField(max_length=8, default="pending")

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["bill"],
                condition=models.Q(status="pending", is_void=False),
                name="wallet_one_pending_checkout",
            ),
            models.UniqueConstraint(
                fields=["tenant", "provider", "reference"], name="wallet_credit_checkout_reference"
            ),
            models.UniqueConstraint(
                fields=["tenant", "provider", "provider_transaction"],
                condition=~models.Q(provider_transaction=""),
                name="wallet_credit_provider_transaction",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant", "status", "next_check"], name="wallet_credit_due_checks")
        ]
