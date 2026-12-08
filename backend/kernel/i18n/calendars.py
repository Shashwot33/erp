from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

import nepali_datetime
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

Calendar = Literal["AD", "BS"]
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class CalendarDate:
    ad: date
    bs: str


def convert_date(value: str, source: Calendar) -> CalendarDate:
    if ISO_DATE.fullmatch(value) is None:
        raise ValidationError(_("Enter a date in YYYY-MM-DD format."))
    year, month, day = map(int, value.split("-"))
    try:
        if source == "AD":
            ad = date(year, month, day)
            bs = nepali_datetime.date.from_datetime_date(ad)
        elif source == "BS":
            bs = nepali_datetime.date(year, month, day)
            ad = bs.to_datetime_date()
        else:
            raise ValueError("Unsupported calendar")
    except (ValueError, OverflowError, IndexError) as exc:
        raise ValidationError(_("The date is invalid or outside the supported calendar.")) from exc
    return CalendarDate(ad=ad, bs=f"{bs.year:04d}-{bs.month:02d}-{bs.day:02d}")
