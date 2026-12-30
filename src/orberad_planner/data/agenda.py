"""Which tasks belong to a window of the Agenda. Pure."""

from __future__ import annotations

from .when import due_at


def due_split(
    tasks: list[dict], start: float, end: float, now: float, tz_offset_s: int = 0
) -> dict[str, list[dict]]:
    """{"due": tasks due in [start, end), "overdue": open tasks past due}, both by due time."""
    dated = [(due_at(t.get("due"), tz_offset_s), t) for t in tasks]
    ordered = sorted(((at, t) for at, t in dated if at is not None), key=lambda pair: pair[0])
    return {
        "due": [t for at, t in ordered if start <= at < end],
        "overdue": [t for at, t in ordered if at < now and not t.get("done")],
    }
