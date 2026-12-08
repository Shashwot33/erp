from django.db import models

from kernel.tenancy.models import BaseModel
from packs.school.academics.models import AcademicYear, Section


class Notice(BaseModel):
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT, null=True)
    title = models.CharField(max_length=150)
    body = models.TextField()
    published_on = models.DateField(db_index=True)
