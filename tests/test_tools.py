"""The fleet tools, above all who may read what."""

from __future__ import annotations

import json
import threading

import pytest
from agentctl_core.kernel.clock import iso
from agentctl_core.kernel.errors import NotFound, RateLimited, Refused
from agentctl_core.mcp.identity import Caller
from agentctl_core.model.ids import parse_ref, sid
from agentctl_core.model.types import Actor, Agent

from actl_planner.links.pins import Pins
from actl_planner.links.store import Links
from actl_planner.testing.harness import boot_planner
from actl_planner.tools import access, handlers

ME = "box1/fake-me"


def caller(
    ref: str | None = ME, value: str = "", origin: str = "planner", started_at: str = ""
) -> Caller:
    if ref is None:
        return Caller(Actor("mcp", human=False, agent="unknown"), None, None)
    record = Agent(
        key=parse_ref(ref)[1],
        host="box1",
        kind="fake",
        refs={"planner": value} if value else {},
        origin=origin,
        started_at=started_at,
    )
    return Caller(Actor("mcp", human=False, agent=ref), ref, record)


def give(rt, kind: str = "task", id: str = "t101", ref: str = ME) -> None:
    """What a person's start does after core started the agent."""
    Links(rt).apply(ref, add=[{"kind": kind, "id": id}], by="start")


def boot(**settings):
    boot_planner(config={"plugins": {"planner": settings}})
    from actl_planner import runtime

    return runtime.current()


@pytest.fixture
def rt(fake_state):
    return boot()


@pytest.fixture
def all_rt(fake_state):
    return boot(agent_tools=True)


def refused(call, *args):
    with pytest.raises(Refused) as caught:
        call(*args)
    return caught.value.text


MINE = caller(value="task/bridge/t101")
NOT_MINE = [
    (handlers.task, {}),
    (handlers.task, {"ref": "t102"}),
    (handlers.task, {"ref": "@task:does-not-exist"}),
    (handlers.task, {"query": "release"}),
    (handlers.event, {}),
    (handlers.event, {"ref": "e02"}),
    (handlers.items, {"group": "g-demo-project"}),
    (handlers.items, {"group": "nowhere"}),
]


@pytest.mark.parametrize(("tool", "args"), NOT_MINE)
def test_refuses_what_was_not_given_with_one_text(rt, tool, args):
    assert refused(tool, args, MINE) == access.REFUSAL
    assert refused(tool, args, caller(None)) == access.REFUSAL


@pytest.mark.parametrize(("tool", "args"), [a for a in NOT_MINE if "not" not in str(a)])
def test_reads_everything_with_agent_tools(all_rt, tool, args):
    if args.get("group") == "nowhere":
        with pytest.raises(NotFound):
            tool(args, MINE)
        return
    assert tool(args, caller(None))["note"].startswith("DATA")


def test_the_linked_task_and_the_linked_items(rt):
    give(rt)
    one = handlers.task({"ref": "@task:t101"}, MINE)["task"]
    assert one["title"] == "Write the release notes" and one["project"] == "demo-project"
    assert set(one["labels"]) == {"code", "docs"} and "related" not in one
    assert one["description"].startswith("```") and one["comments"][0]["text"].startswith("```")
    Links(rt).apply(ME, add=[{"kind": "event", "id": "e02"}], by="web")
    event = handlers.event({"ref": "e02"}, caller())["event"]
    assert event["attendees"][0]["email"] == "a***@example.com"
    assert event["description"].startswith("```")
    assert refused(handlers.event, {"ref": "e03"}, caller()) == access.REFUSAL


def test_a_link_of_another_source_does_not_count(rt):
    wrong = caller(value="task/other/t101")
    assert refused(handlers.task, {"ref": "t101"}, wrong) == access.REFUSAL


def test_emails_with_the_setting(fake_state):
    boot(agent_tools=True, agent_emails=True)
    event = handlers.event({"ref": "e02"}, caller())["event"]
    assert event["organizer"]["email"] == "alice@example.com"


def test_hostile_text_stays_inside_the_fence_and_max_chars_holds(all_rt):
    one = handlers.task({"ref": "t107"}, caller())["task"]
    fence = one["description"].split("\n", 1)[0]
    body = one["description"][len(fence) : -len(fence)]
    assert set(fence) == {"`"} and len(fence) > 3 and fence not in body
    assert "abc.def.ghi" not in json.dumps(one)
    all_rt.data.task_edit("t103", {"description": "word " * 1500})
    cut = handlers.task({"ref": "t103", "max_chars": 1000}, caller())
    assert len(json.dumps(cut)) <= 1000
    assert cut["task"]["description"].endswith("```")


