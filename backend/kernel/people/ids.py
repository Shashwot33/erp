import re
from string import Formatter

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from kernel.people.models import IdCounter
from kernel.tenancy.models import TenantSetting

DEFAULT_PERSON_FORMAT = {"prefix": "PER", "format": "{prefix}-{year}-{seq:04d}"}
WIDTH = re.compile(r"0[1-9][0-9]?d")
ALLOWED_LITERAL = re.compile(r"[A-Za-z0-9_-]*")


def seed_person_format() -> None:
    TenantSetting.objects.get_or_create(key="id-person", defaults={"value": DEFAULT_PERSON_FORMAT})


def build_identifier(pattern: str, *, prefix: str, year: int, sequence: int) -> str:
    if not pattern or len(pattern) > 100 or not ALLOWED_LITERAL.fullmatch(prefix):
        raise ValidationError(_("Invalid identifier configuration."))
    fields: set[str] = set()
    try:
        for literal, name, spec, conversion in Formatter().parse(pattern):
            if not ALLOWED_LITERAL.fullmatch(literal) or conversion:
                raise ValueError
            if name is not None:
                if name not in {"prefix", "year", "seq"} or name in fields:
                    raise ValueError
                if spec and (name != "seq" or WIDTH.fullmatch(spec) is None):
                    raise ValueError
                fields.add(name)
        if not {"year", "seq"} <= fields:
            raise ValueError
        identifier = pattern.format(prefix=prefix, year=year, seq=sequence)
        if len(identifier) > 100:
            raise ValueError
    except ValueError as exc:
        raise ValidationError(_("Invalid identifier configuration.")) from exc
    return identifier


@transaction.atomic
def next_identifier(namespace: str, *, year: int | None = None) -> str:
    active_year = year if year is not None else timezone.localdate().year
    setting = TenantSetting.objects.filter(key=f"id-{namespace}", is_void=False).first()
    value = setting.value if setting is not None else None
    if not isinstance(value, dict):
        raise ValidationError(_("Configure an identifier format for this record type."))
    prefix = value.get("prefix", "")
    pattern = value.get("format")
    if not isinstance(prefix, str) or not isinstance(pattern, str):
        raise ValidationError(_("Invalid identifier configuration."))
    counter, _created = IdCounter.objects.select_for_update().get_or_create(
        namespace=namespace, year=active_year
    )
    number = counter.last_number + 1
    identifier = build_identifier(pattern, prefix=prefix, year=active_year, sequence=number)
    counter.last_number = number
    counter.save()
    return identifier
