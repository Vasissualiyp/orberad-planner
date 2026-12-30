"""Shared by all tests: core's isolation, where the bridge is, the fake state, a stand-in bridge
and a booted planner. A fresh clone needs core (with its dev extra) and no PYTHONPATH."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _checkout() -> Path | None:
    """The command-bridge checkout ORBERAD_BRIDGE names, else the one beside this clone."""
    named = os.environ.get("ORBERAD_BRIDGE") or ROOT.parent / "orberad-command-bridge"
    path = Path(named).expanduser().resolve()
    return path if (path / "src").is_dir() else None


BRIDGE = _checkout()
NO_BRIDGE = (
    "This test needs the command-bridge plugin: clone orberad-command-bridge beside this clone, "
    "or set ORBERAD_BRIDGE."
)
sys.path[:0] = [str(t / "src") for t in (ROOT, BRIDGE) if t]

pytest_plugins = ["orberad.testing.isolation"]

from orberad_planner.testing.standin import StandinClient  # noqa: E402 - the path is set above

if BRIDGE:
    from orberad_command_bridge.testing.pytest_plugin import fake_bridge  # noqa: F401


@pytest.fixture
def bridge_tree() -> Path:
    if BRIDGE is None:
        pytest.skip(NO_BRIDGE)
    return BRIDGE


@pytest.fixture(autouse=True)
def own_records(monkeypatch):
    """Core keeps the records context of the first ORBERAD_HOME it saw; each test has its own."""
    from orberad.agents import records

    monkeypatch.setattr(records, "_current", None)


@pytest.fixture
def fake_state(tmp_path, monkeypatch):
    path = tmp_path / "fake"
    path.mkdir()
    monkeypatch.setenv("ORBERAD_PLANNER_FAKE_STATE", str(path))
    return path


@pytest.fixture
def standin(fake_state):
    return StandinClient()


@pytest.fixture
def booted(fake_state):
    from orberad_planner.testing.harness import boot_planner

    found = boot_planner()
    assert all(entry.status == "ok" for entry in found.report), found.report
    return found


@pytest.fixture
def rt(booted):
    from orberad_planner import runtime

    return runtime.current()


@dataclass
class Bridge:
    """One way of being command-bridge.client: `mode(verb, mode)` makes the program fail."""

    name: str
    client: Any
    mode: Any


@pytest.fixture(params=["standin", "real"])
def bridge_kind(request, fake_state):
    if request.param == "standin":
        client = StandinClient()
        return Bridge("standin", client, client.mode)
    request.getfixturevalue("bridge_tree")
    fake = request.getfixturevalue("fake_bridge")
    fake.area("tasks", "orberad_planner.testing.fake_tasks")
    fake.area("cal", "orberad_planner.testing.fake_cal")
    return Bridge("real", fake.client(), fake.mode)


@pytest.fixture
def api(fake_state):
    from web_server import Api

    found = Api()
    yield found
    found.stop()
