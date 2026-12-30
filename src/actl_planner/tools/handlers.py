"""The four fleet tools. They run in `actl mcp`, where there is no backend."""

from __future__ import annotations

import functools
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from agentctl_core.agents.rates import take_named
from agentctl_core.kernel.errors import NotFound, Refused
from agentctl_core.model import ids

from .. import runtime
from ..data.text import clean_block
from ..links.kinds import kinds, parse_ref
from ..links.pins import Pins, live_targets
from ..links.store import Links
from ..links.watch import sendable
from ..sources.base import SourceError
from . import access, project

_NO_SOURCE = "The planner has no source on this machine."
_NOT_OWN = "You can only comment on a task a person gave to this agent."
_STAMP = re.compile(r"^(\s*\[\s*agent\b[^\]\n]*\])+\s*", re.IGNORECASE)
_ITEMS_MAX = 100


def _tool(fn: Callable) -> Callable:
    """Source and value errors become the tool's error result."""

    @functools.wraps(fn)
    def handler(args: dict, caller: Any) -> dict:
        try:
            return fn(runtime.current(), args, caller)
        except ValueError as error:
            raise Refused("bad_request", str(error)) from None
        except SourceError as error:
            if error.kind == "not_configured":
                raise Refused("unsupported", _NO_SOURCE) from None
            if error.kind == "not_found":
                raise NotFound("no such item") from None
            raise Refused(error.kind, error.message or "the source did not answer") from None

    return handler


def _need_source(rt: Any, kind: str) -> None:
    if rt.data.source_id(kind) is None:
        raise SourceError("not_configured")


def _sids(rt: Any, kind: str, id: str) -> list[str]:
    return [ids.sid(*ids.parse_ref(ref)) for ref in Links(rt).agents_of(kind, id)]


@_tool
def task(rt: Any, args: dict, caller: Any) -> dict:
    _need_source(rt, "tasks")
    if args.get("ref"):
        ident = parse_ref(args["ref"], rt, "task")["id"]
        access.require(rt, caller, "task", ident)
        return _one_task(rt, ident, args)
    access.require(rt, caller)
    answer = rt.data.tasks_list(
        q=args.get("query"),
        project=args.get("project"),
        due=args.get("due", "any"),
        limit=args.get("limit", 20),
    )
    names = {p["id"]: p["title"] for p in answer["projects"]}
    return {
        "tasks": project.task_rows(answer["tasks"], names),
        "total": answer["total"],
        "note": project.NOTE,
    }


def _one_task(rt: Any, ident: str, args: dict) -> dict:
    found = rt.data.task_show(ident, comments=args.get("comments", 5))["task"]
    names = rt.data.tasks_list(ids=[ident], done=True)
    projects = {p["id"]: p["title"] for p in names["projects"]}
    labels = {x["id"]: x["title"] for x in names["labels"]}
    return project.task_one(
        found,
        max_chars=args.get("max_chars", 12000),
        project=projects.get(found["project"], ""),
        labels=[labels.get(x, x) for x in found["labels"]],
        agents=_sids(rt, "task", ident),
        related=rt.agent_tools,
    )


@_tool
def task_comment(rt: Any, args: dict, caller: Any) -> dict:
    """The one write an agent has: a comment on its own task, whatever `agent_tools` says."""
    _need_source(rt, "tasks")
    ident = parse_ref(args["ref"], rt, "task")["id"]
    if not access.linked(rt, caller, "task", ident):
        raise Refused("not_yours", _NOT_OWN)
    text = sendable(clean_block(_STAMP.sub("", args["text"]), 2000)).strip()
    if not text:
        raise ValueError("text: nothing to say")
    most = rt.settings.get("agent_comments_per_hour")
    if most == 0:
        raise Refused("denied", "agents may not comment here")
    take_named("planner.comment", caller.ref, most, 3600)
    sid = ids.sid(*ids.parse_ref(caller.ref))
    made = rt.data.task_comment(ident, f"[agent {sid}] {text}")["comment"]
    return {"comment": {"id": made["id"], "at": made["at"]}}


@_tool
def event(rt: Any, args: dict, caller: Any) -> dict:
    _need_source(rt, "calendar")
    if args.get("ref"):
        ident = parse_ref(args["ref"], rt, "event")["id"]
        access.require(rt, caller, "event", ident)
        found = rt.data.event_show(ident)["event"]
        return project.event_one(
            found,
            emails=rt.settings.get("agent_emails"),
            agents=_sids(rt, "event", ident),
        )
    access.require(rt, caller)
    today = datetime.fromtimestamp(rt.clock.now(), UTC).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start = args.get("from") or today.isoformat()
    end = args.get("to") or (datetime.fromisoformat(start) + timedelta(days=7)).isoformat()
    cal = args.get("cal")
    answer = rt.data.cal_list(
        start,
        end,
        cals=[cal] if cal else None,
        q=args.get("query"),
        limit=args.get("limit", 50),
    )
    names = {c["id"]: c["name"] for c in answer["calendars"]}
    return {"events": project.event_rows(answer["events"], names), "note": project.NOTE}


def _registry(rt: Any) -> Any:
    backend = rt.backend()
    if backend is not None:
        return backend.groups()
    from agentctl_core import groups

    return groups.view()


def _target(registry: Any, wanted: str) -> str:
    """A group or project by id, else by name without case; a group before a project."""
    live = live_targets(registry)
    if wanted in live:
        return wanted
    for named in (registry.groups, registry.projects):
        same = [x.id for x in named if x.id in live and x.name.casefold() == wanted.casefold()]
        if len(same) == 1:
            return same[0]
    raise NotFound("no such group or project")


@_tool
def items(rt: Any, args: dict, caller: Any) -> dict:
    access.require(rt, caller)
    registry = _registry(rt)
    target = _target(registry, args["group"].strip())
    table = kinds(rt)
    out = []
    for kind, pinned in Pins(rt).of(target).items():
        if kind not in table:
            continue
        rows = pinned[: _ITEMS_MAX - len(out)]
        found = table[kind].resolve([r["id"] for r in rows])
        for row in rows:
            info = found.get(row["id"], {})
            out.append(
                {
                    "token": f"{table[kind].token}{row['id']}",
                    "kind": kind,
                    "title": info.get("title", ""),
                    "when": info.get("when"),
                    "state": info.get("state", "unknown"),
                }
            )
    return {"target": target, "items": out, "note": project.NOTE}
