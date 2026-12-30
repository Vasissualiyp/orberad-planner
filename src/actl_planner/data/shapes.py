"""The shapes of areas `tasks` and `cal`, rebuilt from what a source sent.

Unknown keys are dropped, missing ones get a default, every string is cleaned and capped, and a
row without a usable id is dropped.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from .text import clean_block, clean_line, html_to_text
from .when import check_time, is_date, parse

ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
PALETTE: tuple[str, ...] = (
    "#4e79a7",
    "#f28e2b",
    "#59a14f",
    "#e15759",
    "#76b7b2",
    "#edc948",
    "#b07aa1",
    "#ff9da7",
    "#9c755f",
    "#bab0ac",
    "#86bcb6",
    "#d37295",
)
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
_HASH_NAME = re.compile(r"(?i)[0-9a-f]{20,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_STATUSES = ("confirmed", "tentative", "cancelled")
TITLE = LOCATION = 300


def _ident(value: Any) -> str | None:
    return value if isinstance(value, str) and ID.fullmatch(value) else None


def _colour(value: Any) -> str:
    return value if isinstance(value, str) and _COLOUR.fullmatch(value) else ""


def _count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _when(value: Any) -> str | None:
    """An ISO time or a date, else None."""
    try:
        return check_time(value, field="time")
    except ValueError:
        return None


def _moment(value: Any) -> str:
    return value if parse(value) is not None else ""


def _url(value: Any) -> str:
    text = clean_line(value, 2000)
    return text if re.match(r"(?i)https?://", text) else ""


def rows(raw: Any, shape: Callable[[Any], Any], limit: int) -> list:
    rows = raw if isinstance(raw, list) else []
    return [row for row in map(shape, rows) if row is not None][:limit]


def task_row(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not _ident(raw.get("id")):
        return None
    checklist = raw.get("checklist")
    if isinstance(checklist, dict):
        checklist = {"done": _count(checklist.get("done")), "total": _count(checklist.get("total"))}
    else:
        checklist = None
    return {
        "id": raw["id"],
        "title": clean_line(raw.get("title"), TITLE),
        "done": raw.get("done") is True,
        "due": _when(raw.get("due")),
        "start": _when(raw.get("start")),
        "end": _when(raw.get("end")),
        "priority": min(_count(raw.get("priority")), 5),
        "project": _ident(raw.get("project")),
        "labels": [x for x in raw.get("labels") or [] if _ident(x)][:50],
        "percent": min(_count(raw.get("percent")), 100),
        "repeat": clean_line(raw.get("repeat"), 120) or None,
        "has_description": raw.get("has_description") is True,
        "checklist": checklist,
        "updated": _moment(raw.get("updated")),
        "rev": clean_line(raw.get("rev"), 200),
        "url": _url(raw.get("url")) or None,
    }


def comment(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not _ident(raw.get("id")):
        return None
    return {
        "id": raw["id"],
        "author": clean_line(raw.get("author"), 80),
        "at": _moment(raw.get("at")),
        "text": clean_block(raw.get("text"), 1000),
    }


def _related(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not _ident(raw.get("id")):
        return None
    return {
        "id": raw["id"],
        "title": clean_line(raw.get("title"), 120),
        "kind": clean_line(raw.get("kind"), 40),
    }


def _attachment(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not raw.get("name"):
        return None
    found: dict[str, Any] = {"name": clean_line(raw["name"], 200)}
    if isinstance(raw.get("bytes"), int):
        found["bytes"] = _count(raw["bytes"])
    return found


def task_full(raw: Any) -> dict | None:
    row = task_row(raw)
    if row is None:
        return None
    description = raw.get("description") or html_to_text(raw.get("description_html") or "")
    comments = rows(raw.get("comments"), comment, 1000)[-20:]
    return {
        **row,
        "description": clean_block(description, 8000),
        "has_description": row["has_description"] or bool(description),
        "comments": comments,
        "related": rows(raw.get("related"), _related, 20),
        "attachments": rows(raw.get("attachments"), _attachment, 20),
        "created": _moment(raw.get("created")),
    }


def project(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not _ident(raw.get("id")):
        return None
    return {
        "id": raw["id"],
        "title": clean_line(raw.get("title"), TITLE),
        "parent": _ident(raw.get("parent")),
        "colour": _colour(raw.get("colour")),
        "archived": raw.get("archived") is True,
    }


def label(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not _ident(raw.get("id")):
        return None
    return {
        "id": raw["id"],
        "title": clean_line(raw.get("title"), TITLE),
        "colour": _colour(raw.get("colour")),
    }


def calendar(
    raw: Any, prefs: dict, hidden: Sequence[str], index: int, chosen: dict | None = None
) -> dict | None:
    """`prefs` is the setting `calendars` (id -> {name, colour}), `index` the place of the
    calendar when all are ordered by id, `chosen` what the person picked on the page; that wins
    over the source and the setting, and the answer says it as "own"."""
    if not isinstance(raw, dict) or not _ident(raw.get("id")):
        return None
    ident = raw["id"]
    own = prefs.get(ident) or {}
    picked = (chosen or {}).get(ident) or {}
    name = clean_line(picked.get("name") or own.get("name"), 60)
    if not name:
        name = clean_line(raw.get("name"), 120) or ident
        if _HASH_NAME.fullmatch(name):
            name = name[:5] + "…"
    letter = next((c for c in name if c.isalnum()), "?")
    out = {
        "id": ident,
        "name": name,
        "colour": _colour(picked.get("colour"))
        or _colour(raw.get("colour"))
        or _colour(own.get("colour"))
        or PALETTE[index % len(PALETTE)],
        "readonly": raw.get("readonly") is True,
        "letter": letter.upper(),
        "hidden": ident in hidden,
    }
    if picked:
        out["own"] = dict(picked)
    return out


def event_row(raw: Any) -> dict | None:
    """Rows without a calendar or a start cannot be placed and are dropped too."""
    if not isinstance(raw, dict) or not _ident(raw.get("id")) or not _ident(raw.get("cal")):
        return None
    start = _when(raw.get("start"))
    if start is None:
        return None
    all_day = raw.get("all_day") is True or is_date(start)
    status = raw.get("status")
    return {
        "id": raw["id"],
        "series": _ident(raw.get("series")),
        "cal": raw["cal"],
        "title": clean_line(raw.get("title"), TITLE),
        "start": start,
        "end": _when(raw.get("end")) or start,
        "all_day": all_day,
        "tz": clean_line(raw.get("tz"), 64),
        "location": clean_line(raw.get("location"), LOCATION),
        "recurring": raw.get("recurring") is True,
        "status": status if status in _STATUSES else "confirmed",
        "has_description": raw.get("has_description") is True,
        "attendees_n": _count(raw.get("attendees_n")),
        "updated": _moment(raw.get("updated")),
        "rev": clean_line(raw.get("rev"), 200),
    }


def _person(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    person = {
        "name": clean_line(raw.get("name"), 80),
        "email": clean_line(raw.get("email"), 254),
    }
    return person if any(person.values()) else None


def _attendee(raw: Any) -> dict | None:
    person = _person(raw)
    if person is None:
        return None
    return {
        **person,
        "role": clean_line(raw.get("role"), 40),
        "partstat": clean_line(raw.get("partstat"), 40),
    }


def event_full(raw: Any) -> dict | None:
    """Attendee addresses are kept: the owner sees them, the agent tools mask them."""
    row = event_row(raw)
    if row is None:
        return None
    description = clean_block(raw.get("description"), 8000)
    attendees = rows(raw.get("attendees"), _attendee, 50)
    categories = raw.get("categories")
    return {
        **row,
        "has_description": row["has_description"] or bool(description),
        "attendees_n": max(row["attendees_n"], len(attendees)),
        "description": description,
        "organizer": _person(raw.get("organizer")),
        "attendees": attendees,
        "url": _url(raw.get("url")),
        "conference": clean_line(raw.get("conference"), 500),
        "categories": [clean_line(c, 80) for c in categories[:20]]
        if isinstance(categories, list)
        else [],
        "rrule_text": clean_line(raw.get("rrule_text"), 200),
    }
