"""One function for each subcommand: (the route-shaped answer, how to print it)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from agentctl_core.agents import rails
from agentctl_core.model.codec import to_dict

from .. import runtime
from ..links import start as starting
from ..links.kinds import parse_ref
from ..links.pins import Pins
from ..web import link_routes, plan_routes, task_routes
from ..web.common import not_configured
from . import render


class Usage(Exception):
    pass


def _backend(rt: Any) -> Any:
    backend = rt.backend()
    if backend is None:
        raise Usage("agents cannot be reached here")
    return backend


def _local(rt: Any) -> datetime:
    return datetime.fromtimestamp(rt.clock.now()).astimezone()


def _configured(rt: Any, kind: str, work: Callable[[], dict]) -> dict:
    """A read without a source answers like the web: not an error."""
    if rt.data.source_id(kind) is None:
        return not_configured(kind)
    return work()


def status(rt: Any, args: Any) -> tuple[dict, Callable]:
    return plan_routes.status(rt), render.status


def agenda(rt: Any, args: Any) -> tuple[dict, Callable]:
    start = args.start
    if start is None:
        start = _local(rt).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    return plan_routes.agenda(rt, _backend(rt), start=start, days=args.days), render.agenda


def cal(rt: Any, args: Any) -> tuple[dict, Callable]:
    midnight = _local(rt).replace(hour=0, minute=0, second=0, microsecond=0)
    start = args.start or midnight.isoformat()
    end = args.end or (datetime.fromisoformat(start) + timedelta(days=7)).isoformat()
    work = lambda: plan_routes.calendar(rt, _backend(rt), start, end, args.cals)  # noqa: E731
    return _configured(rt, "calendar", work), render.events


def _given(args: Any, *names: str) -> dict:
    return {n: getattr(args, n) for n in names if getattr(args, n) not in (None, False)}


def _one_id(words: list[str], what: str) -> str:
    if len(words) != 1:
        raise Usage(f"give one {what} id")
    return words[0]


def _confirmed(args: Any, question: str) -> bool:
    if args.yes:
        return True
    if not sys.stdin.isatty():
        raise Usage("add --yes: there is no terminal to ask on")
    print(f"{question} [y/N] ", end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().strip().lower() in ("y", "yes")


def event(rt: Any, args: Any) -> tuple[dict, Callable]:
    verb, rest = args.words[0], args.words[1:]
    fields = _given(args, "title", "start", "end", "location")
    if args.all_day:
        fields["all_day"] = True
    if verb == "add":
        if rest:
            raise Usage("event add takes options only")
        if args.cal:
            fields["cal"] = args.cal
        return rt.data.event_add(fields, dry_run=args.dry_run), render.written
    if verb == "edit":
        ident = _one_id(rest, "event")
        answer = rt.data.event_edit(ident, fields, scope=args.scope, dry_run=args.dry_run)
        return answer, render.written
    if verb == "delete":
        ident = _one_id(rest, "event")
        if not _confirmed(args, f"Delete the event {ident}?"):
            raise Usage("not deleted")
        return rt.data.event_delete(ident, scope=args.scope), render.written
    ident = _one_id(args.words, "event")
    work = lambda: plan_routes.event(rt, _backend(rt), ident)  # noqa: E731
    return _configured(rt, "calendar", work), render.event


def sync(rt: Any, args: Any) -> tuple[dict, Callable]:
    return rt.data.cal_sync(), render.written


def tasks(rt: Any, args: Any) -> tuple[dict, Callable]:
    query = _given(args, "q", "project", "label")
    work = lambda: task_routes.tasks(  # noqa: E731
        rt,
        _backend(rt),
        linked=args.linked,
        limit=args.limit,
        due=args.due,
        done=args.done,
        **query,
    )
    return _configured(rt, "tasks", work), render.tasks


def _task_fields(args: Any) -> dict:
    fields = _given(args, "title", "project", "due", "priority", "labels")
    if args.no_due:
        fields["due"] = None
    return fields


def task(rt: Any, args: Any) -> tuple[dict, Callable]:
    verb, rest = args.words[0], args.words[1:]
    if verb == "add":
        fields = _task_fields(args)
        text = " ".join(rest)
        if text:
            fields["magic" if args.magic else "title"] = text
        return rt.data.task_add(fields, dry_run=args.dry_run), render.written
    if verb == "edit":
        return rt.data.task_edit(_one_id(rest, "task"), _task_fields(args)), render.written
    if verb == "done":
        return rt.data.task_done(_one_id(rest, "task"), not args.undo), render.written
    if verb == "comment":
        if len(rest) < 2:
            raise Usage("task comment ID TEXT... (or - to read the text)")
        text = sys.stdin.read().strip() if rest[1:] == ["-"] else " ".join(rest[1:])
        return rt.data.task_comment(rest[0], text), render.written
    ident = _one_id(args.words, "task")
    work = lambda: task_routes.task(rt, _backend(rt), ident, comments=args.comments)  # noqa: E731
    return _configured(rt, "tasks", work), render.task


def start(rt: Any, args: Any) -> tuple[dict, Callable]:
    item = parse_ref(args.token, rt)
    overrides = _given(args, "kind", "cwd", "host", "model", "name", "group", "note")
    if args.no_comment:
        overrides["on_end"] = "none"
    if args.dry_run:
        return link_routes.plan_start(rt, _backend(rt), item, overrides), render.plan
    return to_dict(starting.start(rt, item, overrides, rails.cli_actor())), render.started


def link(rt: Any, args: Any) -> tuple[dict, Callable]:
    refs = [parse_ref(t, rt) for t in args.tokens]
    change = {"agent": args.agent, "rm" if args.rm else "add": refs}
    return link_routes.change_links(rt, change, by="cli"), render.written


def items(rt: Any, args: Any) -> tuple[dict, Callable]:
    backend = _backend(rt)
    if args.target:
        return link_routes.item_target(rt, backend, args.target), render.target
    return Pins(rt).summary(backend.groups()), render.summary


def _pins(rt: Any, args: Any, op: str) -> tuple[dict, Callable]:
    refs = [parse_ref(t, rt) for t in args.tokens]
    if args.series:
        refs = [{**ref, "series": True} for ref in refs]
    found = {"op": op, "items": refs}
    if op == "move":
        found.update(to=args.to, copy=args.copy)
    return link_routes.change_items(rt, _backend(rt), args.target, found, by="cli"), render.written


ACTIONS: dict[str, Callable] = {
    "status": status,
    "agenda": agenda,
    "cal": cal,
    "event": event,
    "sync": sync,
    "tasks": tasks,
    "task": task,
    "start": start,
    "link": link,
    "items": items,
    "pin": lambda rt, args: _pins(rt, args, "add"),
    "unpin": lambda rt, args: _pins(rt, args, "rm"),
    "move-items": lambda rt, args: _pins(rt, args, "move"),
}


def run(args: Any) -> tuple[dict, Callable]:
    return ACTIONS[args.action](runtime.current(), args)
