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

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "homework", "student"],
                condition=models.Q(is_void=False),
                name="school_active_homework_submission",
            )
        ]
