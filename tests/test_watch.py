"""The end-comment watcher."""
# ruff: noqa: F811 - fixtures imported from test_kinds

from __future__ import annotations

import pytest
from orberad.model.lifecycle import HandoffSpec
from orberad.model.types import Actor, Event

from orberad_planner.links import start
from orberad_planner.links.handoff import inherit_on_handoff
from orberad_planner.links.pins import Pins
from orberad_planner.links.store import Links
from orberad_planner.links.watch import EndWatcher, worker
from test_kinds import FakeRuntime, backend, p2rt  # noqa: F401

PERSON = Actor(surface="web", human=True, via="click", device="d1")
T101 = {"kind": "task", "id": "t101"}
GIVEN = {"kind": "fake", "cwd": "/home/alice/src/demo-project"}


def spawn(rt, **more) -> str:
    return start.start(rt, T101, {**GIVEN, **more}, PERSON)["card"]["ref"]


def state(rt, ref) -> str:
    return rt.backend().agent(ref).card.state


def finish(rt, ref) -> None:
    rt.backend().step(10)
    assert state(rt, ref) == "done"


def send(rt, ref, text) -> None:
    rt.backend().act(ref, "send", {"text": text}, PERSON)


def kill(rt, ref) -> None:
    card = rt.backend().agent(ref).card
    args = {"expect_since": card.state_since, "confirm_sid": card.sid}
    rt.backend().act(ref, "kill", args, PERSON)
    assert state(rt, ref) == "dead"


def test_done_is_commented_once_and_redacted(p2rt):
    ref = spawn(p2rt, name="scribe")
    watcher = EndWatcher(p2rt)
    assert watcher.pass_once()["commented"] == []
    send(p2rt, ref, "password=hunter2hunter2")
    finish(p2rt, ref)
    assert watcher.pass_once()["commented"] == [ref]
    ((task, text),) = p2rt.data.comments
    assert task == "t101"
    assert text.startswith("Agent scribe (fake on box1) finished:\n")
    assert "redacted" in text and "hunter2" not in text
    assert watcher.pass_once() == {"commented": [], "skipped": [], "errors": []}
    send(p2rt, ref, "again")
    watcher.pass_once()
    finish(p2rt, ref)
    watcher.pass_once()
    assert len(p2rt.data.comments) == 2


def test_the_answer_is_capped(p2rt, backend, monkeypatch):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    view = backend.agent(ref)
    view.record["last_output"] = "word " * 1000
    monkeypatch.setattr(backend, "agent", lambda _ref: view)
    EndWatcher(p2rt).pass_once()
    assert len(p2rt.data.comments[0][1].split("\n", 1)[1]) <= 1501


def test_dead_without_an_answer(p2rt):
    ref = spawn(p2rt, name="scribe")
    kill(p2rt, ref)
    watcher = EndWatcher(p2rt)
    watcher.pass_once()
    watcher.pass_once()
    assert p2rt.data.comments == [("t101", "Agent scribe ended without a final answer.")]


def test_dead_after_a_commented_answer_says_nothing(p2rt):
    ref = spawn(p2rt)
    watcher = EndWatcher(p2rt)
    finish(p2rt, ref)
    watcher.pass_once()
    kill(p2rt, ref)
    watcher.pass_once()
    assert len(p2rt.data.comments) == 1


def test_a_restart_does_not_comment_old_turns(p2rt):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    p2rt.store("watch").remove()  # as if this agent had never been followed
    again = EndWatcher(FakeRuntime(p2rt.directory, p2rt.backend()))
    again.pass_once()
    again.pass_once()
    assert again.rt.data.comments == []


def test_a_new_watcher_does_not_repeat_a_comment(p2rt):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    EndWatcher(p2rt).pass_once()
    again = EndWatcher(FakeRuntime(p2rt.directory, p2rt.backend()))
    again.pass_once()
    assert len(p2rt.data.comments) == 1 and again.rt.data.comments == []


def test_the_daily_cap(p2rt):
    p2rt.values["agent_comments_per_day"] = 2
    ref = spawn(p2rt)
    watcher = EndWatcher(p2rt)
    reports = []
    for turn in range(3):
        if turn:
            send(p2rt, ref, "more")
            watcher.pass_once()
        finish(p2rt, ref)
        reports.append(watcher.pass_once())
    assert len(p2rt.data.comments) == 2
    assert reports[2]["skipped"] == [ref]
    p2rt.backend().clock.advance(86400)
    send(p2rt, ref, "next day")
    watcher.pass_once()
    finish(p2rt, ref)
    watcher.pass_once()
    assert len(p2rt.data.comments) == 3