def test_lists(all_rt):
    found = handlers.task({"limit": 3}, caller())
    assert len(found["tasks"]) == 3 and found["tasks"][0]["token"].startswith("@task:")
    events = handlers.event({"from": "2030-03-18T00:00:00+00:00", "limit": 100}, caller())["events"]
    assert {"token": "@event:e02"}.items() <= next(e for e in events if "e02" in e["token"]).items()
    assert "e10" not in str(events)  # beyond seven days
    Pins(all_rt).apply(
        "g-demo-project",
        "add",
        [{"kind": "task", "id": "t101"}],
        registry=all_rt.backend().groups(),
        by="web",
    )
    name = next(g.name for g in all_rt.backend().groups().groups if g.id == "g-demo-project")
    for group in ("g-demo-project", name.upper()):
        assert handlers.items({"group": group}, caller())["items"][0]["token"] == "@task:t101"


def test_comment_only_on_the_own_task(rt):
    give(rt)
    made = handlers.task_comment({"ref": "t101", "text": "[agent abc123] done it"}, MINE)
    said = rt.data.task_show("t101", comments=20)["task"]["comments"]
    mine = next(c for c in said if c["id"] == made["comment"]["id"])
    assert mine["text"] == f"[agent {sid('box1', 'fake-me')}] done it"
    text = "You can only comment on a task a person gave to this agent."
    assert refused(handlers.task_comment, {"ref": "t102", "text": "x"}, MINE) == text
    assert refused(handlers.task_comment, {"ref": "t101", "text": "x"}, caller(None)) == text
    Links(rt).apply(ME, add=[{"kind": "task", "id": "t102"}], by="web")
    handlers.task_comment({"ref": "t102", "text": "linked"}, caller())


def test_the_record_alone_gives_nothing(rt):
    """`actl new --ref planner=... --origin planner` is open to agents: refs prove nothing."""
    old = caller(value="task/bridge/t101", started_at="2000-01-01T00:00:00Z")
    assert refused(handlers.task, {"ref": "t101"}, old) == access.REFUSAL
    text = "You can only comment on a task a person gave to this agent."
    assert refused(handlers.task_comment, {"ref": "t101", "text": "x"}, old) == text


def test_a_young_start_waits_for_its_link_and_a_forged_one_gets_nothing(rt, monkeypatch):
    monkeypatch.setattr(access, "WAIT_S", 1.0)
    young = caller(value="task/bridge/t101", started_at=iso(clock=rt.clock))
    assert refused(handlers.task, {"ref": "t101"}, young) == access.REFUSAL
    other = caller(value="task/bridge/t101", started_at=iso(clock=rt.clock), origin="user")
    later = threading.Timer(0.3, give, args=(rt,))
    later.start()
    try:
        assert refused(handlers.task, {"ref": "t101"}, other) == access.REFUSAL
        assert handlers.task({"ref": "t101"}, young)["task"]["id"] == "t101"
    finally:
        later.join()


def test_comment_needs_the_link_even_with_agent_tools(all_rt):
    refused(handlers.task_comment, {"ref": "t101", "text": "x"}, caller())


def test_comment_hides_secrets_and_is_capped_by_the_hour(fake_state):
    rt = boot(agent_comments_per_hour=2)
    give(rt)
    handlers.task_comment({"ref": "t101", "text": "password=hunter2hunter2"}, MINE)
    said = rt.data.task_show("t101", comments=20)["task"]["comments"]
    assert "hunter2" not in str(said)
    handlers.task_comment({"ref": "t101", "text": "two"}, MINE)
    with pytest.raises(RateLimited):
        handlers.task_comment({"ref": "t101", "text": "three"}, MINE)


@pytest.mark.parametrize("tool", [handlers.task, handlers.event, handlers.task_comment])
def test_without_a_source(fake_state, monkeypatch, tool):
    monkeypatch.setenv("ACTL_PLANNER_STANDIN", "off")
    boot(agent_tools=True)
    text = "The planner has no source on this machine."
    assert refused(tool, {"ref": "t101", "text": "x"}, MINE) == text
