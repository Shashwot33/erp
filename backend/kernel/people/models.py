from django.db import models
from django.utils.translation import gettext_lazy as _

from kernel.files.models import FileAsset
from kernel.tenancy.models import BaseModel


class Province(models.Model):
    code = models.PositiveSmallIntegerField(primary_key=True)
    name = models.CharField(max_length=60)


class District(models.Model):
    province = models.ForeignKey(Province, on_delete=models.PROTECT, related_name="districts")
    name = models.CharField(max_length=80, unique=True)


class Person(BaseModel):
    class Gender(models.TextChoices):
        FEMALE = "female", _("Female")
        MALE = "male", _("Male")
        OTHER = "other", _("Other")
        UNDISCLOSED = "undisclosed", _("Undisclosed")

    code = models.CharField(max_length=100)
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100)
    first_name_ne = models.CharField(max_length=100, blank=True)
    middle_name_ne = models.CharField(max_length=100, blank=True)
    last_name_ne = models.CharField(max_length=100, blank=True)
    dob = models.DateField(null=True, blank=True, db_index=True)
    gender = models.CharField(max_length=11, choices=Gender, default=Gender.UNDISCLOSED)
    photo = models.ForeignKey(FileAsset, on_delete=models.PROTECT, null=True, blank=True)
    national_id = models.CharField(max_length=70, blank=True)
    blood_group = models.CharField(max_length=5, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="people_person_code_unique")
        ]


class PersonContact(BaseModel):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="contacts")
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    whatsapp = models.BooleanField(default=False)


class PersonAddress(BaseModel):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="addresses")
    # The district determines the province, so the two values cannot disagree.
    district = models.ForeignKey(District, on_delete=models.PROTECT)
    palika = models.CharField(max_length=150)
    ward = models.PositiveSmallIntegerField()
    tole = models.CharField(max_length=150, blank=True)


class PersonDocument(BaseModel):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="documents")
    file = models.ForeignKey(FileAsset, on_delete=models.PROTECT)
    label = models.CharField(max_length=150)


class PersonRelation(BaseModel):
    class Kind(models.TextChoices):
        GUARDIAN = "guardian_of", _("Guardian of")
        PARENT = "parent_of", _("Parent of")
        SIBLING = "sibling_of", _("Sibling of")

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="relations")
    related_person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=15, choices=Kind)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(person=models.F("related_person")),
                name="people_person_relation_not_self",
            ),
            models.UniqueConstraint(
                fields=["tenant", "person", "related_person", "kind"],
                condition=models.Q(is_void=False),
                name="people_active_relation_unique",
            ),
        ]


class PersonRole(BaseModel):
    class Kind(models.TextChoices):
        STUDENT = "student", _("Student")
        STAFF = "staff", _("Staff")
        GUARDIAN = "guardian", _("Guardian")

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="roles")
    kind = models.CharField(max_length=12, choices=Kind)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "person", "kind"],
                condition=models.Q(is_void=False),
                name="people_active_role_unique",
            )
        ]


class IdCounter(BaseModel):
    namespace = models.SlugField(max_length=50)
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveBigIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "namespace", "year"], name="people_namespace_year_unique"
            )
        ]
