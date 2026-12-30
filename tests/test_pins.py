"""Items pinned to groups and projects."""
# ruff: noqa: F811 - fixtures imported from test_kinds

from __future__ import annotations

from dataclasses import replace

import pytest
from orberad.kernel.errors import NotFound

from orberad_planner.links.pins import CAP_PER_KIND, Pins
from test_kinds import NOW, backend, p2rt  # noqa: F401

T101 = {"kind": "task", "id": "t101"}
T102 = {"kind": "task", "id": "t102"}
SERIES = {"kind": "event", "id": "s-standup", "series": True}
DEMO, DOCS = "g-demo-project", "g-docs"
DAY = 86400


@pytest.fixture
def registry(backend):
    return backend.groups()


def pin(rt, registry, target, *items, op="add", **more):
    return Pins(rt).apply(target, op, list(items), registry=registry, by="web", **more)


def test_add_and_remove(p2rt, registry):
    answer = pin(p2rt, registry, DEMO, T101, SERIES)
    assert answer["items"] == {"task": ["t101"], "event": ["s-standup"]}
    assert answer["changed"] is True
    assert Pins(p2rt).of(DEMO)["event"][0]["series"] is True
    assert pin(p2rt, registry, DEMO, T101)["changed"] is False
    assert p2rt.events == [("items", {"rev": 1})]
    pin(p2rt, registry, DEMO, T101, SERIES, op="rm")
    assert Pins(p2rt).view()["targets"] == {}


def test_projects_are_targets_and_one_item_has_several(p2rt, registry):
    project = registry.projects[0].id
    pin(p2rt, registry, DEMO, T101)
    pin(p2rt, registry, project, T101)
    assert sorted(Pins(p2rt).owners()["task:t101"]) == sorted([DEMO, project])


def test_move_and_copy(p2rt, registry):
    pin(p2rt, registry, DEMO, T101, T102)
    answer = pin(p2rt, registry, DEMO, T101, op="move", to=DOCS)
    assert answer["items"] == {"task": ["t102"]}
    assert answer["to_items"] == {"task": ["t101"]}
    answer = pin(p2rt, registry, DEMO, T102, op="move", to=DOCS, copy=True)
    assert answer["items"] == {"task": ["t102"]}
    assert answer["to_items"] == {"task": ["t101", "t102"]}


def test_move_is_atomic(p2rt, registry):
    pin(p2rt, registry, DEMO, T101)
    full = [{"kind": "task", "id": f"x{n}"} for n in range(CAP_PER_KIND)]
    for start in range(0, CAP_PER_KIND, 50):
        pin(p2rt, registry, DOCS, *full[start : start + 50])
    with pytest.raises(ValueError, match="at most"):
        pin(p2rt, registry, DEMO, T101, op="move", to=DOCS)
    assert Pins(p2rt).of(DEMO)["task"][0]["id"] == "t101"
    assert len(Pins(p2rt).of(DOCS)["task"]) == CAP_PER_KIND


def test_total_cap(p2rt, registry, monkeypatch):
    monkeypatch.setattr("orberad_planner.links.pins.CAP_TOTAL", 2)
    pin(p2rt, registry, DEMO, T101, T102)
    with pytest.raises(ValueError, match="in all"):
        pin(p2rt, registry, DOCS, T101)
    pin(p2rt, registry, DEMO, T101, op="move", to=DOCS)  # moving adds nothing


