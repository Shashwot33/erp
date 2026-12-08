from django.db import models

from kernel.tenancy.models import BaseModel
from packs.school.students.models import StudentProfile
from shared.finance.models import JournalEntry


class OpeningBalance(BaseModel):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT)
    reference = models.SlugField(max_length=100)
    amount = models.PositiveBigIntegerField()
    date = models.DateField()
    entry = models.OneToOneField(JournalEntry, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "reference"], name="pilot_opening_balance_key")
        ]
