"""The built-in source: the person's assistant, through the plugin command-bridge.

This is the only module that uses `command-bridge.client`.
"""

from __future__ import annotations

from typing import Any

from .base import KINDS, SourceError

AREA = {"tasks": "tasks", "calendar": "cal"}
TTL = {"tasks.list": 60, "tasks.show": 30, "cal.list": 120, "cal.show": 60}
STALE_MAX = 86400


class BridgeSource:
    id = "bridge"
    label = "Your assistant"
    kinds = KINDS

    def __init__(self, rt: Any) -> None:
        self._rt = rt

    def _client(self) -> Any | None:
        return self._rt.service("command-bridge.client", ">=1,<2")

    def available(self, kind: str) -> bool:
        """True also when a program is set but does not answer, so that the failure shows
        (and cached data is served) instead of the "connect your assistant" hint."""
        client = self._client()
        if client is None:
            return False
        if client.available(AREA[kind]):
            return True
        status = client.status()
        return bool(status.get("configured")) and not status.get("ok")

    def healthy(self, kind: str) -> bool:
        client = self._client()
        return client is not None and client.available(AREA[kind])

    def supports(self, kind: str, verb: str) -> bool:
        client = self._client()
        return client is not None and client.supports(f"{AREA[kind]}.{verb}")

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
        client = self._client()
        if client is None:
            raise SourceError("not_configured")
        name = f"{AREA[kind]}.{verb}"
        options: dict[str, Any] = {"context_source": "planner"}
        if write:
            options.update(write=True, dry_run=dry_run, if_rev=if_rev)
        else:
            options.update(ttl=None if fresh else TTL.get(name), stale_max=STALE_MAX)
        try:
            return client.call(name, params, **options)
        except client.Error as error:
            raise SourceError(
                error.kind,
                error.message,
                current_rev=getattr(error, "current_rev", None),
                retry_after=getattr(error, "retry_after", None),
            ) from None

    def cached(self, kind: str, verb: str) -> list[dict[str, Any]]:
        client = self._client()
        if client is None:
            return []
        return [answer for _, answer in client.cached(f"{AREA[kind]}.{verb} ")]

    def invalidate(self, kind: str | None = None) -> None:
        client = self._client()
        if client is None:
            return
        for area in AREA.values() if kind is None else (AREA[kind],):
            client.invalidate(area)