def test_refusals(p2rt, registry):
    for target in ("g-nope", "p-nope", "", "x" * 300):
        with pytest.raises(NotFound) as caught:
            pin(p2rt, registry, target, T101)
        assert str(caught.value) == "no such group or project"
    archived = replace(
        registry, groups=tuple(replace(g, archived=True) for g in registry.groups), projects=()
    )
    with pytest.raises(NotFound, match="no such group or project"):
        pin(p2rt, archived, DEMO, T101)
    with pytest.raises(ValueError, match="Ungrouped is not a group"):
        pin(p2rt, registry, "__none", T101)
    for call in ({"op": "swap"}, {"op": "move"}, {"op": "move", "to": DEMO}):
        with pytest.raises(ValueError):
            pin(p2rt, registry, DEMO, T101, **call)
    for items in ([], [T101] * 51):
        with pytest.raises(ValueError):
            pin(p2rt, registry, DEMO, *items)
    assert Pins(p2rt).view() == {"rev": 0, "targets": {}}


def without(registry, gid):
    return replace(
        registry,
        groups=tuple(g for g in registry.groups if g.id != gid),
        projects=tuple(p for p in registry.projects if p.group != gid),
    )


def test_reconcile_sets_aside_brings_back_and_drops(p2rt, registry):
    pins = Pins(p2rt)
    pin(p2rt, registry, DEMO, T101)
    assert pins.reconcile(registry, NOW) is False
    assert pins.reconcile(without(registry, DEMO), NOW) is True
    assert pins.view()["targets"] == {}
    assert pins.reconcile(without(registry, DEMO), NOW + 13 * DAY) is False
    assert pins.reconcile(registry, NOW + 13 * DAY) is True
    assert pins.of(DEMO)["task"][0]["id"] == "t101"
    pins.reconcile(without(registry, DEMO), NOW)
    assert pins.reconcile(without(registry, DEMO), NOW + 15 * DAY) is True
    assert pins.reconcile(registry, NOW + 15 * DAY) is False
    assert pins.view()["targets"] == {}


def test_a_stale_registry_decides_nothing(p2rt, registry):
    pin(p2rt, registry, DEMO, T101)
    assert Pins(p2rt).reconcile(replace(registry, groups=(), stale=True), NOW) is False
    assert Pins(p2rt).of(DEMO)


def test_summary_resolves_each_kind_once(p2rt, registry):
    pin(p2rt, registry, DEMO, T101, T102, {"kind": "event", "id": "e02"})
    pin(p2rt, registry, DOCS, T101, {"kind": "task", "id": "t106"})
    p2rt.data.calls.clear()
    summary = Pins(p2rt).summary(registry, top=2)
    assert [c[0] for c in p2rt.data.calls].count("tasks_list") == 1
    assert summary["targets"][DEMO]["n"] == {"task": 2, "event": 1}
    assert len(summary["targets"][DEMO]["top"]) == 2
    docs = {row["id"]: row for row in summary["targets"][DOCS]["top"]}
    assert docs["t106"] == {
        "kind": "task",
        "id": "t106",
        "title": "Old done task",
        "when": None,
        "state": "done",
    }
    assert summary["index"]["task:t101"] == [DEMO, DOCS]
    assert Pins(p2rt).summary(without(registry, DOCS))["index"]["task:t101"] == [DEMO]


def test_no_title_is_stored(p2rt, registry):
    pin(p2rt, registry, DEMO, {"kind": "task", "id": "t107"})
    Pins(p2rt).summary(registry)
    text = (p2rt.directory / "pins.json").read_text()
    assert "t107" in text and "vendor" not in text


def test_pins_follow_a_merged_group(p2rt, backend):
    registry = backend.groups()
    pins = Pins(p2rt)
    pins.apply(DEMO, "add", [{"kind": "task", "id": "t101"}], registry=registry, by="web")
    other = next(g.id for g in registry.groups if g.id not in (DEMO, "__none") and not g.archived)
    merged = replace(
        registry,
        groups=tuple(g for g in registry.groups if g.id != DEMO),
        projects=tuple(p for p in registry.projects if p.group != DEMO),
        gone={DEMO: "g-middle", "g-middle": other},
    )
    assert pins.reconcile(merged, 1000.0)
    assert [r["id"] for r in pins.of(other)["task"]] == ["t101"]
    assert pins.of(DEMO) == {}
