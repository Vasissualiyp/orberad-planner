"""The routes, their rate limits and the live update."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.contrib import Policy, RateCategory, Route, SseEvent
from agentctl_core.kernel.lazy import lazy

_BASE = "/api/x/planner/"
_RATES = (("planner-read", 120), ("planner-write", 20), ("planner-sync", 2))


def _read() -> Policy:
    return Policy(role="owner", rate="planner-read")


def _write(name: str, *, human: bool = True) -> Policy:
    """A write; the audit line holds ids and lengths, never a title or a text."""
    return Policy(
        role="owner",
        human=human,
        rate="planner-write",
        audit=f"planner.{name}",
        audit_text=False,
    )


_START = Policy(role="owner", human=True, rate="start", audit="planner.start", audit_text=False)
_SYNC = Policy(
    role="owner", rate="planner-sync", own_rate=True, audit="planner.sync", audit_text=False
)

# (method, path, module:function, policy)
ROUTES = (
    ("GET", "status", "plan_routes:get_status", _read()),
    ("GET", "agenda", "plan_routes:get_agenda", _read()),
    ("GET", "calendar", "plan_routes:get_calendar", _read()),
    ("GET", "events/{id}", "plan_routes:get_event", _read()),
    ("POST", "events", "plan_routes:add_event", _write("event_add")),
    ("POST", "events/{id}/edit", "plan_routes:edit_event", _write("event_edit")),
    ("POST", "events/{id}/delete", "plan_routes:delete_event", _write("event_delete")),
    ("POST", "calendar/sync", "plan_routes:sync_calendar", _SYNC),
    ("POST", "calendars/{id}", "plan_routes:set_calendar", _write("calendar")),
    ("GET", "tasks", "task_routes:get_tasks", _read()),
    ("GET", "tasks/{id}", "task_routes:get_task", _read()),
    ("POST", "tasks", "task_routes:add_task", _write("task_add")),
    ("POST", "tasks/{id}/edit", "task_routes:edit_task", _write("task_edit")),
    ("POST", "tasks/{id}/done", "task_routes:done_task", _write("task_done")),
    ("POST", "tasks/{id}/comment", "task_routes:comment_task", _write("task_comment")),
    ("POST", "start", "link_routes:post_start", _START),
    ("GET", "links", "link_routes:get_links", _read()),
    # a link hands the item to the agent, so it must be provably the person's act
    ("POST", "links", "link_routes:post_links", _write("link")),
    ("GET", "items", "link_routes:get_items", _read()),
    ("GET", "items/{target}", "link_routes:get_item_target", _read()),
    ("POST", "items/{target}", "link_routes:post_item_target", _write("items", human=False)),
    ("GET", "resolve", "link_routes:get_resolve", _read()),
)


def contribute(api: Any, rt: Any) -> None:
    for name, per_minute in _RATES:
        api.points.contribute("core.rate_limits", RateCategory(name, per_minute))
    for method, path, target, policy in ROUTES:
        handler = lazy(f"actl_planner.web.{target}")
        api.points.contribute("core.routes", Route(method, _BASE + path, handler, policy))
    api.points.contribute(
        "core.sse_events",
        SseEvent(
            name="planner.changed",
            scope="all",
            role="owner",
            project=lambda event: {"what": event.data.get("what"), "rev": event.data.get("rev")},
        ),
    )
