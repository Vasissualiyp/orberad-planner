"""What a write may hold. Refusals are ValueError with one line, before anything is asked."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from .shapes import ID, LOCATION, TITLE
from .text import clean_block
from .when import check_time, is_date, parse

SCOPES = ("one", "all")
_HIDDEN = "‹redacted:"
_TASK = ("title", "description", "project", "due", "priority", "labels")
_EVENT = ("title", "start", "end", "all_day", "location", "description")


def ident(value: Any, field: str) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError(f"{field}: not an id")
    return value


def number(value: Any, field: str, low: int, high: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ValueError(f"{field}: a number from {low} to {high}")
    return value


def block(value: Any, field: str, most: int, *, least: int = 0) -> str:
    """Text the person wrote; it is sent as written."""
    if not isinstance(value, str) or len(value) > most or (least and not value.strip()):
        raise ValueError(f"{field}: {least} to {most} characters")
    if _HIDDEN in value:
        # The person saw a hidden secret; writing this back would destroy the real one.
        raise ValueError(f"{field}: holds a hidden secret, edit it where it is stored")
    return value


def line(value: Any, field: str, most: int, *, least: int = 0) -> str:
    text = block(value, field, most, least=least).strip()
    if len(text) < least or "\n" in text or "\r" in text:
        raise ValueError(f"{field}: one line of {least} to {most} characters")
    return text


def scope(value: Any) -> str | None:
    if value is not None and value not in SCOPES:
        raise ValueError("scope: one or all")
    return value


def _known(fields: Any, allowed: Collection[str]) -> dict:
    if not isinstance(fields, dict):
        raise ValueError("fields: an object")
    for key in fields:
        if key not in allowed:
            raise ValueError(f"unexpected field: {key}")
    return fields


def _labels(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise ValueError("labels: at most 20")
    return [line(v, "labels", 100, least=1) for v in value]


def _task_field(key: str, value: Any) -> Any:
    if key == "title":
        return line(value, key, TITLE, least=1)
    if key == "magic":
        return line(value, key, 500, least=1)
    if key == "description":
        return block(value, key, 8000)
    if key == "project":
        return None if value is None else ident(value, key)
    if key == "due":
        return None if value is None else check_time(value, field=key)
    if key == "priority":
        return number(value, key, 0, 5)
    return _labels(value)


def new_task(fields: Any) -> dict:
    fields = _known(fields, (*_TASK, "magic"))
    if bool(fields.get("title")) == bool(fields.get("magic")):
        raise ValueError("a title or a quick-add line, one of the two")
    return {k: _task_field(k, v) for k, v in fields.items() if v is not None and v != ""}


def task_changes(changes: Any) -> dict:
    changes = _known(changes, _TASK)
    if not changes:
        raise ValueError("nothing to change")
    return {k: _task_field(k, v) for k, v in changes.items()}


def _event_field(key: str, value: Any) -> Any:
    if key == "title":
        return line(value, key, TITLE, least=1)
    if key == "location":
        return line(value, key, LOCATION)
    if key == "description":
        return block(value, key, 8000)
    if key == "all_day":
        if not isinstance(value, bool):
            raise ValueError("all_day: true or false")
        return value
    return check_time(value, field=key)


def event_times(event: dict) -> None:
    """start and end are both dates or both times, as all_day says, and end comes after."""
    start, end = event.get("start"), event.get("end")
    all_day = event.get("all_day", is_date(start))
    if is_date(start) != all_day or (end is not None and is_date(end) != all_day):
        raise ValueError("an all-day event has dates, any other event has times")
    if end is not None:
        later = end > start if all_day else parse(end) > parse(start)
        if not later:
            raise ValueError("the end must be after the start")


def new_event(fields: Any) -> dict:
    fields = _known(fields, ("cal", *_EVENT))
    for key in ("cal", "title", "start"):
        if not fields.get(key):
            raise ValueError(f"{key}: required")
    params = {
        k: ident(v, k) if k == "cal" else _event_field(k, v)
        for k, v in fields.items()
        if v is not None and v != ""
    }
    params["all_day"] = params.get("all_day", is_date(params["start"]))
    event_times(params)
    return params


def event_changes(changes: Any) -> dict:
    changes = _known(changes, _EVENT)
    if not changes:
        raise ValueError("nothing to change")
    found = {k: _event_field(k, v) for k, v in changes.items()}
    if "start" in found and "all_day" not in found:
        found["all_day"] = is_date(found["start"])
    return found


def undo_values(differs: dict, old: dict, raw: dict) -> dict:
    """The old values of what changed. A text is left out when what was shown is not what the
    source holds (hidden secret, cut, or made from HTML): writing it back would lose data."""
    undo = {}
    for key in differs:
        if key in ("title", "location", "description") and (raw.get(key) or "") != old[key]:
            continue
        undo[key] = old[key]
    return undo


def preview(answer: dict) -> str:
    return clean_block(answer.get("preview"), 4000)
