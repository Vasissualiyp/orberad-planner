"""Agent chips."""
# ruff: noqa: F811 - fixtures imported from test_kinds

from __future__ import annotations

from dataclasses import replace

from orberad.model.agent import ATTENTION_STATES

from orberad_planner.links.chips import chip, chips_for, needs_you
from orberad_planner.links.store import Links
from test_kinds import backend, p2rt  # noqa: F401


def with_refs(fleet, ref, value):
    cards = tuple(replace(c, refs={"planner": value}) if c.ref == ref else c for c in fleet.cards)
    return replace(fleet, cards=cards)


def test_chips_from_the_record_and_the_links(p2rt, backend):
    fleet = backend.fleet()
    first, second = fleet.cards[0], fleet.cards[1]
    links = Links(p2rt)
    links.apply(first.ref, add=[{"kind": "task", "id": "t101"}], by="web")
    links.apply("box1/gone", add=[{"kind": "task", "id": "t101"}], by="web")
    fleet = with_refs(fleet, second.ref, "task/bridge/t101")
    found = chips_for(p2rt, fleet, "task", ["t101", "t102"])
    assert found["t102"] == []
    assert [(c["ref"], c["primary"]) for c in found["t101"]] == [
        (second.ref, True),
        (first.ref, False),
    ]
    assert chips_for(p2rt, fleet, "event", ["t101"]) == {"t101": []}


def test_chip_shape(backend):
    card = backend.fleet().cards[0]
    assert chip(card, True) == {
        "ref": card.ref,
        "sid": card.sid,
        "name": card.name or "",
        "state": card.state,
        "word": card.word,
        "primary": True,
    }


def test_needs_you(backend):
    fleet = backend.fleet(all=True)
    waiting = [
        c.ref for c in fleet.cards if c.main and not c.dismissed and c.state in ATTENTION_STATES
    ]
    assert waiting
    assert [c["ref"] for c in needs_you(fleet, limit=100)] == waiting
    assert [c["ref"] for c in needs_you(fleet, limit=1)] == waiting[:1]
