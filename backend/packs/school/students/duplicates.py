from typing import Any

from django.db.models import Count, QuerySet
from django.db.models.functions import Lower
from kernel.people.models import PersonContact


def _groups(contacts: QuerySet[PersonContact], field: str) -> list[dict[str, Any]]:
    nonempty = contacts.exclude(**{field: ""})
    return list(
        nonempty.values(normalized=Lower(field))
        .annotate(matches=Count("person_id", distinct=True))
        .filter(matches__gt=1)
        .order_by("-matches", "normalized")[:25]
    )


def possible_duplicates() -> list[dict[str, Any]]:
    contacts = PersonContact.objects.filter(is_void=False, person__is_void=False)
    return [
        {"channel": channel, "value": row["normalized"], "matches": row["matches"]}
        for channel in ("phone", "email")
        for row in _groups(contacts, channel)
    ]
