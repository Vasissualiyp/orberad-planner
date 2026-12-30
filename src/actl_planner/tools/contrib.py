"""The fleet tools' names, arguments and descriptions."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.contrib import McpTool
from agentctl_core.kernel.lazy import lazy

from ..data.facade import DUE

_RULE = (
    "You can read an item a person gave to you (started you from it, linked it or typed its "
    "token); anything else only if the person allowed it in the config file."
)


def _text(limit: int, description: str = "") -> dict:
    out = {"type": "string", "maxLength": limit}
    return {**out, "description": description} if description else out


def _count(low: int, high: int) -> dict:
    return {"type": "integer", "minimum": low, "maximum": high}


def _object(properties: dict, *required: str) -> dict:
    out = {"type": "object", "properties": properties, "additionalProperties": False}
    return {**out, "required": list(required)} if required else out


# (name, handler, description, schema)
TOOLS = (
    (
        "planner_task",
        "task",
        f"Read one of the person's tasks (ref), or list open tasks (no ref). {_RULE}",
        _object(
            {
                "ref": _text(100, "@task:<id> or the id"),
                "query": _text(200),
                "project": _text(64),
                "due": {"type": "string", "enum": list(DUE)},
                "limit": _count(1, 50),
                "comments": _count(0, 20),
                "max_chars": _count(1000, 40000),
            }
        ),
    ),
    (
        "planner_task_comment",
        "task_comment",
        "Post a comment on a task a person gave to you. You cannot change tasks in any other way.",
        _object(
            {"ref": _text(100), "text": {"type": "string", "minLength": 1, "maxLength": 2000}},
            "ref",
            "text",
        ),
    ),
    (
        "planner_event",
        "event",
        f"Read one calendar event (ref), or list events between two times (no ref). {_RULE}",
        _object(
            {
                "ref": _text(100, "@event:<id> or the id"),
                "from": _text(40, "ISO time; default today 00:00 UTC"),
                "to": _text(40, "ISO time; default 7 days later"),
                "query": _text(200),
                "cal": _text(64),
                "limit": _count(1, 100),
            }
        ),
    ),
    (
        "planner_items",
        "items",
        "The items pinned to a group or project. Pins are changed only by the person. "
        "Works only if the person allowed agents to read everything.",
        _object({"group": _text(100, "a group or project id or name")}, "group"),
    ),
)


def contribute(api: Any, rt: Any) -> None:
    for name, handler, description, schema in TOOLS:
        api.points.contribute(
            "core.mcp_tools",
            McpTool(
                name=name,
                schema=schema,
                handler=lazy(f"actl_planner.tools.handlers:{handler}"),
                rails="read",
                description=description,
            ),
        )
