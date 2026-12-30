"""What a source of tasks or calendar events looks like (items of the point `planner.sources`)."""

from __future__ import annotations

import re
from typing import Any, Protocol

from agentctl_core.kernel.errors import PointError

KINDS = ("tasks", "calendar")
VERBS = {
    "tasks": ("list", "show", "add", "edit", "done", "comment"),
    "calendar": ("list", "show", "add", "edit", "delete", "sync"),
}
WRITE_VERBS = frozenset({"add", "edit", "done", "comment", "delete", "sync"})
ERROR_KINDS = (
    "upstream",
    "not_found",
    "usage",
    "lock",
    "forbidden",
    "unavailable",
    "not_configured",
    "unsupported",
)
_ID = re.compile(r"[a-z][a-z0-9-]{0,39}")


class SourceError(Exception):
    """A source could not do what was asked; `kind` is one of ERROR_KINDS."""

    def __init__(
        self,
        kind: str,
        message: str = "",
        *,
        current_rev: str | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message or kind)
        self.kind = kind if kind in ERROR_KINDS else "upstream"
        self.message = message
        self.current_rev = current_rev
        self.retry_after = retry_after


class Source(Protocol):
    id: str
    label: str
    kinds: tuple[str, ...]

    def available(self, kind: str) -> bool:
        """Cheap: never blocks longer than one probe."""

    def supports(self, kind: str, verb: str) -> bool: ...

    def call(
        self,
        kind: str,
        verb: str,
        params: dict[str, Any],
        *,
        write: bool = False,
        if_rev: str | None = None,
        dry_run: bool = False,
        fresh: bool = False,
    ) -> dict[str, Any]:
        """The answer envelope of the area (ok true), else SourceError. fresh bypasses caches."""

    def cached(self, kind: str, verb: str) -> list[dict[str, Any]]:
        """Cached envelopes of a verb, newest first, without asking the source."""

    def invalidate(self, kind: str | None = None) -> None: ...


def check_source(item: Any, owner: str) -> None:
    """Validator of the point `planner.sources`."""
    source_id = getattr(item, "id", None)
    kinds = getattr(item, "kinds", None)
    methods = ("available", "supports", "call", "cached", "invalidate")
    missing = [m for m in methods if not callable(getattr(item, m, None))]
    if not isinstance(source_id, str) or not _ID.fullmatch(source_id):
        missing.insert(0, "a valid id")
    if not isinstance(getattr(item, "label", None), str):
        missing.append("label")
    if not isinstance(kinds, tuple) or not kinds or not set(kinds) <= set(KINDS):
        missing.append("valid kinds")
    if missing:
        raise PointError(f"planner.sources: a source of {owner} lacks {', '.join(missing)}")
