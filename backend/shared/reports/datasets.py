from datetime import date
from typing import Any

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _

from shared.finance.selectors import collection_summary, trial_balance


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(_("Use a Gregorian ISO date for report filters.")) from exc


def collections(filters: dict[str, str]) -> list[dict[str, Any]]:
    today = timezone.localdate().isoformat()
    start, end = parse_date(filters.get("start", today)), parse_date(filters.get("end", today))
    if end < start:
        raise ValidationError(_("The filter dates are out of order."))
    return collection_summary(start, end)


def trial(filters: dict[str, str]) -> list[dict[str, Any]]:
    return trial_balance(parse_date(filters.get("as_of", timezone.localdate().isoformat())))
