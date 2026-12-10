from django.db import models
from kernel.files.models import FileAsset
from kernel.tenancy.models import BaseModel

from packs.school.academics.models import AcademicYear, Section, Subject
from packs.school.students.models import StudentProfile


class Homework(BaseModel):
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    title = models.CharField(max_length=150)
    instructions = models.TextField()
    due_on = models.DateField()
    allow_late = models.BooleanField(default=False)
    file = models.ForeignKey(FileAsset, on_delete=models.PROTECT, null=True)


class Submission(BaseModel):
    homework = models.ForeignKey(Homework, on_delete=models.PROTECT)
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT)
    body = models.TextField(max_length=10000)
    attachment = models.ForeignKey(FileAsset, on_delete=models.PROTECT, null=True, blank=True)
    late = models.BooleanField(default=False)
    paper_received_on = models.DateField(null=True, blank=True)
    marks = models.DecimalField(max_digits=7, decimal_places=2, null=True)
    max_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True)
    feedback = models.TextField(max_length=4000, blank=True)
    reviewed_at = models.DateTimeField(null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "homework", "student"],
                condition=models.Q(is_void=False),
                name="school_active_homework_submission",
            ),
            models.CheckConstraint(
                condition=models.Q(paper_received_on__isnull=True)
                | models.Q(body="", attachment__isnull=True),
                name="school_homework_paper_submission",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    marks__isnull=True,
                    max_marks__isnull=True,
                    reviewed_at__isnull=True,
                    feedback="",
                )
                | models.Q(
                    marks__isnull=False,
                    max_marks__isnull=False,
                    reviewed_at__isnull=False,
                    marks__gte=0,
                    max_marks__gt=0,
                    marks__lte=models.F("max_marks"),
                ),
                name="school_homework_submission_review",
            ),
        ]
