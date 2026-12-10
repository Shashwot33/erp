import unicodedata
from datetime import date
from difflib import SequenceMatcher
from uuid import UUID

from django.db.models import Prefetch, Q, QuerySet

from kernel.people.models import Person, PersonAddress, PersonContact


def address_wards(person_id: UUID) -> list[tuple[int, str, int]]:
    return list(
        PersonAddress.objects.filter(person_id=person_id, is_void=False)
        .values_list("district_id", "palika", "ward")
        .distinct()
    )


def people(term: str = "") -> QuerySet[Person]:
    query = Person.objects.filter(is_void=False).order_by("last_name", "first_name", "id")
    if term:
        query = query.filter(
            Q(code__icontains=term)
            | Q(first_name__icontains=term)
            | Q(last_name__icontains=term)
            | Q(first_name_ne__icontains=term)
            | Q(last_name_ne__icontains=term)
        )
    return query


def normalized_name(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def phone_digits(value: str) -> str:
    return "".join(str(unicodedata.decimal(char)) for char in value if char.isdecimal())


def duplicates(
    *, first_name: str, last_name: str, dob: date, phone: str, exclude: UUID | None = None
) -> list[Person]:
    expected_name = normalized_name(f"{first_name} {last_name}")
    expected_phone = phone_digits(phone)
    if len(expected_phone) < 7:
        return []
    contacts = PersonContact.objects.filter(is_void=False).exclude(phone="")
    candidates = people().filter(dob=dob)
    if exclude is not None:
        candidates = candidates.exclude(pk=exclude)
    candidates = candidates.prefetch_related(
        Prefetch("contacts", queryset=contacts, to_attr="active_contacts")
    )
    matches: list[Person] = []
    for person in candidates:
        name = normalized_name(f"{person.first_name} {person.last_name}")
        if SequenceMatcher(None, expected_name, name).ratio() < 0.85:
            continue
        for contact in person.__dict__["active_contacts"]:
            value = phone_digits(contact.phone)
            if len(value) >= 7 and value[-10:] == expected_phone[-10:]:
                matches.append(person)
                break
    return matches[:50]
