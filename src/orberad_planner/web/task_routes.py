"""Tasks. The functions without `req` also serve the command line."""

from __future__ import annotations

from typing import Any

from ..links.chips import chips_for
from ..links.pins import Pins
from ..links.store import Links
from .common import ask, body, guard, rt
from .plan_routes import agents_of, pins_of

_LIMIT = 300
_IDS_MAX = 200
_FIELDS = ("title", "magic", "description", "project", "due", "priority", "labels")


def _linked_ids(rt: Any, fleet: Any) -> list[str]:
    """Ids of the tasks that an agent of the fleet is on."""
    ids = dict.fromkeys(
        row["id"] for rows in Links(rt).view()["agents"].values() for row in rows.get("task", [])
    )
    for card in fleet.cards:
        value = card.refs.get("planner", "")
        if value.startswith("task/"):
            ids[value.rsplit("/", 1)[-1]] = None
    chips = chips_for(rt, fleet, "task", list(ids))
    return [i for i in ids if chips[i]]


def _group_ids(rt: Any, fleet: Any, target: str) -> list[str]:
    """Tasks pinned to the group or project, and those its agents are on."""
    ids = dict.fromkeys(row["id"] for row in Pins(rt).of(target).get("task", []))
    links = Links(rt)
    for card in fleet.cards:
        if target not in (card.group_id, card.project_id):
            continue
        ids.update(dict.fromkeys(row["id"] for row in links.of(card.ref).get("task", [])))
        value = card.refs.get("planner", "")
        if value.startswith("task/"):
            ids[value.rsplit("/", 1)[-1]] = None
    return list(ids)


def tasks(
    rt: Any,
    backend: Any,
    *,
    linked: bool = False,
    group: str | None = None,
    limit: int = _LIMIT,
    **query: Any,
) -> dict:
    if not 1 <= limit <= _LIMIT:
        raise ValueError(f"limit: a number from 1 to {_LIMIT}")
    fleet = backend.fleet()
    ids = None
    if linked:
        ids = _linked_ids(rt, fleet)
    if group:
        in_group = _group_ids(rt, fleet, group)
        ids = in_group if ids is None else [i for i in ids if i in in_group]
    if ids is None:
        answer = rt.data.tasks_list(limit=limit, **query)
    elif ids:
        answer = rt.data.tasks_list(limit=limit, ids=ids[:_IDS_MAX], **query)
        answer["truncated"] = answer["truncated"] or len(ids) > _IDS_MAX
    else:  # nothing matches; the projects and labels of the filter bar are still wanted
        answer = rt.data.tasks_list(limit=1, **query)
        answer.update(tasks=[], total=0, next=None, truncated=False)
    agents = agents_of(rt, fleet, [], answer["tasks"])
    pins = pins_of(rt, [], answer["tasks"])
    answer["tasks"] = [
        {
            **task,
            "agents": agents.get(f"task:{task['id']}", []),
            "pins": pins.get(f"task:{task['id']}", []),
        }
        for task in answer["tasks"]
    ]
    return {"configured": True, **answer}


def task(rt: Any, backend: Any, id: str, *, comments: int = 5) -> dict:
    answer = rt.data.task_show(id, comments=comments)
    found = answer["task"]
    return {
        "configured": True,
        **answer,
        "agents": agents_of(rt, backend.fleet(), [], [found]).get(f"task:{found['id']}", []),
        "pins": pins_of(rt, [], [found]).get(f"task:{found['id']}", []),
        "can": {verb: rt.data.supports("tasks", verb) for verb in ("edit", "done", "comment")},
    }


@guard("tasks")
def get_tasks(req: Any) -> dict:
    return tasks(
        rt(),
        req.app.backend,
        linked=ask(req, "linked", default=False, kind=bool),
        group=ask(req, "group"),
        limit=ask(req, "limit", default=_LIMIT, kind=int),
        q=ask(req, "q"),
        project=ask(req, "project"),
        label=ask(req, "label"),
        due=ask(req, "due", default="any"),
        done=ask(req, "done", default=False, kind=bool),
        cursor=ask(req, "cursor"),
    )


@guard("tasks")
def get_task(req: Any) -> dict:
    comments = ask(req, "comments", default=5, kind=int)
    return task(rt(), req.app.backend, req.params["id"], comments=comments)


@guard("tasks")
def add_task(req: Any) -> dict:
    fields = body(req, (*_FIELDS, "dry_run"))
    dry_run = fields.pop("dry_run", False) is True
    return rt().data.task_add(fields, dry_run=dry_run)


@guard("tasks")
def edit_task(req: Any) -> dict:
    found = body(req, ("changes", "rev"), ("changes",))
    return rt().data.task_edit(req.params["id"], found["changes"], rev=found.get("rev"))


@guard("tasks")
def done_task(req: Any) -> dict:
    found = body(req, ("done", "rev"), ("done",))
    return rt().data.task_done(req.params["id"], found["done"], rev=found.get("rev"))


@guard("tasks")
def comment_task(req: Any) -> dict:
    found = body(req, ("text",), ("text",))
    return rt().data.task_comment(req.params["id"], found["text"])
