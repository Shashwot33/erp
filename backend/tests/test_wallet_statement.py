from kernel.i18n.calendars import convert_date
from packs.school.shop.statements import month_bounds


def test_statement_bounds_follow_bs_year_rollover() -> None:
    start = convert_date("2082-12-01", "BS").ad
    middle = convert_date("2082-12-20", "BS").ad
    end = convert_date("2083-01-01", "BS").ad
    assert month_bounds(middle) == ("2082-12", start, end)
    assert month_bounds(end)[0] == "2083-01"
