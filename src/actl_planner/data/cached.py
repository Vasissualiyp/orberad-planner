"""Names of tasks and events taken from answers a source has cached."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from . import shapes
from .when import due_at, parse


def _answers(source: Any, kind: str) -> list[dict]:
    """Cached list and show answers, newest first."""
    found = [*source.cached(kind, "show"), *source.cached(kind, "list")]
    return sorted(found, key=lambda a: parse(a.get("as_of")) or 0.0, reverse=True)


def _task(row: dict, now: float) -> dict:
    due = due_at(row["due"])
    state = "done" if row["done"] else "overdue" if due is not None and due < now else "ok"
    return {"title": row["title"], "when": row["due"], "done": row["done"], "state": state}


def _ends(row: dict) -> float:
    """When an event is over; an all-day end is the midnight it ends at."""
    moment = parse(row["end"])
    if moment is not None:
        return moment
    day = due_at(row["end"])
    return 0.0 if day is None else day - 86399


def _event(row: dict, now: float) -> dict:
    return {
        "title": row["title"],
        "when": row["start"],
        "end": row["end"],
        "state": "past" if _ends(row) < now else "ok",
    }


def _rows(answer: dict, one: str, many: str) -> list:
    single = answer.get(one)
    rows = answer.get(many)
    return ([single] if single else []) + (rows if isinstance(rows, list) else [])


def titles(source: Any, kind: str, ids: Sequence[str], now: float) -> dict[str, dict]:
    wanted = set(ids)
    one, many, shape, info = (
        ("task", "tasks", shapes.task_row, _task)
        if kind == "tasks"
        else ("event", "events", shapes.event_row, _event)
    )
    found: dict[str, dict] = {}
    series: dict[str, dict[str, dict]] = {}  # series id -> occurrence id -> row
    for answer in _answers(source, kind):
        for row in filter(None, map(shape, _rows(answer, one, many))):
            if row["id"] in wanted and row["id"] not in found:
                found[row["id"]] = info(row, now)
            if row.get("series") in wanted:
                series.setdefault(row["series"], {}).setdefault(row["id"], row)
    for ident, rows in series.items():
        ordered = sorted(rows.values(), key=_ends)
        ahead = [r for r in ordered if _ends(r) >= now]
        found[ident] = info(ahead[0] if ahead else ordered[-1], now)
    return found
