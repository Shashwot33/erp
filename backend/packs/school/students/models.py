from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from kernel.files.models import FileAsset
from kernel.people.models import Person, PersonRelation
from kernel.tenancy.models import BaseModel

from packs.school.academics.models import AcademicYear, House, Section


class StudentProfile(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        TRANSFERRED = "transferred", _("Transferred")
        GRADUATED = "graduated", _("Graduated")
        DROPPED = "dropped", _("Dropped")

    person = models.OneToOneField(Person, on_delete=models.PROTECT)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    number = models.CharField(max_length=100)
    status = models.CharField(max_length=12, choices=Status, default=Status.ACTIVE)
    house = models.ForeignKey(House, on_delete=models.PROTECT, null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "number"], name="school_admission_number"),
        ]


class Enrollment(BaseModel):
    student = models.ForeignKey(
        StudentProfile, on_delete=models.PROTECT, related_name="enrollments"
    )
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    roll_number = models.PositiveIntegerField(null=True, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                condition=models.Q(is_void=False),
                name="school_active_enrollment_year",
            ),
            models.UniqueConstraint(
                fields=["academic_year", "section", "roll_number"],
                condition=models.Q(is_void=False, roll_number__isnull=False),
                name="school_active_section_roll",
            ),
        ]


class GuardianLink(BaseModel):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name="guardians")
    relation = models.ForeignKey(PersonRelation, on_delete=models.PROTECT)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    is_primary = models.BooleanField(default=False)
    can_pickup = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["student"],
                condition=models.Q(is_primary=True, is_void=False),
                name="school_one_primary_guardian",
            ),
        ]


class StudentDocument(BaseModel):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name="documents")
    file = models.ForeignKey(FileAsset, on_delete=models.PROTECT)
    title = models.CharField(max_length=150)
    kind = models.SlugField(max_length=40, blank=True)
    expires_on = models.DateField(null=True, blank=True, db_index=True)


class PromotionBatch(BaseModel):
    source = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="+")
    target = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="+")
    source_section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="+")
    target_section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="+")
    rolled_back = models.BooleanField(default=False)


class PromotionEntry(BaseModel):
    batch = models.ForeignKey(PromotionBatch, on_delete=models.PROTECT, related_name="entries")
    enrollment = models.OneToOneField(Enrollment, on_delete=models.PROTECT)
    initial_version = models.PositiveIntegerField(default=1)


class TransferCertificate(BaseModel):
    student = models.ForeignKey(
        StudentProfile, on_delete=models.PROTECT, related_name="certificates"
    )
    file = models.OneToOneField(FileAsset, on_delete=models.PROTECT)
    reason = models.CharField(max_length=150)
    issued_on = models.DateField()


class DirectoryLink(BaseModel):
    class Kind(models.TextChoices):
        STUDENT = "student", _("Student")
        GUARDIAN = "guardian", _("Guardian")
        STAFF = "staff", _("Staff")

    kind = models.CharField(max_length=8, choices=Kind)
    source = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    primary = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(source=models.F("primary")),
                name="school_directory_link_distinct",
            ),
            models.UniqueConstraint(
                fields=["tenant", "kind", "source"],
                condition=models.Q(is_void=False),
                name="school_directory_link_active_source",
            ),
        ]
