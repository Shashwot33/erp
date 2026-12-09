from django.db import models
from kernel.accounts.models import User
from kernel.tenancy.models import BaseModel

from packs.school.students.models import StudentProfile
from packs.school.wallet.models import WalletCard


class BiometricConsent(BaseModel):
    student = models.OneToOneField(StudentProfile, on_delete=models.PROTECT)
    guardian = models.ForeignKey(User, on_delete=models.PROTECT)
    granted = models.BooleanField(default=False)


class GateScan(BaseModel):
    class Direction(models.TextChoices):
        IN = "in"
        OUT = "out"

    card = models.ForeignKey(WalletCard, on_delete=models.PROTECT)
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT)
    direction = models.CharField(max_length=3, choices=Direction)
    request_id = models.UUIDField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "request_id"], name="school_gate_scan_replay"
            ),
            models.CheckConstraint(
                condition=models.Q(direction__in=("in", "out"), is_void=False),
                name="school_gate_scan_valid_direction",
            ),
        ]
