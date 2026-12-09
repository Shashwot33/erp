from typing import Any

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

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(paisa_per_token__gt=0), name="school_wallet_positive_token_rate"
            )
        ]


class WalletTransaction(BaseModel):
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="transactions")
    idempotency_key = models.UUIDField()
    tokens = models.PositiveBigIntegerField()
    balance_after_tokens = models.PositiveBigIntegerField()
    cash_paisa = models.PositiveBigIntegerField()
    journal = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["wallet", "idempotency_key"], name="school_wallet_transaction_replay"
            ),
            models.CheckConstraint(
                condition=models.Q(tokens__gt=0, cash_paisa__gt=0, is_void=False),
                name="school_wallet_topup_positive",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise PermissionDenied(_("Wallet transactions are append-only."))
        super().save(*args, **kwargs)
