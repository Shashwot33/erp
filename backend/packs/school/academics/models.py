from django.conf import settings
from django.db import models
from kernel.tenancy.models import BaseModel, Tenant


class AcademicYear(BaseModel):
    name = models.CharField(max_length=100)
    starts_on = models.DateField()
    ends_on = models.DateField()
    calendar = models.CharField(max_length=2, choices=Tenant.Calendar, default=Tenant.Calendar.BS)
    active = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(starts_on__lte=models.F("ends_on")),
                name="school_year_date_order",
            ),
            models.UniqueConstraint(
                fields=["tenant"],
                condition=models.Q(active=True, is_void=False),
                name="school_one_active_academic_year",
            ),
        ]


class Program(BaseModel):
    name = models.CharField(max_length=100)


class Class(BaseModel):
    program = models.ForeignKey(Program, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    order = models.PositiveSmallIntegerField()


class Section(BaseModel):
    classroom = models.ForeignKey(Class, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField(max_length=50)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["classroom", "name"], name="school_section_name_unique")
        ]


class Subject(BaseModel):
    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=50)


class ClassSubject(BaseModel):
    classroom = models.ForeignKey(Class, on_delete=models.PROTECT)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["classroom", "subject"], name="school_class_subject_unique"
            )
        ]


class House(BaseModel):
    name = models.CharField(max_length=100)
    colour = models.CharField(max_length=20, blank=True)


class TeacherAssignment(BaseModel):
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["teacher", "academic_year", "section", "subject"],
                condition=models.Q(is_void=False),
                name="school_active_teacher_assignment",
            )
        ]


class TimetableSlot(BaseModel):
    assignment = models.ForeignKey(
        TeacherAssignment, on_delete=models.PROTECT, related_name="slots"
    )
    weekday = models.PositiveSmallIntegerField()
    starts_at = models.TimeField()
    ends_at = models.TimeField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(weekday__lte=6, starts_at__lt=models.F("ends_at")),
                name="school_timetable_slot_time",
            ),
        ]
