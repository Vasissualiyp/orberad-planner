"""Token resolvers, and what links/ adds to a boot."""
# ruff: noqa: F811 - fixtures imported from test_kinds

from __future__ import annotations

from agentctl_core.kernel.boot import boot
from agentctl_core.kernel.config import Config
from agentctl_core.kernel.corepoints import CorePoints
from agentctl_core.kernel.paths import Paths

from actl_planner.links import contrib
from actl_planner.links.refs import resolvers
from actl_planner.links.typed import Typed
from test_kinds import FakeRuntime, backend, doc_kind, p2rt  # noqa: F401


def test_labels_come_from_the_cache_only(p2rt):
    task, event = resolvers(p2rt, Typed())
    p2rt.data.cache = {"t101": {"title": "word " * 30}, "e02": {"title": "Design\nreview"}}
    assert (task.prefix, event.prefix) == ("task", "event")
    found = task.resolve("t101")
    assert found["instruction"] == "(read it with the tool planner_task first)"
    assert found["label"].startswith("Task t101: word word")
    assert len(found["label"]) <= len("Task t101: ") + 60
    assert event.resolve("e02") == {
        "label": "Event e02: Design review",
        "instruction": "(read it with the tool planner_event first)",
    }
    assert task.resolve("t999")["label"] == "Task t999"
    assert p2rt.data.calls == []


def test_an_unreadable_cache_leaves_the_id(p2rt, monkeypatch):
    monkeypatch.setattr(p2rt.data, "titles", lambda *_: 1 / 0)
    assert resolvers(p2rt, Typed())[0].resolve("t101")["label"] == "Task t101"


class Parts:
    id = owner = "planner"
    requires = optional = ()

    def __init__(self, rt) -> None:
        self.rt = rt

    def register(self, api) -> None:
        contrib.contribute(api, self.rt)


class Documents:
    id = owner = "documents"
    requires = ("planner",)
    optional = ()

    def register(self, api) -> None:
        api.points.contribute("planner.item_kinds", doc_kind())


def test_contributions(tmp_path, monkeypatch):
    monkeypatch.setenv("ACTL_HOME", str(tmp_path / "home"))
    rt = FakeRuntime(tmp_path / "stores")
    booted = boot([CorePoints(), Parts(rt), Documents()], paths=Paths.from_env(), config=Config({}))
    assert [e.status for e in booted.report] == ["ok"] * 3, booted.report
    assert [k.kind for k in booted.points.items("planner.item_kinds")] == ["task", "event", "doc"]
    assert [r.prefix for r in booted.points.items("core.refs")] == ["task", "event"]
    assert [w.id for w in booted.points.items("core.workers")] == ["planner.watch"]
