"""What core shows for @task: and @event: in a person's message. Looks at cached answers only.

Core asks a resolver only about tokens a person typed, so each call is also noted in `Typed`:
that is what lets the message link the item to its receiver."""

from __future__ import annotations

import re
from typing import Any

from agentctl_core.kernel.contrib import RefResolver

from .typed import Typed

_TITLE_MAX = 60
# A title is text of other people: it must not look like a reference of its own.
_LOOKS_LIKE_TOKEN = re.compile(r"@(?=[a-z][a-z0-9-]{0,39}:)")


def _resolver(rt: Any, typed: Typed, prefix: str, label: str, source_kind: str) -> RefResolver:
    def resolve(id: str) -> dict[str, Any]:
        from ..data.text import clean_line

        typed.note(prefix, id)
        title = ""
        try:
            title = clean_line(
                rt.data.titles(source_kind, [id]).get(id, {}).get("title", ""), _TITLE_MAX
            )
        except Exception as exc:
            rt.log.debug("no title for %s %s: %s", prefix, id, exc)
        title = _LOOKS_LIKE_TOKEN.sub("@ ", title)
        return {
            "label": f"{label} {id}: {title}" if title else f"{label} {id}",
            "instruction": f"(read it with the tool planner_{prefix} first)",
        }

    return RefResolver(prefix, resolve)


def resolvers(rt: Any, typed: Typed) -> tuple[RefResolver, RefResolver]:
    return (
        _resolver(rt, typed, "task", "Task", "tasks"),
        _resolver(rt, typed, "event", "Event", "calendar"),
    )
