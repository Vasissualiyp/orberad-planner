"""The plugin's settings: their schema and a reader that falls back to the defaults."""

from __future__ import annotations

import copy
import logging
import re
from collections.abc import Callable
from typing import Any

_COLOUR = "^#[0-9a-fA-F]{6}$"
_TEXT = {"type": "string", "default": ""}


def _file_only(rule: dict[str, Any]) -> dict[str, Any]:
    """A setting that picks a source, a directory or a harness, or gives agents more rights: the
    web page shows it read only and refuses to save it, and it is read from the config files."""
    return {**rule, "x-file-only": True}


def _restart(rule: dict[str, Any]) -> dict[str, Any]:
    """A setting the page may change: core gives a plugin its settings when the process starts,
    so a saved value counts from the next start, and the page says so."""
    return {**rule, "x-restart": True}


def _integer(low: int, high: int, default: int, title: str) -> dict[str, Any]:
    return {
        "type": "integer",
        "title": title,
        "minimum": low,
        "maximum": high,
        "default": default,
    }


def _string(title: str, **extra: Any) -> dict[str, Any]:
    return {"type": "string", "title": title, "default": "", **extra}


SCHEMA: dict[str, Any] = {
    "type": "object",
    "title": "Planner",
    "additionalProperties": False,
    "properties": {
        "tasks_source": _file_only(
            _string("Where tasks come from (empty: the first one available)")
        ),
        "calendar_source": _file_only(
            _string("Where the calendar comes from (empty: the first one available)")
        ),
        "week_start": _restart(_integer(0, 6, 1, "First day of the week (0 is Sunday)")),
        "agenda_days": _restart(_integer(1, 14, 3, "Days shown in the Agenda")),
        "hidden_calendars": {
            "x-restart": True,
            "type": "array",
            "title": "Calendars hidden on a new device",
            "items": {"type": "string"},
            "default": [],
        },
        "calendars": {
            "x-restart": True,
            "type": "object",
            "title": "Your names and colours for calendars",
            "additionalProperties": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string", "maxLength": 60},
                    "colour": {"type": "string", "pattern": _COLOUR},
                },
            },
            "default": {},
        },
        "on_end": {
            "x-restart": True,
            "type": "string",
            "title": "When an agent started from a task finishes",
            "enum": ["comment", "none"],
            "default": "comment",
        },
        "start_defaults": {
            "x-file-only": True,
            "type": "object",
            "title": "Start defaults",
            "additionalProperties": False,
            "properties": {"kind": _TEXT, "host": _TEXT, "cwd": _TEXT, "model": _TEXT},
            "default": {"kind": "", "host": "", "cwd": "", "model": ""},
        },
        "agent_tools": _file_only(
            {
                "type": "boolean",
                "title": "Let agents read every task, event and pin",
                "default": False,
            }
        ),
        "agent_emails": _file_only(
            {
                "type": "boolean",
                "title": "Show attendee e-mail addresses to agents",
                "default": False,
            }
        ),
        "agent_comments_per_hour": _file_only(
            _integer(0, 60, 6, "Task comments an agent may post per hour")
        ),
        "agent_comments_per_day": _restart(_integer(0, 50, 6, "End comments per agent per day")),
    },
}


def _valid(value: Any, schema: dict[str, Any]) -> bool:
    """The part of JSON Schema that SCHEMA uses."""
    kind = schema["type"]
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            return False
        return schema.get("minimum", value) <= value <= schema.get("maximum", value)
    if kind == "string":
        return (
            isinstance(value, str)
            and len(value) <= schema.get("maxLength", len(value))
            and ("enum" not in schema or value in schema["enum"])
            and (
                "pattern" not in schema or re.fullmatch(schema["pattern"][1:-1], value) is not None
            )
        )
    if kind == "array":
        return isinstance(value, list) and all(_valid(v, schema["items"]) for v in value)
    if not isinstance(value, dict):
        return False
    named = schema.get("properties", {})
    rest = schema.get("additionalProperties")
    return all(
        _valid(v, named[k]) if k in named else isinstance(rest, dict) and _valid(v, rest)
        for k, v in value.items()
    )


class Settings:
    """`files` reads a key from the config files alone; it serves the file-only settings, which the
    page's settings.json overlay must not change. Without it `view` serves everything."""

    def __init__(
        self,
        view: Any,
        log: logging.Logger | None = None,
        *,
        files: Callable[[str], Any] | None = None,
    ) -> None:
        self._view = view
        self._files = files
        self._log = log or logging.getLogger("orberad.planner")
        self._warned: set[str] = set()

    def get(self, key: str) -> Any:
        """The value, or the default; a value of the wrong type is warned about once."""
        schema = SCHEMA["properties"][key]
        default = copy.deepcopy(schema["default"])
        if self._files is not None and schema.get("x-file-only"):
            value = self._files(key)
        else:
            value = self._view.get(key, None)
        if value is None:
            return default
        if not _valid(value, schema):
            if key not in self._warned:
                self._warned.add(key)
                self._log.warning("setting %s has the wrong form, using the default", key)
            return default
        if key == "start_defaults":
            return {**default, **value}
        return copy.deepcopy(value)
