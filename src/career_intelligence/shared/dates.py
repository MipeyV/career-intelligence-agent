"""Calendar bounds that preserve source date precision."""

import calendar
import re
from datetime import date


def date_bounds(value: str) -> tuple[date, date]:
    """Validate ISO year/month/day precision without inventing an exact date."""
    if not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
        raise ValueError("use YYYY, YYYY-MM or YYYY-MM-DD")
    parts = [int(part) for part in value.split("-")]
    year = parts[0]
    month = parts[1] if len(parts) >= 2 else 1
    day = parts[2] if len(parts) == 3 else 1
    try:
        lower = date(year, month, day)
        upper_month = month if len(parts) >= 2 else 12
        upper_day = day if len(parts) == 3 else calendar.monthrange(year, upper_month)[1]
        return lower, date(year, upper_month, upper_day)
    except ValueError:
        raise ValueError("invalid calendar date") from None


def status_date(value: str | None) -> date:
    if value is None or len(value) != 10:
        raise ValueError("a dated status requires YYYY-MM-DD")
    lower, upper = date_bounds(value)
    if lower != upper:
        raise ValueError("a dated status requires YYYY-MM-DD")
    return lower


def exact_date(value: str) -> date:
    if len(value) != 10:
        raise ValueError("use an exact YYYY-MM-DD date")
    lower, upper = date_bounds(value)
    if lower != upper:
        raise ValueError("use an exact YYYY-MM-DD date")
    return lower
