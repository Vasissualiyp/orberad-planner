"""The agent access rule: an agent reads the item a person gave to it, and nothing else unless
the config file says `agent_tools = true`. Every tool asks here.

Only the planner's own store of links counts, and only a person's acts write it: the web start,
an attach on the page or by the person's command line, a token the person typed in the web, a
handoff the person made in the web. The record's `refs`, `origin` and `spawned_by` are never
proof: an agent can start a helper with any of them (`actl new --ref ... --origin ...`)."""

from __future__ import annotations

import time
from typing import Any

from agentctl_core.kernel.clock import parse
from agentctl_core.kernel.errors import Refused

from ..links.prompts import parse_ref_value
from ..links.store import Links

# One constant text: it must not say whether the item exists.
REFUSAL = (
    "Only items a person gave to this agent on this machine can be read. An agent started "
    "on another machine finds its item in its first message."
)
_SOURCE = {"task": "tasks", "event": "calendar"}
# A person's start writes the link right after core started the agent. A question that comes
# sooner waits up to WAIT_S for it; the record only tells whether waiting can help, never more.
WAIT_S = 10.0
_FRESH_S = 120.0
_STEP_S = 0.25


def _held(rt: Any, ref: str, kind: str, source: str | None, id: str) -> bool:
    rows = Links(rt).of(ref).get(kind, [])
    return any(row["id"] == id and row["src"] == source for row in rows)


def _may_still_come(rt: Any, record: Any, kind: str, source: str | None, id: str) -> bool:
    """A start that names this item and is so young that its link may not be written yet."""
    if record.origin != "planner":
        return False
    if parse_ref_value(record.refs.get("planner", "")) != (kind, source, id):
        return False
    try:
        age = rt.clock.now() - parse(record.started_at)
    except (TypeError, ValueError):
        return False
    return 0 <= age <= _FRESH_S


def linked(rt: Any, caller: Any, kind: str, id: str) -> bool:
    """True when the planner's links say that a person gave this item to this agent."""
    if caller.ref is None:
        return False
    source = rt.data.source_id(_SOURCE[kind])
    if _held(rt, caller.ref, kind, source, id):
        return True
    if caller.record is None or not _may_still_come(rt, caller.record, kind, source, id):
        return False
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        time.sleep(_STEP_S)
        if _held(rt, caller.ref, kind, source, id):
            return True
    return False


def require(rt: Any, caller: Any, kind: str | None = None, id: str | None = None) -> None:
    """Raise unless the caller may read: one item (kind and id), or anything at all (neither)."""
    if rt.agent_tools:
        return
    if kind is None or id is None or not linked(rt, caller, kind, id):
        raise Refused("not_yours", REFUSAL)
