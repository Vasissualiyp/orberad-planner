"""The one way the rest of the plugin reads and writes tasks and events.

Reads are normalised by `shapes` and carry "as_of", "source" and, when old, "stale". Writes are
checked here before anything is asked of the source (ValueError with one line), and raise
SourceError like reads. Every method raises SourceError("not_configured") without a source.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agentctl_core.kernel.clock import iso

from ..sources import registry
from ..sources.base import SourceError
from . import cached, calprefs, checks, shapes
from .when import check_window, parse

DUE = ("any", "overdue", "today", "7d", "none")


class Data:
    def __init__(self, rt: Any) -> None:
        self._rt = rt

    def status(self) -> dict:
        return registry.describe(self._rt)

    def source_id(self, kind: str) -> str | None:
        source = registry.active(self._rt, kind)
        return None if source is None else source.id

    def supports(self, kind: str, verb: str) -> bool:
        source = registry.active(self._rt, kind)
        return source is not None and source.supports(kind, verb)

    def _source(self, kind: str) -> Any:
        source = registry.active(self._rt, kind)
        if source is None:
            raise SourceError("not_configured", registry.hint(kind))
        return source

    def _read(self, kind: str, verb: str, params: dict, **options: Any) -> tuple[dict, dict]:
        """The envelope, and what every read answers about it."""
        source = self._source(kind)
        answer = source.call(kind, verb, params, **options)
        as_of = answer.get("as_of")
        meta: dict[str, Any] = {
            "as_of": as_of if parse(as_of) is not None else iso(clock=self._rt.clock),
            "source": source.id,
        }
        stale = answer.get("stale")
        if isinstance(stale, dict):
            meta["stale"] = {"since": stale.get("since"), "error": stale.get("error")}
        return answer, meta

    def _write(
        self, kind: str, verb: str, params: dict, *, rev: str | None = None, dry_run: bool = False
    ) -> dict:
        answer = self._source(kind).call(
            kind, verb, params, write=True, if_rev=rev, dry_run=dry_run
        )
        if not dry_run:
            self._rt.changed(kind, **({"id": params["id"]} if "id" in params else {}))
        return answer

    # tasks

    def tasks_list(
        self,
        *,
        q: str | None = None,
        project: str | None = None,
        label: str | None = None,
        due: str = "any",
        done: bool = False,
        ids: Sequence[str] | None = None,
        limit: int = 200,
        cursor: str | None = None,
    ) -> dict:
        if due not in DUE:
            raise ValueError(f"due: one of {', '.join(DUE)}")
        params: dict[str, Any] = {"due": due, "done": bool(done)}
        params["limit"] = checks.number(limit, "limit", 1, 1000)
        if q:
            params["q"] = checks.line(q, "q", 200)
        for key, value in (("project", project), ("label", label)):
            if value:
                params[key] = checks.ident(value, key)
        if ids is not None:
            if len(ids) > 200:
                raise ValueError("ids: at most 200")
            params["ids"] = [checks.ident(i, "ids") for i in ids]
        if cursor:
            params["cursor"] = str(cursor)
        answer, meta = self._read("tasks", "list", params)
        tasks = shapes.rows(answer.get("tasks"), shapes.task_row, 1000)
        total, cursor_next = answer.get("total"), answer.get("next")
        return {
            "tasks": tasks,
            "projects": shapes.rows(answer.get("projects"), shapes.project, 1000),
            "labels": shapes.rows(answer.get("labels"), shapes.label, 1000),
            "next": cursor_next if isinstance(cursor_next, str) and cursor_next else None,
            "total": total if isinstance(total, int) else len(tasks),
            "truncated": answer.get("truncated") is True,
            **meta,
        }

    def _task(self, id: str, comments: int, fresh: bool) -> tuple[dict, dict, dict]:
        """(normalised task, the source's own object, meta)"""
        params = {
            "id": checks.ident(id, "id"),
            "comments": checks.number(comments, "comments", 0, 20),
        }
        answer, meta = self._read("tasks", "show", params, fresh=fresh)
        task = shapes.task_full(answer.get("task"))
        if task is None:
            raise SourceError("upstream", "the answer holds no task")
        return task, answer["task"], meta

    def task_show(self, id: str, *, comments: int = 5, fresh: bool = False) -> dict:
        task, _, meta = self._task(id, comments, fresh)
        return {"task": task, **meta}

    def task_add(self, fields: dict, *, dry_run: bool = False) -> dict:
        params = checks.new_task(fields)
        answer = self._write("tasks", "add", params, dry_run=dry_run)
        if dry_run:
            return {
                "dry_run": True,
                "preview": checks.preview(answer),
                "task": _unsaved(answer.get("task"), shapes.task_row),
            }
        return {"task": _made(answer.get("task"), shapes.task_row, "task")}

    def task_edit(self, id: str, changes: dict, *, rev: str | None = None) -> dict:
        wanted = checks.task_changes(changes)
        task, raw, _ = self._task(id, 0, True)
        titles = self._label_titles(id, task) if "labels" in wanted else {}
        old = {**task, "labels": [titles.get(x, x) for x in task["labels"]]}
        differs = {
            key: value
            for key, value in wanted.items()
            if (sorted(value) != sorted(old[key]) if key == "labels" else value != old[key])
        }
        if not differs:
            _same_rev(rev, task["rev"])
            return {"task": shapes.task_row(raw), "undo": {"changes": {}, "rev": task["rev"]}}
        params = {"id": task["id"], **differs}
        answer = self._write("tasks", "edit", params, rev=rev or task["rev"] or None)
        row = _made(answer.get("task"), shapes.task_row, "task")
        undo = checks.undo_values(differs, old, raw)
        return {"task": row, "undo": {"changes": undo, "rev": row["rev"]}}

    def _label_titles(self, id: str, task: dict) -> dict[str, str]:
        """A task carries label ids, an edit takes titles."""
        if not task["labels"]:
            return {}
        listed = self.tasks_list(ids=[id], done=True)
        return {label["id"]: label["title"] for label in listed["labels"]}

    def task_done(self, id: str, done: bool, *, rev: str | None = None) -> dict:
        if not isinstance(done, bool):
            raise ValueError("done: true or false")
        params = {"id": checks.ident(id, "id"), "done": done}
        answer = self._write("tasks", "done", params, rev=rev)
        row = _made(answer.get("task"), shapes.task_row, "task")
        return {"task": row, "undo": {"done": not done, "rev": row["rev"]}}

    def task_comment(self, id: str, text: str) -> dict:
        params = {"id": checks.ident(id, "id"), "text": checks.block(text, "text", 4000, least=1)}
        answer = self._write("tasks", "comment", params)
        return {"comment": _made(answer.get("comment"), shapes.comment, "comment")}

    # calendar

    def cal_list(
        self,
        start: str,
        end: str,
        *,
        cals: Sequence[str] | None = None,
        q: str | None = None,
        limit: int = 500,
    ) -> dict:
        check_window(start, end)
        params: dict[str, Any] = {
            "from": start,
            "to": end,
            "limit": checks.number(limit, "limit", 1, 2000),
        }
        if cals is not None:
            params["cals"] = [checks.ident(c, "cals") for c in cals]
        if q:
            params["q"] = checks.line(q, "q", 200)
        answer, meta = self._read("calendar", "list", params)
        synced = answer.get("synced_at")
        return {
            "calendars": self._calendars(answer.get("calendars")),
            "events": shapes.rows(answer.get("events"), shapes.event_row, params["limit"]),
            "synced_at": synced if parse(synced) is not None else None,
            "truncated": answer.get("truncated") is True,
            **meta,
        }

    def _calendars(self, raw: Any) -> list[dict]:
        rows = [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []
        order = sorted(str(r.get("id")) for r in rows)
        prefs = self._rt.settings.get("calendars")
        hidden = self._rt.settings.get("hidden_calendars")
        chosen = calprefs.read(self._rt)
        found = (
            shapes.calendar(r, prefs, hidden, order.index(str(r.get("id"))), chosen) for r in rows
        )
        return [c for c in found if c is not None]

    def _event(self, id: str, fresh: bool) -> tuple[dict, dict, dict]:
        answer, meta = self._read("calendar", "show", {"id": checks.ident(id, "id")}, fresh=fresh)
        event = shapes.event_full(answer.get("event"))
        if event is None:
            raise SourceError("upstream", "the answer holds no event")
        return event, answer["event"], meta

    def event_show(self, id: str, *, fresh: bool = False) -> dict:
        event, _, meta = self._event(id, fresh)
        return {"event": event, **meta}

    def event_add(self, fields: dict, *, dry_run: bool = False) -> dict:
        params = checks.new_event(fields)
        answer = self._write("calendar", "add", params, dry_run=dry_run)
        if dry_run:
            return {
                "dry_run": True,
                "preview": checks.preview(answer),
                "event": _unsaved(answer.get("event"), shapes.event_row),
            }
        return {"event": _made(answer.get("event"), shapes.event_row, "event")}

    def event_edit(
        self,
        id: str,
        changes: dict,
        *,
        scope: str | None = None,
        rev: str | None = None,
        dry_run: bool = False,
    ) -> dict:
        wanted = checks.event_changes(changes)
        scope = checks.scope(scope)
        event, raw, _ = self._event(id, True)
        differs = {k: v for k, v in wanted.items() if v != event[k]}
        if not differs:
            _same_rev(rev, event["rev"])
            undo = {"changes": {}, "scope": scope, "rev": event["rev"]}
            return {"event": shapes.event_row(raw), "undo": undo}
        checks.event_times({**event, **differs})
        if "all_day" in differs:  # the three only make sense together
            differs = {**differs, **{k: {**event, **differs}[k] for k in ("start", "end")}}
        params = {"id": event["id"], **differs}
        if scope:
            params["scope"] = scope
        answer = self._write(
            "calendar", "edit", params, rev=rev or event["rev"] or None, dry_run=dry_run
        )
        if dry_run:
            return {"dry_run": True, "preview": checks.preview(answer)}
        row = _made(answer.get("event"), shapes.event_row, "event")
        undo = checks.undo_values(differs, event, raw)
        return {"event": row, "undo": {"changes": undo, "scope": scope, "rev": row["rev"]}}

    def event_delete(self, id: str, *, scope: str | None = None, rev: str | None = None) -> dict:
        params = {"id": checks.ident(id, "id")}
        if checks.scope(scope):
            params["scope"] = scope
        self._write("calendar", "delete", params, rev=rev)
        return {"deleted": params["id"]}

    def cal_sync(self) -> dict:
        synced = self._write("calendar", "sync", {}).get("synced_at")
        return {"synced_at": synced if parse(synced) is not None else None}

    # titles

    def titles(self, kind: str, ids: Sequence[str]) -> dict[str, dict]:
        """Names of items from what is cached already; the source is never asked.

        `kind` is "task" or "event" (or "tasks", "calendar"). Unknown ids are left out; an id of a
        series of events answers for its next occurrence."""
        kind = {"task": "tasks", "event": "calendar"}.get(kind, kind)
        source = registry.active(self._rt, kind)
        if source is None:
            return {}
        return cached.titles(source, kind, ids, self._rt.clock.now())


def _made(raw: Any, shape: Any, what: str) -> dict:
    row = shape(raw)
    if row is None:
        raise SourceError("upstream", f"the answer holds no {what}")
    return row


def _unsaved(raw: Any, shape: Any) -> dict | None:
    """A previewed object has no id yet."""
    row = shape({**raw, "id": "preview"}) if isinstance(raw, dict) else None
    return None if row is None else {**row, "id": ""}


def _same_rev(wanted: str | None, current: str) -> None:
    if wanted and wanted != current:
        raise SourceError("lock", "changed elsewhere", current_rev=current)
