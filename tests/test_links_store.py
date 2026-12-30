"""Links between agents and items."""
# ruff: noqa: F811 - fixtures imported from test_kinds

from __future__ import annotations

import pytest
from agentctl_core.kernel.errors import Conflict

from actl_planner.links.store import CAP_AGENTS, CAP_PER_KIND, Links
from test_kinds import NOW, backend, p2rt  # noqa: F401

A = "box1/claude-0a1b2c3d4e5f"
B = "box1/claude-1a1b2c3d4e5f"
T101 = {"kind": "task", "id": "t101"}
E02 = {"kind": "event", "id": "e02"}
DAY = 86400


def test_add_and_remove(p2rt):
    links = Links(p2rt)
    answer = links.apply(A, add=[T101, E02], by="web")
    assert answer == {"rev": 1, "links": {"task": ["t101"], "event": ["e02"]}}
    row = links.of(A)["task"][0]
    assert (row["src"], row["by"]) == ("bridge", "web")
    assert p2rt.events == [("links", {"rev": 1})]
    assert links.apply(A, add=[T101], by="cli")["rev"] == 1  # nothing new, nothing written
    assert links.of(A)["task"][0]["by"] == "web"
    assert links.apply(A, rm=[T101, E02], by="web")["links"] == {}
    assert links.view()["agents"] == {}


def test_bad_input_changes_nothing(p2rt):
    links = Links(p2rt)
    for call in (
        {"add": [{"kind": "task", "id": "a b"}], "by": "web"},
        {"add": [T101], "by": "somebody"},
        {"add": [T101], "by": "web", "on_end": "maybe"},
    ):
        with pytest.raises(ValueError):
            links.apply(A, **call)
    with pytest.raises(ValueError):
        links.apply("no-slash", add=[T101], by="web")
    assert links.view() == {"rev": 0, "agents": {}}


def test_expect_rev(p2rt):
    links = Links(p2rt)
    links.apply(A, add=[T101], by="web", expect_rev=0)
    with pytest.raises(Conflict):
        links.apply(A, add=[E02], by="web", expect_rev=0)
    assert "event" not in links.of(A)


def test_the_primary_link_stays(p2rt):
    links = Links(p2rt)
    links.apply(A, add=[E02], by="start", primary=T101, on_end="comment")
    assert links.of(A)["task"][0]["primary"] is True
    assert links.of(A)["task"][0]["on_end"] == "comment"
    with pytest.raises(ValueError, match="stays linked"):
        links.apply(A, rm=[E02, T101], by="web")
    assert links.of(A)["event"]  # all or nothing
    links.apply(B, add=[T101], by="web")
    assert links.agents_of("task", "t101") == [A, B]


def test_primary_comes_first(p2rt):
    links = Links(p2rt)
    links.apply(B, add=[T101], by="web")
    links.apply(A, primary=T101, by="start")
    assert links.agents_of("task", "t101") == [A, B]


def test_cap_per_kind(p2rt):
    links = Links(p2rt)
    links.apply(A, add=[{"kind": "task", "id": f"t{n}"} for n in range(CAP_PER_KIND)], by="web")
    with pytest.raises(ValueError, match="at most"):
        links.apply(A, add=[{"kind": "task", "id": "one-more"}], by="web")
    assert len(links.of(A)["task"]) == CAP_PER_KIND


def test_cap_agents_drops_the_oldest_gone_first(p2rt):
    links = Links(p2rt)
    rows = {"task": [{"src": "bridge", "id": "t1", "at": "", "by": "web"}]}
    links._store.write({"agents": {f"box1/a{n}": rows for n in range(CAP_AGENTS)}})
    with pytest.raises(ValueError):
        links.apply(A, add=[T101], by="web")
    links.gc([f"box1/a{n}" for n in range(2, CAP_AGENTS)], NOW)
    links.apply(A, add=[T101], by="web")
    agents = links.view()["agents"]
    assert A in agents and "box1/a0" not in agents and "box1/a1" in agents


def test_inherit_once_and_the_comment_moves(p2rt):
    links = Links(p2rt)
    links.apply(A, add=[E02], by="start", primary=T101, on_end="comment")
    assert links.inherit(A, B) is True
    assert links.of(B)["task"][0]["by"] == "handoff"
    assert links.of(B)["task"][0]["primary"] is True
    assert links.of(B)["task"][0]["on_end"] == "comment"
    assert links.of(A)["task"][0]["on_end"] == "none"
    links.apply(B, rm=[E02], by="web")
    assert links.inherit(A, B) is False  # what was detached stays detached
    assert "event" not in links.of(B)
    assert links.inherit("box1/nobody", B) is False


def test_gc_keeps_an_absent_agent_for_30_days(p2rt):
    links = Links(p2rt)
    links.apply(A, add=[T101], by="web")
    assert links.gc([], NOW) == 0
    assert links.gc([], NOW + 29 * DAY) == 0
    assert links.gc([A], NOW + 29 * DAY) == 0  # back again: the clock starts over
    assert links.gc([], NOW + 40 * DAY) == 0
    assert links.gc([], NOW + 71 * DAY) == 1
    assert links.view()["agents"] == {}


def test_the_file_holds_ids_only(p2rt):
    Links(p2rt).apply(A, add=[{"kind": "task", "id": "t107"}], by="web")
    text = (p2rt.directory / "links.json").read_text()
    assert "t107" in text
    assert "vendor" not in text and "Ignore" not in text
