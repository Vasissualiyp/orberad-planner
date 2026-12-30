"""Browser tests: a real server process (fixture backend) with the plugin in `[plugins] paths`,
the stand-in bridge over the synthetic data, and a page whose clock stands at that data's "now"."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from orberad.testing import browser, plugins, web

pytest.importorskip("playwright.sync_api")

sys.path.insert(0, str(Path(__file__).parent))  # for `ui`, under --import-mode=importlib

import ui

ROOT = Path(__file__).resolve().parents[2]
STANDIN = "orberad_planner.testing.standin:CONTRIBUTOR"


def pytest_collection_modifyitems(items):
    here = Path(__file__).parent
    for item in items:
        if here in item.path.parents:
            item.add_marker(pytest.mark.e2e)


@pytest.fixture(scope="module", autouse=True)
def one_browser():
    """One browser a module; a test may then open a second page beside the first."""
    with browser.shared_browsers():
        yield


class Server:
    def __init__(self, running: web.ServerProcess, state: Path) -> None:
        self.running, self.state, self.url = running, state, running.url
        self.http = web.pair(running.url, running.pair_link)

    def link(self) -> str:
        return self.http.post("/api/pair", {"via": "click"}).json()["link"]

    def get(self, path: str) -> dict:
        reply = self.http.get("/api/x/planner/" + path)
        assert reply.status == 200, (path, reply.body, self.running.logs)
        return reply.json()

    def post(self, path: str, body: dict) -> dict:
        reply = self.http.post("/api/x/planner/" + path, {"via": "click", **body})
        assert reply.status == 200, (path, reply.body, self.running.logs)
        return reply.json()

    def fake(self, area: str) -> dict:
        """What the stand-in program has stored (there once it was asked to write)."""
        return json.loads((self.state / "planner-fake" / f"{area}.json").read_text())


def _serve(tmp_path, fake_state, **extra):
    home = plugins.home_with(ROOT, tmp_path / "server")
    env = {
        "ORBERAD_HOME": str(home),
        "ORBERAD_CONTRIB": STANDIN,
        "ORBERAD_PLANNER_FAKE_STATE": str(fake_state),
        "ORBERAD_PLANNER_FAKE_NOW": ui.NOW,
        **extra,
    }
    return web.ServerProcess("--fixture", "--seed", "0", env=env)


@pytest.fixture
def server(tmp_path, fake_state, monkeypatch):
    monkeypatch.setenv("ORBERAD_HOME", str(tmp_path / "server"))
    with _serve(tmp_path, fake_state) as running:
        yield Server(running, fake_state)


@pytest.fixture
def bare_server(tmp_path, fake_state, monkeypatch):
    """No assistant is connected."""
    monkeypatch.setenv("ORBERAD_HOME", str(tmp_path / "server"))
    with _serve(tmp_path, fake_state, ORBERAD_PLANNER_STANDIN="off") as running:
        yield Server(running, fake_state)


@pytest.fixture
def desktop(server):
    with ui.opened(server, ui.DESKTOP) as page:
        yield page


@pytest.fixture
def phone(server):
    with ui.opened(server, ui.PHONE) as page:
        yield page
