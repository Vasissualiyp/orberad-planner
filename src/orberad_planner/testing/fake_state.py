"""The state of the fake areas, as JSON files in a temporary directory, and what both areas share.

The directory is $ORBERAD_FAKE_BRIDGE_STATE, else $ORBERAD_PLANNER_FAKE_STATE. There is no
default: a real path is never touched.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import fixture_data

try:
    from orberad_command_bridge.testing import FakeError
except ImportError:
    from .standin import FakeError

__all__ = ["FakeError", "check_rev", "failure", "load", "locked", "now", "save", "touch"]


def _directory() -> Path:
    root = os.environ.get("ORBERAD_FAKE_BRIDGE_STATE") or os.environ.get(
        "ORBERAD_PLANNER_FAKE_STATE"
    )
    if not root:
        raise RuntimeError("set ORBERAD_PLANNER_FAKE_STATE to a temporary directory")
    path = Path(root) / "planner-fake"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _initial(area: str) -> dict[str, Any]:
    if area == "tasks":
        return {
            "tasks": fixture_data.tasks(),
            "projects": fixture_data.projects(),
            "labels": fixture_data.labels(),
        }
    if area == "cal":
        return {
            "calendars": fixture_data.calendars(),
            "events": fixture_data.events(),
            "synced_at": None,
        }
    raise ValueError(f"no such area: {area}")


@contextlib.contextmanager
def locked(area: str) -> Iterator[None]:
    """Held while reading and writing, so that two processes cannot lose a change."""
    with open(_directory() / f".{area}.lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def load(area: str) -> dict[str, Any]:
    path = _directory() / f"{area}.json"
    if not path.exists():
        save(area, _initial(area))
    return json.loads(path.read_text(encoding="utf-8"))


def save(area: str, data: dict[str, Any]) -> None:
    directory = _directory()
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    os.replace(tmp, directory / f"{area}.json")


def now() -> str:
    return os.environ.get("ORBERAD_PLANNER_FAKE_NOW") or fixture_data.NOW


def touch(item: dict[str, Any]) -> None:
    """A change: the next revision and a new update time."""
    item["rev"] = f"r{int(item['rev'][1:]) + 1}"
    item["updated"] = now()


def failure(kind: str, message: str, current_rev: str | None = None) -> Exception:
    if current_rev is None:
        return FakeError(kind, message)
    try:
        return FakeError(kind, message, current_rev=current_rev)
    except TypeError:
        error = FakeError(kind, message)
        error.current_rev = current_rev
        return error


def check_rev(item: dict[str, Any], request: dict[str, Any]) -> None:
    wanted = request.get("if_rev")
    if wanted and wanted != item["rev"]:
        raise failure("lock", "changed elsewhere", item["rev"])
