"""The area `tasks` over the synthetic data, as a bridge fake area module."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import fake_state
from .fake_state import failure

VERBS: dict[str, dict[str, Any]] = {
    "list": {"ttl": 60},
    "show": {"ttl": 30},
    "add": {"write": True},
    "edit": {"write": True},
    "done": {"write": True},
    "comment": {"write": True},
}
FULL_ONLY = ("description", "description_html", "comments", "related", "attachments", "created")


def handle(verb: str, request: dict[str, Any], upload: bytes | None = None) -> dict[str, Any]:
    if verb not in VERBS:
        raise failure("unsupported", f"unknown verb tasks.{verb}")
    if VERBS[verb].get("write") and not request.get("write"):
        raise failure("usage", "a write needs write: true")
    params = request.get("params") or {}
    with fake_state.locked("tasks"):
        state = fake_state.load("tasks")
        answer = _VERB[verb](state, params, request)
        if VERBS[verb].get("write") and not request.get("dry_run"):
            fake_state.save("tasks", state)
    return {"ok": True, "v": 1, "as_of": fake_state.now(), **answer}


def _row(task: dict[str, Any]) -> dict[str, Any]:
    row = {k: v for k, v in task.items() if k not in FULL_ONLY}
    row["has_description"] = bool(task.get("description") or task.get("description_html"))
    return row


def _find(state: dict, ident: Any) -> dict:
    for task in state["tasks"]:
        if task["id"] == ident:
            return task
    raise failure("not_found", f"no task {ident}")


def _zone(request: dict) -> ZoneInfo:
    return ZoneInfo((request.get("client") or {}).get("tz") or "UTC")


def _due_matches(task: dict, due: str, request: dict) -> bool:
    value = task["due"]
    if due == "none":
        return value is None
    if value is None:
        return False
    zone = _zone(request)
    current = datetime.fromisoformat(fake_state.now()).astimezone(zone)
    if len(value) == 10:
        day, past = date.fromisoformat(value), date.fromisoformat(value) < current.date()
    else:
        instant = datetime.fromisoformat(value).astimezone(zone)
        day, past = instant.date(), instant < current
    if due == "overdue":
        return past
    last = current.date() + timedelta(days=0 if due == "today" else 6)
    return current.date() <= day <= last


def _list(state: dict, params: dict, request: dict) -> dict:
    due = params.get("due", "any")
    query = (params.get("q") or "").lower()
    ids = params.get("ids")

    def wanted(task: dict) -> bool:
        return (
            (bool(params.get("done")) or not task["done"])
            and (ids is None or task["id"] in ids)
            and query in task["title"].lower()
            and params.get("project") in (None, task["project"])
            and (params.get("label") is None or params["label"] in task["labels"])
            and (due == "any" or _due_matches(task, due, request))
        )

    rows = [_row(t) for t in state["tasks"] if wanted(t)]
    limit = min(int(params.get("limit", 200)), 1000)
    start = int(params.get("cursor") or 0)
    return {
        "tasks": rows[start : start + limit],
        "projects": state["projects"],
        "labels": state["labels"],
        "next": str(start + limit) if start + limit < len(rows) else None,
        "total": len(rows),
        "truncated": False,
    }


def _show(state: dict, params: dict, request: dict) -> dict:
    task = _find(state, params.get("id"))
    count = int(params.get("comments", 5))
    full = {**task, "has_description": _row(task)["has_description"]}
    full["comments"] = task["comments"][-count:] if count else []
    return {"task": full}


def _project_id(state: dict, ident: Any) -> str | None:
    if ident is None or any(p["id"] == ident for p in state["projects"]):
        return ident
    raise failure("not_found", f"no project {ident}")


def _label_ids(state: dict, titles: list[str]) -> list[str]:
    found = []
    for title in titles:
        match = next((x for x in state["labels"] if x["title"].lower() == title.lower()), None)
        if match is None:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "label"
            match = {"id": f"l-{slug}", "title": title, "colour": ""}
            state["labels"].append(match)
        found.append(match["id"])
    return found


def _quick_add(state: dict, line: str) -> dict:
    """`Title *label +project !2 2030-03-20` (also today and tomorrow)."""
    words, labels, project, priority, due = [], [], "inbox", 0, None
    today = date.fromisoformat(fake_state.now()[:10])
    for word in line.split():
        if word.startswith("*") and len(word) > 1:
            labels.append(word[1:])
        elif word.startswith("+") and len(word) > 1:
            name = word[1:].lower()
            project = next(
                (p["id"] for p in state["projects"] if p["title"].lower() == name), project
            )
        elif re.fullmatch(r"![1-5]", word):
            priority = int(word[1])
        elif word in ("today", "tomorrow"):
            due = (today + timedelta(days=word == "tomorrow")).isoformat()
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", word):
            due = word
        else:
            words.append(word)
    return {
        "title": " ".join(words),
        "labels": labels,
        "project": project,
        "priority": priority,
        "due": due,
    }


def _add(state: dict, params: dict, request: dict) -> dict:
    fields = _quick_add(state, params["magic"]) if params.get("magic") else dict(params)
    if not fields.get("title"):
        raise failure("usage", "a task needs a title")
    number = 1 + max(int(t["id"][1:]) for t in state["tasks"])
    task = {
        "id": f"t{number}",
        "title": fields["title"],
        "done": False,
        "due": fields.get("due"),
        "start": None,
        "end": None,
        "priority": fields.get("priority", 0),
        "project": _project_id(state, fields.get("project") or "inbox"),
        "labels": _label_ids(state, fields.get("labels") or []),
        "percent": 0,
        "repeat": None,
        "checklist": None,
        "updated": fake_state.now(),
        "rev": "r1",
        "url": None,
        "description": fields.get("description", ""),
        "comments": [],
        "related": [],
        "attachments": [],
        "created": fake_state.now(),
    }
    if request.get("dry_run"):
        preview = f"Add task '{task['title']}'"
        return {"dry_run": True, "preview": preview, "task": {**_row(task), "id": ""}}
    state["tasks"].append(task)
    return {"task": _row(task)}


def _edit(state: dict, params: dict, request: dict) -> dict:
    task = _find(state, params.get("id"))
    fake_state.check_rev(task, request)
    keys = ("title", "description", "project", "due", "priority", "labels")
    changes = {k: params[k] for k in keys if k in params}
    if not changes:
        raise failure("usage", "nothing to change")
    if "project" in changes:
        _project_id(state, changes["project"])
    if "labels" in changes:
        changes["labels"] = _label_ids(state, changes["labels"])
    if request.get("dry_run"):
        return {"dry_run": True, "preview": f"Edit task '{task['title']}'", "task": _row(task)}
    if "description" in changes:
        task.pop("description_html", None)
    task.update(changes)
    fake_state.touch(task)
    return {"task": _row(task)}


def _done(state: dict, params: dict, request: dict) -> dict:
    task = _find(state, params.get("id"))
    fake_state.check_rev(task, request)
    done = bool(params.get("done"))
    if request.get("dry_run"):
        return {"dry_run": True, "preview": f"Mark '{task['title']}'", "task": _row(task)}
    task["done"], task["percent"] = done, 100 if done else 0
    fake_state.touch(task)
    return {"task": _row(task)}


def _comment(state: dict, params: dict, request: dict) -> dict:
    task = _find(state, params.get("id"))
    fake_state.check_rev(task, request)
    text = params.get("text") or ""
    if not text:
        raise failure("usage", "an empty comment")
    if request.get("dry_run"):
        return {"dry_run": True, "preview": f"Comment on '{task['title']}'"}
    number = 1 + sum(len(t["comments"]) for t in state["tasks"])
    comment = {"id": f"c{number}", "author": "you", "at": fake_state.now(), "text": text}
    task["comments"].append(comment)
    fake_state.touch(task)
    return {"comment": comment}


_VERB = {
    "list": _list,
    "show": _show,
    "add": _add,
    "edit": _edit,
    "done": _done,
    "comment": _comment,
}
