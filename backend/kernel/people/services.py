from typing import Any, TypedDict
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from kernel.files.models import FileAsset
from kernel.people.ids import next_identifier, seed_person_format
from kernel.people.models import District, Person, PersonAddress, PersonContact, PersonRole


class AddressDetails(TypedDict):
    district_id: int
    palika: str
    ward: int
    tole: str


PERSON_FIELDS = frozenset(
    {
        "first_name",
        "middle_name",
        "last_name",
        "first_name_ne",
        "middle_name_ne",
        "last_name_ne",
        "dob",
        "gender",
        "photo_id",
        "national_id",
        "blood_group",
    }
)


def validate_person(values: dict[str, Any]) -> None:
    if set(values) - PERSON_FIELDS:
        raise ValidationError(_("An unsupported person field was supplied."))
    dob = values.get("dob")
    if dob is not None and dob > timezone.localdate():
        raise ValidationError(_("Date of birth cannot be in the future."))
    photo_id = values.get("photo_id")
    if (
        photo_id
        and not FileAsset.objects.filter(
            pk=photo_id,
            is_void=False,
            mime__startswith="image/",
            scan_status=FileAsset.ScanStatus.CLEAN,
        ).exists()
    ):
        raise ValidationError(_("Choose an available image."))


@transaction.atomic
def create_person(values: dict[str, Any]) -> Person:
    validate_person(values)
    seed_person_format()
    return Person.objects.create(code=next_identifier("person"), **values)


@transaction.atomic
def update_person(person_id: UUID, values: dict[str, Any]) -> Person:
    validate_person(values)
    person = Person.objects.select_for_update().get(pk=person_id, is_void=False)
    for key, value in values.items():
        setattr(person, key, value)
    person.save()
    return person


@transaction.atomic
def add_contact(person_id: UUID, *, phone: str, email: str, whatsapp: bool) -> PersonContact:
    person = Person.objects.get(pk=person_id, is_void=False)
    if not phone and not email or whatsapp and not phone:
        raise ValidationError(_("Enter a phone or email. WhatsApp requires a phone."))
    return PersonContact.objects.create(person=person, phone=phone, email=email, whatsapp=whatsapp)


@transaction.atomic
def add_address(person_id: UUID, address: AddressDetails) -> None:
    if not District.objects.filter(pk=address["district_id"]).exists():
        raise ValidationError(_("Choose an available district."))
    PersonAddress.objects.create(person_id=person_id, **address)


@transaction.atomic
def add_role(person_id: UUID, kind: PersonRole.Kind) -> PersonRole:
    person = Person.objects.select_for_update().get(pk=person_id, is_void=False)
    role, _created = PersonRole.objects.get_or_create(person=person, kind=kind, is_void=False)
    return role
