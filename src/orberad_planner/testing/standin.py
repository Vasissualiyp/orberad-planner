"""A stand-in for the service `command-bridge.client`, in this process, over the fake areas.

For tests and demonstrations without the plugin command-bridge. It has the parts of that service
which the planner uses, with a small cache that serves stale answers the same way.
"""

from __future__ import annotations

import copy
import importlib
import json
import os
import time
from collections.abc import Sequence
from typing import Any

_HARD = ("forbidden", "not_found", "usage", "unsupported")
_MODULES = {"tasks": "fake_tasks", "cal": "fake_cal"}


class FakeError(Exception):
    """An error answer of a fake area."""

    def __init__(self, kind: str, message: str = "", current_rev: str | None = None) -> None:
        super().__init__(message or kind)
        self.kind, self.message, self.current_rev = kind, message, current_rev


class Error(Exception):
    def __init__(
        self,
        kind: str,
        message: str = "",
        *,
        stale: dict | None = None,
        current_rev: str | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message or kind)
        self.kind, self.message, self.stale = kind, message, stale
        self.current_rev, self.retry_after = current_rev, retry_after


class StandinClient:
    Error = Error

    def __init__(self, *, areas: Sequence[str] = ("tasks", "cal"), configured: bool = True) -> None:
        self.areas = tuple(areas)
        self.configured = configured
        self.calls: list[dict[str, Any]] = []
        self._modes: dict[str, str] = {}
        self._cache: dict[str, tuple[dict, float, float]] = {}  # key -> (answer, at, ttl)

    def mode(self, verb: str, mode: str) -> None:
        """ "ok", "fail:<kind>" or "slow:<seconds>"; verb "*" means every verb."""
        self._modes[verb] = mode

    def _area(self, area: str) -> Any:
        return importlib.import_module(f"{__package__}.{_MODULES[area]}")

    def describe(self, *, refresh: bool = False) -> dict[str, Any]:
        if not self.configured:
            raise Error("not_configured", "no assistant is connected")
        verbs = {
            f"{area}.{name}": dict(entry)
            for area in self.areas
            for name, entry in self._area(area).VERBS.items()
        }
        return {
            "ok": True,
            "contract": "1.0",
            "areas": {a: "1.0" for a in self.areas},
            "verbs": verbs,
        }

    def available(self, area: str | None = None) -> bool:
        return self.configured and (area is None or area in self.areas)

    def supports(self, verb: str) -> bool:
        return self.configured and verb in self.describe()["verbs"]

    def status(self) -> dict[str, Any]:
        areas = {a: "1.0" for a in self.areas} if self.configured else {}
        return {
            "configured": self.configured,
            "ok": self.configured,
            "areas": areas,
            "error": "",
            "program": None,
            "checked": None,
        }

    def call(
        self,
        verb: str,
        params: dict[str, Any] | None = None,
        *,
        ttl: float | None = None,
        key: str | None = None,
        write: bool = False,
        invalidate: Sequence[str] = (),
        timeout: float | None = None,
        stale_max: float | None = None,
        dry_run: bool = False,
        if_rev: str | None = None,
        context_source: str = "",
        cancel: Any = None,
    ) -> dict[str, Any]:
        params = params or {}
        area, name = self._check(verb, write)
        key = key or verb + " " + json.dumps(params, sort_keys=True, separators=(",", ":"))
        entry = self._cache.get(key)
        if ttl and not write and entry and time.monotonic() - entry[1] < ttl:
            return copy.deepcopy(entry[0])
        self.calls.append(
            {"verb": verb, "params": params, "write": write, "if_rev": if_rev, "dry_run": dry_run}
        )
        request = {
            "v": 1,
            "params": copy.deepcopy(params),
            "write": write,
            "dry_run": dry_run,
            "if_rev": if_rev,
            "client": {"tz": "UTC"},
        }
        try:
            answer = self._run(verb, area, name, request)
        except Error as error:
            stale_ok = ttl and entry and error.kind not in _HARD
            if stale_ok and (stale_max is None or time.monotonic() - entry[1] <= stale_max):
                return self._stale(entry[0], error.kind)
            raise
        finally:
            if write and not dry_run:
                for changed in (area, *invalidate):
                    self.invalidate(changed)
        if ttl and not write:
            self._cache[key] = (copy.deepcopy(answer), time.monotonic(), ttl)
        return answer

    def _check(self, verb: str, write: bool) -> tuple[str, str]:
        if not self.configured:
            raise Error("not_configured", "no assistant is connected")
        area, _, name = verb.partition(".")
        entry = self._area(area).VERBS.get(name) if area in self.areas else None
        if entry is None:
            raise Error("unsupported", f"{verb} is not offered")
        if bool(entry.get("write")) != write:
            raise Error("usage", f"wrong write flag for {verb}")
        return area, name

    def _run(self, verb: str, area: str, name: str, request: dict) -> dict[str, Any]:
        mode = self._modes.get(verb, self._modes.get("*", "ok"))
        if mode.startswith("fail:"):
            raise Error(mode[5:], "the stand-in was told to fail")
        if mode.startswith("slow:"):
            time.sleep(float(mode[5:]))
        from .fake_state import FakeError as AreaError

        try:
            answer = self._area(area).handle(name, request, None)
        except AreaError as error:
            raise Error(
                error.kind,
                str(getattr(error, "message", "") or error),
                current_rev=getattr(error, "current_rev", None),
            ) from None
        if not answer.get("ok"):
            raise Error(
                answer.get("kind", "upstream"),
                answer.get("error", ""),
                current_rev=answer.get("current_rev"),
            )
        return answer

    def _stale(self, answer: dict, kind: str) -> dict[str, Any]:
        return {**copy.deepcopy(answer), "stale": {"since": answer.get("as_of"), "error": kind}}

    def cached(self, prefix: str) -> list[tuple[str, dict[str, Any]]]:
        """Cached answers under a key prefix, newest first; no call is made."""
        found = []
        for key, (answer, at, ttl) in sorted(self._cache.items(), key=lambda i: -i[1][1]):
            if key.startswith(prefix):
                expired = time.monotonic() - at >= ttl
                found.append(
                    (key, self._stale(answer, "expired") if expired else copy.deepcopy(answer))
                )
        return found

    def invalidate(self, area: str | None = None) -> None:
        for key in list(self._cache):
            if area is None or key.partition(".")[0] == area:
                del self._cache[key]


class StandinBridge:
    """Contributor that provides the stand-in under the real service's name.

    ORBERAD_PLANNER_STANDIN=off makes it behave like a bridge with no program set.
    """

    id = "command-bridge.standin"
    owner = "command-bridge"
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()

    def register(self, api: Any) -> None:
        client = StandinClient(configured=os.environ.get("ORBERAD_PLANNER_STANDIN") != "off")
        api.services.provide("command-bridge.client", client, version="1.0")


CONTRIBUTOR = StandinBridge()
