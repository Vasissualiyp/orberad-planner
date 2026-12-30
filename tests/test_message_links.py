"""A token a person types links the item; nothing else in a message does."""

from __future__ import annotations

from orberad.model.types import Event

from orberad_planner.links.refs import resolvers
from orberad_planner.links.store import Links
from orberad_planner.links.typed import Typed, link_message

AGENT = "box1/fake-me"


def sent(refs, **data):
    fields = {"key": "fake-me", "surface": "web", "device": "d1", "refs": refs, **data}
    return Event("agent.sent", fields, scope=AGENT)


def test_a_typed_token_links_once(rt):
    typed = Typed()
    task, event = resolvers(rt, typed)
    task.resolve("t101")
    event.resolve("e02")
    link_message(rt, typed, sent(["task:t101.", "event:e02", "task:t102"]))
    held = Links(rt).of(AGENT)
    assert [(r["id"], r["by"]) for r in held["task"]] == [("t101", "message")]
    assert [r["id"] for r in held["event"]] == ["e02"]
    Links(rt).apply(AGENT, rm=[{"kind": "task", "id": "t101"}], by="web")
    link_message(rt, typed, sent(["task:t101"]))
    assert "task" not in Links(rt).of(AGENT)


def test_only_a_person_on_the_web(rt):
    typed = Typed()
    task, _ = resolvers(rt, typed)
    for change in ({"from": "box1/fake-other"}, {"surface": "cli"}, {"surface": "mcp"},
                   {"device": ""}):  # fmt: skip
        task.resolve("t101")
        link_message(rt, typed, sent(["task:t101"], **change))
    assert Links(rt).view()["agents"] == {}


def test_a_title_cannot_look_like_a_token(rt):
    rt.data.task_edit("t103", {"title": "see @task:t105 and bob@example.com"})
    rt.data.task_show("t103")
    label = resolvers(rt, Typed())[0].resolve("t103")["label"]
    assert "@task:" not in label and "@ task:t105" in label and "bob@example.com" in label
