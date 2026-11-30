"""Small time helpers. Timestamps are stored as naive UTC and handled as aware UTC."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

DATE_FORMAT = "DD/MM/YYYY"

# DD/MM/YYYY or MM/YYYY ("/", "." or "-" as separator)
_DMY_RE = re.compile(r"^(?:(\d{1,2})[/.-])?(\d{1,2})[/.-](\d{4})$")
# YYYY, YYYY-MM or YYYY-MM-DD
_ISO_RE = re.compile(r"^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$")


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def to_local_date(value: datetime) -> date:
    return as_utc(value).astimezone().date()


def normalize_partial_date(text: str) -> str:
    """Turn 'DD/MM/YYYY', 'MM/YYYY', 'YYYY' (or ISO) into ISO 'YYYY[-MM[-DD]]'.

    Raises ValueError when the text is not a valid date of one of these shapes.
    """
    text = text.strip()
    if m := _DMY_RE.match(text):
        day, month, year = m.group(1), m.group(2), m.group(3)
    elif m := _ISO_RE.match(text):
        year, month, day = m.group(1), m.group(2), m.group(3)
    else:
        raise ValueError(f"expected '{DATE_FORMAT}', 'MM/YYYY' or 'YYYY', got {text!r}")
    try:
        date(int(year), int(month or 1), int(day or 1))
    except ValueError:
        raise ValueError(f"{text!r} is not a valid date") from None
    if month is None:
        return year
    if day is None:
        return f"{year}-{int(month):02d}"
    return f"{year}-{int(month):02d}-{int(day):02d}"


def format_partial_date(value: str | None) -> str:
    """Show an ISO 'YYYY[-MM[-DD]]' value as 'DD/MM/YYYY', 'MM/YYYY' or 'YYYY'."""
    if not value:
        return ""
    parts = value.split("-")
    if len(parts) > 3 or not all(p.isdigit() for p in parts):
        return value
    return "/".join(reversed(parts))


def format_date(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value else ""


def parse_date(text: str | None) -> date | None:
    """Parse a full 'DD/MM/YYYY' (or ISO 'YYYY-MM-DD') date. Returns None if empty or invalid."""
    if not text:
        return None
    try:
        iso = normalize_partial_date(text)
    except ValueError:
        return None
    if iso.count("-") != 2:
        return None
    return date.fromisoformat(iso)
