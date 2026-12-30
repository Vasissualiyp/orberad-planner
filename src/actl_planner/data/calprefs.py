"""The names and colours a person gave calendars on the page (store "calendars"). They are laid
on top of the source and of the setting `calendars`."""

from __future__ import annotations

import re
from typing import Any

from .checks import ident
from .text import clean_line

NAME_MAX = 60
_CAP = 200
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


def read(rt: Any) -> dict[str, dict]:
    """calendar id -> {"name"?, "colour"?}"""
    return rt.store("calendars").read().get("calendars", {})


def _name(value: Any) -> str:
    if not isinstance(value, str) or len(value.strip()) > NAME_MAX:
        raise ValueError(f"name: a text of at most {NAME_MAX} characters")
    return clean_line(value, NAME_MAX)


def _colour(value: Any) -> str:
    if not isinstance(value, str) or (value and not _COLOUR.fullmatch(value)):
        raise ValueError("colour: #rrggbb")
    return value.lower()


def set_calendar(rt: Any, calendar: str, fields: dict) -> dict:
    """Keep what is given; an empty text goes back to the source's own. -> the choices held."""
    calendar = ident(calendar, "calendar")
    given = {}
    if "name" in fields:
        given["name"] = _name(fields["name"])
    if "colour" in fields:
        given["colour"] = _colour(fields["colour"])
    if not given:
        raise ValueError("give a name or a colour")
    held: dict = {}

    def edit(data: dict) -> dict | None:
        nonlocal held
        every = data.setdefault("calendars", {})
        before = every.get(calendar, {})
        held = {k: v for k, v in {**before, **given}.items() if v}
        if held == before:
            return None
        if not held:
            every.pop(calendar, None)
        else:
            if calendar not in every and len(every) >= _CAP:
                raise ValueError(f"at most {_CAP} calendars can be renamed or recoloured")
            every[calendar] = held
        return data

    rt.store("calendars").update(edit)
    rt.changed("calendar")
    return {"calendar": calendar, **held}
