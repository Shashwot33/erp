from django.db import models

from kernel.files.models import FileAsset
from kernel.tenancy.models import BaseModel
from packs.school.academics.models import AcademicYear, Section, Subject


class Homework(BaseModel):
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    title = models.CharField(max_length=150)
    instructions = models.TextField()
    due_on = models.DateField()
    file = models.ForeignKey(FileAsset, on_delete=models.PROTECT, null=True)
