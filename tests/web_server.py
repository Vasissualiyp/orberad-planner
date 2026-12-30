"""A web server in a thread with the planner, a stand-in bridge and the fixture backend."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.clock import FakeClock, parse
from agentctl_core.testing.web import InProcessServer
from agentctl_core.web.fixture import FixtureBackend

from actl_planner import contributor, runtime
from actl_planner.testing.fixture_data import NOW
from actl_planner.testing.standin import StandinBridge

BASE = "/api/x/planner/"
CWD = "/home/alice/src/demo-project"


class Api:
    """The server and its owner session; `get` and `post` check the status and give the JSON."""

    def __init__(self, settings: dict | None = None) -> None:
        self.backend = FixtureBackend(seed=0)
        self.server = InProcessServer(
            [StandinBridge(), contributor],
            backend=self.backend,
            settings={"plugins": {"planner": settings or {}}},
            clock=FakeClock(parse(NOW)),
        )
        self.rt = runtime.current()
        self.client: Any = self.server.booted.services.require("command-bridge.client")
        self.owner = self.server.session()

    def get(self, path: str, status: int = 200, session: Any = None) -> dict:
        reply = (session or self.owner).get(BASE + path)
        assert reply.status == status, (path, reply.status, reply.body)
        return reply.json()

    def post(self, path: str, body: dict | None = None, status: int = 200, **kwargs: Any) -> dict:
        sent = {"via": "click", **(body or {})}
        reply = (kwargs.get("session") or self.owner).post(BASE + path, sent)
        assert reply.status == status, (path, reply.status, reply.body)
        return reply.json()

    def start(self, token_id: str = "t101", kind: str = "task", **extra: Any) -> str:
        """Start a fixture agent from an item and give its ref."""
        item = {"kind": kind, "id": token_id}
        found = self.post("start", {"item": item, "kind": "fake", "cwd": CWD, **extra})
        return found["card"]["ref"]

    def stop(self) -> None:
        self.server.stop()
