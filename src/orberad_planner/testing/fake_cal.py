"""The area `cal` over the synthetic data, as a bridge fake area module."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import fake_state
from .fake_state import failure

VERBS: dict[str, dict[str, Any]] = {
    "list": {"ttl": 120},
    "show": {"ttl": 60},
    "add": {"write": True},
    "edit": {"write": True},
    "delete": {"write": True},
    "sync": {"write": True},
}
FULL_ONLY = (
    "description",
    "organizer",
    "attendees",
    "url",
    "conference",
    "categories",
    "rrule_text",
)
EDITABLE = ("title", "start", "end", "all_day", "location", "description")


def handle(verb: str, request: dict[str, Any], upload: bytes | None = None) -> dict[str, Any]:
    if verb not in VERBS:
        raise failure("unsupported", f"unknown verb cal.{verb}")
    if VERBS[verb].get("write") and not request.get("write"):
        raise failure("usage", "a write needs write: true")
    params = request.get("params") or {}
    with fake_state.locked("cal"):
        state = fake_state.load("cal")
        answer = _VERB[verb](state, params, request)
        if VERBS[verb].get("write") and not request.get("dry_run"):
            fake_state.save("cal", state)
    return {"ok": True, "v": 1, "as_of": fake_state.now(), **answer}


def _zone(request: dict) -> ZoneInfo:
    return ZoneInfo((request.get("client") or {}).get("tz") or "UTC")


def _instant(value: str, zone: ZoneInfo) -> datetime:
    """A date is midnight in the person's zone."""
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), datetime.min.time(), zone)
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _row(event: dict) -> dict:
    row = {k: v for k, v in event.items() if k not in FULL_ONLY}
    row["has_description"] = bool(event["description"])
    row["attendees_n"] = len(event["attendees"])
    return row


def _full(event: dict) -> dict:
    return {
        **event,
        "has_description": bool(event["description"]),
        "attendees_n": len(event["attendees"]),
    }


def _list(state: dict, params: dict, request: dict) -> dict:
    zone = _zone(request)
    try:
        start, end = _instant(params["from"], zone), _instant(params["to"], zone)
    except (KeyError, ValueError, TypeError) as error:
        raise failure("usage", "from and to are ISO times") from error
    if not start < end <= start + timedelta(days=62):
        raise failure("usage", "the window is at most 62 days")
    cals, query = params.get("cals"), (params.get("q") or "").lower()
    events = [
        e
        for e in state["events"]
        if _instant(e["end"], zone) > start
        and _instant(e["start"], zone) < end
        and (cals is None or e["cal"] in cals)
        and query in e["title"].lower()
    ]
    events.sort(key=lambda e: (_instant(e["start"], zone), e["id"]))
    limit = min(int(params.get("limit", 500)), 2000)
    return {
        "calendars": state["calendars"],
        "events": [_row(e) for e in events[:limit]],
        "synced_at": state["synced_at"],
        "truncated": len(events) > limit,
    }


def _find(state: dict, ident: Any) -> dict:
    """An occurrence by its id, or a series by its id (its next occurrence)."""
    for event in state["events"]:
        if event["id"] == ident:
            return event
    series = [e for e in state["events"] if ident and e["series"] == ident]
    if not series:
        raise failure("not_found", f"no event {ident}")
    current = _instant(fake_state.now(), ZoneInfo("UTC"))
    ahead = [e for e in series if _instant(e["end"], ZoneInfo("UTC")) > current]
    return ahead[0] if ahead else series[-1]


def _show(state: dict, params: dict, request: dict) -> dict:
    return {"event": _full(_find(state, params.get("id")))}


def _writable(state: dict, cal: str) -> None:
    calendar = next((c for c in state["calendars"] if c["id"] == cal), None)
    if calendar is None:
        raise failure("not_found", f"no calendar {cal}")
    if calendar["readonly"]:
        raise failure("forbidden", "Read-only calendar")


def _default_end(start: str) -> str:
    if len(start) == 10:
        return (date.fromisoformat(start) + timedelta(days=1)).isoformat()
    return (datetime.fromisoformat(start) + timedelta(hours=1)).isoformat()


def _add(state: dict, params: dict, request: dict) -> dict:
    if not params.get("title") or not params.get("start") or not params.get("cal"):
        raise failure("usage", "an event needs a calendar, a title and a start")
    _writable(state, params["cal"])
    start = params["start"]
    number = 1 + sum(e["id"].startswith("new-") for e in state["events"])
    event = {
        "id": f"new-{number}",
        "series": None,
        "cal": params["cal"],
        "title": params["title"],
        "start": start,
        "end": params.get("end") or _default_end(start),
        "all_day": len(start) == 10,
        "tz": "",
        "location": params.get("location", ""),
        "recurring": False,
        "status": "confirmed",
        "updated": fake_state.now(),
        "rev": "r1",
        "description": params.get("description", ""),
        "organizer": None,
        "attendees": [],
        "url": "",
        "conference": "",
        "categories": [],
        "rrule_text": "",
    }
    if request.get("dry_run"):
        preview = f"Add event '{event['title']}' on {start}"
        return {"dry_run": True, "preview": preview, "event": {**_row(event), "id": ""}}
    state["events"].append(event)
    return {"event": _row(event)}


def _targets(state: dict, params: dict, request: dict) -> tuple[dict, list[dict]]:
    """The event named and every occurrence the write applies to, after the checks."""
    event = _find(state, params.get("id"))
    _writable(state, event["cal"])
    scope = params.get("scope")
    if event["recurring"] and scope not in ("one", "all"):
        raise failure("usage", "choose this event or all events")
    fake_state.check_rev(event, request)
    if scope == "all" and event["series"]:
        return event, [e for e in state["events"] if e["series"] == event["series"]]
    return event, [event]


def _shifted(value: str, old: str, new: str) -> str:
    """`value` moved by what turned `old` into `new`."""
    if len(value) == 10:
        delta = date.fromisoformat(new[:10]) - date.fromisoformat(old[:10])
        return (date.fromisoformat(value) + delta).isoformat()
    delta = datetime.fromisoformat(new) - datetime.fromisoformat(old)
    return (datetime.fromisoformat(value) + delta).isoformat()


def _edit(state: dict, params: dict, request: dict) -> dict:
    changes = {k: params[k] for k in EDITABLE if k in params}
    if not changes:
        raise failure("usage", "nothing to change")
    event, targets = _targets(state, params, request)
    if request.get("dry_run"):
        return {"dry_run": True, "preview": f"Edit event '{event['title']}'", "event": _row(event)}
    before = dict(event)
    for target in targets:
        for key, value in changes.items():
            times = key in ("start", "end") and len(value) == len(before[key])
            if times and target is not event:
                target[key] = _shifted(target[key], before[key], value)
            else:
                target[key] = value
        target["all_day"] = len(target["start"]) == 10
        fake_state.touch(target)
    return {"event": _row(event)}


def _delete(state: dict, params: dict, request: dict) -> dict:
    event, targets = _targets(state, params, request)
    if request.get("dry_run"):
        preview = f"Delete event '{event['title']}' on {event['start'][:10]}"
        return {"dry_run": True, "preview": preview}
    state["events"] = [e for e in state["events"] if e not in targets]
    return {"deleted": params["id"]}


def _sync(state: dict, params: dict, request: dict) -> dict:
    if not request.get("dry_run"):
        state["synced_at"] = fake_state.now()
    return {"synced_at": state["synced_at"]}


_VERB = {
    "list": _list,
    "show": _show,
    "add": _add,
    "edit": _edit,
    "delete": _delete,
    "sync": _sync,
}
