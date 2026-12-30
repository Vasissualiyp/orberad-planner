"""Times as they cross the source: ISO with an offset, or a bare date for a whole day."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def is_date(s: str) -> bool:
    if not isinstance(s, str) or not _DATE.fullmatch(s):
        return False
    try:
        date.fromisoformat(s)
    except ValueError:
        return False
    return True


def parse(s: Any) -> float | None:
    """Epoch seconds of an ISO time with an offset; None for a date (not an instant) or junk."""
    if not isinstance(s, str) or is_date(s):
        return None
    try:
        moment = datetime.fromisoformat(s)
        return None if moment.tzinfo is None else moment.timestamp()
    except (ValueError, OverflowError):
        return None


def check_time(s: Any, *, field: str) -> str:
    if isinstance(s, str) and (is_date(s) or parse(s) is not None):
        return s
    raise ValueError(f"{field}: an ISO time or a date")


def _instant(s: str, field: str) -> float:
    """For comparing: a date is its midnight in UTC."""
    check_time(s, field=field)
    if is_date(s):
        return datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp()
    return parse(s)  # type: ignore[return-value]


def check_window(start: str, end: str, max_days: int = 62) -> None:
    begin, stop = _instant(start, "from"), _instant(end, "to")
    if stop <= begin:
        raise ValueError("the end must be after the start")
    if stop - begin > max_days * 86400:
        raise ValueError(f"a window of at most {max_days} days")


def due_at(due: str | None, tz_offset_s: int = 0) -> float | None:
    """When a task is due: a date is due at the last second of that day, local time being
    `tz_offset_s` seconds east of UTC."""
    if not isinstance(due, str):
        return None
    if not is_date(due):
        return parse(due)
    day = datetime.fromisoformat(due).replace(tzinfo=UTC)
    return (day + timedelta(days=1)).timestamp() - 1 - tz_offset_s