def test_a_failed_comment_is_retried_twice_then_dropped(p2rt, caplog):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    p2rt.data.fail = "upstream"
    watcher = EndWatcher(p2rt)
    for _ in range(5):
        watcher.pass_once()
    assert [c[0] for c in p2rt.data.calls].count("task_comment") == 3
    assert [r.levelname for r in caplog.records].count("ERROR") == 1
    p2rt.data.fail = ""
    watcher.pass_once()
    assert p2rt.data.comments == []


def test_a_retry_that_works_posts_one_comment(p2rt):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    p2rt.data.fail = "upstream"
    watcher = EndWatcher(p2rt)
    assert watcher.pass_once()["errors"] == [ref]
    p2rt.data.fail = ""
    assert watcher.pass_once()["commented"] == [ref]
    watcher.pass_once()
    assert len(p2rt.data.comments) == 1


def test_on_end_none_posts_nothing(p2rt):
    ref = spawn(p2rt, on_end="none")
    finish(p2rt, ref)
    EndWatcher(p2rt).pass_once()
    kill(p2rt, ref)
    EndWatcher(p2rt).pass_once()
    assert p2rt.data.comments == []


def test_another_source_gets_no_comment(p2rt):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    p2rt.data.source = "caldav"  # the id would name something else there
    EndWatcher(p2rt).pass_once()
    assert p2rt.data.comments == []


def test_a_handoff_inherits_and_only_the_successor_comments(p2rt, backend):
    old = spawn(p2rt)
    watcher = EndWatcher(p2rt)
    new_ref = backend.handoff(old, HandoffSpec(), PERSON)["card"].ref
    watcher.pass_once()
    assert Links(p2rt).of(new_ref) == {}  # the record's handoff_from alone gives nothing
    assert inherit_on_handoff(p2rt, handed(old, new_ref, surface="web", device="d1"))
    assert Links(p2rt).of(new_ref)["task"][0]["by"] == "handoff"
    if state(p2rt, old) != "dead":
        kill(p2rt, old)
    watcher.pass_once()
    assert not [t for _, t in p2rt.data.comments if "without a final answer" in t]
    p2rt.data.comments.clear()
    send(p2rt, new_ref, "carry on")
    watcher.pass_once()
    finish(p2rt, new_ref)
    assert watcher.pass_once()["commented"] == [new_ref]


def handed(source: str, successor: str, **data) -> Event:
    fields = {"key": source.split("/")[1], "to": successor, "id": "ho-1", "kind": "fake", **data}
    return Event("agent.handoff", fields, scope=source)


def test_a_handoff_by_an_agent_or_the_command_line_passes_nothing_on(p2rt, backend):
    old = spawn(p2rt)
    new_ref = backend.handoff(old, HandoffSpec(), PERSON)["card"].ref
    for data in (
        {"surface": "mcp"},
        {"surface": "cli"},
        {"surface": "web"},
        {"surface": "web", "device": "d1", "from": "box1/fake-other"},
    ):
        assert not inherit_on_handoff(p2rt, handed(old, new_ref, **data))
    EndWatcher(p2rt).pass_once()
    assert Links(p2rt).of(new_ref) == {}


def test_pins_of_vanished_groups_are_set_aside_hourly(p2rt, backend):
    Pins(p2rt).apply("g-docs", "add", [T101], registry=backend.groups(), by="web")
    watcher = EndWatcher(p2rt)
    watcher.pass_once()
    backend.group_op("rm", {"group": "g-docs", "yes": True}, PERSON, None)
    watcher.pass_once()
    assert Pins(p2rt).view()["targets"]  # not yet an hour
    backend.clock.advance(3601)
    watcher.pass_once()
    assert Pins(p2rt).view()["targets"] == {}


def test_no_links_asks_the_backend_for_no_agents(p2rt, backend):
    EndWatcher(p2rt).pass_once()
    assert not [method for method, _ in backend.calls if method == "fleet"]


@pytest.mark.parametrize("broken", [False, True])
def test_the_worker_runs_a_pass_and_never_raises(p2rt, backend, monkeypatch, broken):
    ref = spawn(p2rt)
    finish(p2rt, ref)
    if broken:
        monkeypatch.setattr(backend, "fleet", lambda **_: 1 / 0)
    item = worker(p2rt)
    assert (item.id, item.every, item.when) == ("planner.watch", 20.0, "always")
    item.run(None)
    assert len(p2rt.data.comments) == (0 if broken else 1)
