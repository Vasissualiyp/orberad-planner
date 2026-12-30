"""Status, Agenda, calendar and events. The functions without `req` also serve the command line."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from agentctl_core.kernel.errors import Refused

from ..data import calprefs
from ..data.agenda import due_split
from ..data.when import check_time, parse
from ..links.chips import chips_for, needs_you
from ..links.kinds import kinds
from ..links.pins import Pins
from ..sources.base import SourceError
from .common import ask, body, guard, rt

_SETTINGS = ("week_start", "agenda_days", "hidden_calendars", "on_end")
_MAX_DAYS = 14


def status(rt: Any) -> dict:
    return {
        "sources": rt.data.status(),
        "kinds": [
            {"kind": k.kind, "label": k.label, "token": k.token, "can_start": k.prompt is not None}
            for k in kinds(rt).values()
        ],
        "settings": {key: rt.settings.get(key) for key in _SETTINGS},
    }


def agents_of(rt: Any, fleet: Any, events: Sequence[dict], tasks: Sequence[dict]) -> dict:
    """{"event:<id>" | "task:<id>": [AgentChip]} for the rows that have agents. A link to a series
    counts for each of its occurrences."""
    out: dict[str, list[dict]] = {}
    series = [e["series"] for e in events if e.get("series")]
    found = chips_for(rt, fleet, "event", [*(e["id"] for e in events), *series])
    for event in events:
        chips = {c["ref"]: c for c in found.get(event.get("series") or "", [])}
        chips.update({c["ref"]: c for c in found.get(event["id"], [])})
        if chips:
            out[f"event:{event['id']}"] = list(chips.values())
    for ident, chips in chips_for(rt, fleet, "task", [t["id"] for t in tasks]).items():
        if chips:
            out[f"task:{ident}"] = chips
    return out


def pins_of(rt: Any, events: Sequence[dict], tasks: Sequence[dict]) -> dict[str, list[str]]:
    owners = Pins(rt).owners()
    keys = [f"task:{t['id']}" for t in tasks]
    for event in events:
        keys += [f"event:{event['id']}", f"event:{event.get('series')}"]
    return {key: owners[key] for key in keys if key in owners}


def _window(rt: Any, start: str | None, end: str | None, tz: str, days: int) -> tuple[str, str]:
    """The asked times, else today at 00:00 in `tz` for `days` days."""
    try:
        zone = ZoneInfo(tz)
    except (ValueError, OSError, KeyError):
        raise ValueError("tz: not a time zone") from None
    if start is None:
        today = datetime.fromtimestamp(rt.clock.now(), zone)
        start = today.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    check_time(start, field="from")
    if end is None:
        begin = datetime.fromisoformat(start)
        if begin.tzinfo is None:
            begin = begin.replace(tzinfo=zone)
        end = (begin + timedelta(days=days)).isoformat()
    check_time(end, field="to")
    return start, end


def _instant(value: str, zone: ZoneInfo) -> float:
    moment = datetime.fromisoformat(value)
    return (moment if moment.tzinfo else moment.replace(tzinfo=zone)).timestamp()


def agenda(
    rt: Any,
    backend: Any,
    *,
    start: str | None = None,
    end: str | None = None,
    tz: str = "UTC",
    days: int | None = None,
) -> dict:
    start, end = _window(rt, start, end, tz, days or rt.settings.get("agenda_days"))
    zone = ZoneInfo(tz)
    begin, stop = _instant(start, zone), _instant(end, zone)
    if not 0 < stop - begin <= _MAX_DAYS * 86400:
        raise ValueError(f"a window of at most {_MAX_DAYS} days")
    out: dict[str, Any] = {"calendars": [], "events": [], "due": [], "overdue": [], "missing": []}
    out["labels"] = []
    metas = []
    try:
        answer = rt.data.cal_list(start, end)
        out.update(calendars=answer["calendars"], events=answer["events"])
        metas.append(answer)
    except SourceError as error:
        if error.kind != "not_configured":
            raise
        out["missing"].append("calendar")
    try:
        answer = rt.data.tasks_list(limit=1000)
        out["labels"] = answer["labels"]  # the rows name their labels
        offset = int(datetime.fromtimestamp(begin, zone).utcoffset().total_seconds())
        out.update(due_split(answer["tasks"], begin, stop, rt.clock.now(), offset))
        metas.append(answer)
    except SourceError as error:
        if error.kind != "not_configured":
            raise
        out["missing"].append("tasks")
    if not metas:
        hint = rt.data.status()["calendar"]["hint"]
        return {"configured": False, "hint": hint, "missing": out["missing"]}
    fleet = backend.fleet()
    tasks = [*out["due"], *out["overdue"]]
    out["agents"] = agents_of(rt, fleet, out["events"], tasks)
    out["needs_you"] = needs_you(fleet)
    out["pins"] = pins_of(rt, out["events"], tasks)
    out["configured"] = True
    out["as_of"] = min(m["as_of"] for m in metas)
    stale = [m["stale"] for m in metas if "stale" in m]
    if stale:
        out["stale"] = stale[0]
    return out


def calendar(rt: Any, backend: Any, start: str, end: str, cals: Sequence[str] | None) -> dict:
    answer = rt.data.cal_list(start, end, cals=cals)
    fleet = backend.fleet()
    return {
        "configured": True,
        **answer,
        "agents": agents_of(rt, fleet, answer["events"], []),
        "pins": pins_of(rt, answer["events"], []),
    }


def _writable(rt: Any, event: dict) -> bool:
    """False only when its calendar is known to be read only."""
    start = event["start"]
    day = start[:10]
    after = (datetime.fromisoformat(day) + timedelta(days=2)).date().isoformat()
    try:
        calendars = rt.data.cal_list(day, after, limit=1)["calendars"]
    except (SourceError, ValueError):
        return True
    return not any(c["id"] == event["cal"] and c["readonly"] for c in calendars)


def event(rt: Any, backend: Any, id: str) -> dict:
    answer = rt.data.event_show(id)
    found = answer["event"]
    writable = _writable(rt, found)
    fleet = backend.fleet()
    pins = pins_of(rt, [found], [])
    return {
        "configured": True,
        **answer,
        "agents": agents_of(rt, fleet, [found], []).get(f"event:{found['id']}", []),
        "pins": list(dict.fromkeys(t for targets in pins.values() for t in targets)),
        "can": {
            "edit": writable and rt.data.supports("calendar", "edit"),
            "delete": writable and rt.data.supports("calendar", "delete"),
        },
    }


def get_status(req: Any) -> dict:
    return status(rt())


@guard("calendar")
def get_agenda(req: Any) -> dict:
    return agenda(
        rt(),
        req.app.backend,
        start=ask(req, "from"),
        end=ask(req, "to"),
        tz=ask(req, "tz", default="UTC"),
    )


@guard("calendar")
def get_calendar(req: Any) -> dict:
    start, end = ask(req, "from"), ask(req, "to")
    if start is None or end is None:
        raise ValueError("from and to are required")
    if parse(start) is None and len(start) != 10:
        raise ValueError("from: an ISO time or a date")
    cals = ask(req, "cals")
    return calendar(rt(), req.app.backend, start, end, cals.split(",") if cals else None)


@guard("calendar")
def get_event(req: Any) -> dict:
    return event(rt(), req.app.backend, req.params["id"])


@guard("calendar")
def add_event(req: Any) -> dict:
    fields = body(req, ("cal", "title", "start", "end", "all_day", "location", "description",
                        "dry_run"))  # fmt: skip
    dry_run = fields.pop("dry_run", False) is True
    return rt().data.event_add(fields, dry_run=dry_run)


@guard("calendar")
def edit_event(req: Any) -> dict:
    found = body(req, ("changes", "scope", "rev"), ("changes",))
    return rt().data.event_edit(
        req.params["id"], found["changes"], scope=found.get("scope"), rev=found.get("rev")
    )


@guard("calendar")
def delete_event(req: Any) -> dict:
    found = body(req, ("scope", "rev", "confirm"))
    if found.get("confirm") is not True:
        raise Refused("confirm_required", "say that the event is to be deleted")
    return rt().data.event_delete(req.params["id"], scope=found.get("scope"), rev=found.get("rev"))


@guard("calendar")
def sync_calendar(req: Any) -> dict:
    body(req, ())
    return rt().data.cal_sync()


@guard("calendar")
def set_calendar(req: Any) -> dict:
    """The person's own name and colour for a calendar; it works without a source."""
    found = body(req, ("name", "colour"))
    return calprefs.set_calendar(rt(), req.params["id"], found)
