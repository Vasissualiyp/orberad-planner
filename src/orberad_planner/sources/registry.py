"""Which source serves tasks, and which the calendar."""

from __future__ import annotations

from typing import Any

from .base import VERBS

_SETTING = {"tasks": "tasks_source", "calendar": "calendar_source"}
_HINT = "Connect your assistant to see your {} (in config.toml, see the README)."
_WHAT = {"tasks": "tasks", "calendar": "calendar"}


def active(rt: Any, kind: str) -> Any | None:
    """The named source, or the first available one when no name is set."""
    wanted = rt.settings.get(_SETTING[kind])
    for source in rt.items("planner.sources"):
        if kind not in source.kinds:
            continue
        if source.id == wanted or (not wanted and source.available(kind)):
            return source
    return None


def hint(kind: str) -> str:
    return _HINT.format(_WHAT[kind])


def _status(rt: Any, kind: str) -> dict[str, Any]:
    source = active(rt, kind)
    configured = source is not None and source.available(kind)
    healthy = getattr(source, "healthy", None)
    return {
        "id": None if source is None else source.id,
        "label": "" if source is None else source.label,
        "configured": configured,
        "ok": configured and (healthy is None or healthy(kind)),
        "verbs": [v for v in VERBS[kind] if configured and source.supports(kind, v)],
        "hint": "" if configured else hint(kind),
    }


def describe(rt: Any) -> dict[str, Any]:
    """{"tasks": SourceStatus, "calendar": SourceStatus}"""
    return {kind: _status(rt, kind) for kind in _SETTING}
