from django.db import models
from kernel.tenancy.models import BaseModel

from packs.school.academics.models import AcademicYear, Section
from packs.school.students.models import StudentProfile


class Inquiry(BaseModel):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    contact = models.CharField(max_length=254)
    stage = models.CharField(max_length=15, default="new")
    notes = models.TextField(blank=True)


class ApplicationForm(BaseModel):
    name = models.CharField(max_length=150)
    schema = models.JSONField(default=dict)


class Application(BaseModel):
    inquiry = models.ForeignKey(Inquiry, on_delete=models.PROTECT)
    form = models.ForeignKey(ApplicationForm, on_delete=models.PROTECT)
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    fields = models.JSONField(default=dict)


class EntranceTest(BaseModel):
    application = models.ForeignKey(Application, on_delete=models.PROTECT)
    score = models.PositiveIntegerField()
    full_marks = models.PositiveIntegerField()
    taken_on = models.DateField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(score__lte=models.F("full_marks"), full_marks__gt=0),
                name="school_entrance_valid_score",
            )
        ]


class AdmissionDecision(BaseModel):
    application = models.OneToOneField(Application, on_delete=models.PROTECT)
    accepted = models.BooleanField()
    reason = models.CharField(max_length=300, blank=True)


class Admission(BaseModel):
    application = models.OneToOneField(Application, on_delete=models.PROTECT)
    student = models.OneToOneField(StudentProfile, on_delete=models.PROTECT)
    date = models.DateField()
