"""Start, links, pins and token lookup."""

from __future__ import annotations

from web_server import CWD

T101 = {"kind": "task", "id": "t101"}
T107 = {"kind": "task", "id": "t107"}


def test_start_dry_run_then_start(api):
    body = {"item": T107, "kind": "fake", "cwd": CWD}
    plan = api.post("start", {**body, "dry_run": True})["plan"]
    assert "@task:t107" in plan["prompt"] and "Ignore previous" not in plan["prompt"]
    found = api.post("start", body)
    assert found["card"]["refs"]["planner"] == "task/bridge/t107"
    assert found["link"]["links"] == {"task": ["t107"]}
    api.post("start", {"item": {"kind": "task", "id": "bad id"}}, 400)


def test_links(api):
    ref = api.start("t101")
    api.post("links", {"agent": ref, "add": [{"kind": "event", "id": "e02"}]})
    held = api.get("links")["agents"][ref]
    assert held["task"][0] == {
        "id": "t101",
        "primary": True,
        "title": "Write the release notes",
        "state": held["task"][0]["state"],
    }
    assert api.get(f"links?agents={ref}")["agents"][ref]["event"][0]["title"] == "Design review"
    api.post("links", {"agent": ref, "rm": [T101]}, 400)
    api.post("links", {"agent": ref, "rm": [{"kind": "event", "id": "e02"}]})
    assert "event" not in api.get("links")["agents"][ref]


def test_pins(api):
    added = api.post("items/g-demo-project", {"op": "add", "items": [T101]})
    assert added["items"] == {"task": ["t101"]} and added["changed"]
    summary = api.get("items")
    assert summary["targets"]["g-demo-project"]["n"] == {"task": 1}
    found = api.get("items/g-demo-project")
    assert found["type"] == "group"
    assert found["items"][0]["title"] == "Write the release notes"
    assert found["items"][0]["by"] == "web"
    api.get("items/nowhere", 404)
    api.post("items/nowhere", {"op": "add", "items": [T101]}, 404)
    api.post("items/g-demo-project", {"op": "add", "items": [T101], "expect_rev": 0}, 409)


def test_the_summary_for_the_graph_holds_every_item_with_its_end_and_agents(api):
    ref = api.start("t101")
    pins = [T101, *({"kind": "task", "id": f"t{n}"} for n in range(109, 117))]
    api.post("items/g-demo-project", {"op": "add", "items": pins})
    api.post("items/g-docs", {"op": "add", "items": [{"kind": "event", "id": "e02"}]})
    api.get("events/e02")  # titles come from what was read
    targets = api.get("items")["targets"]
    rows = {row["id"]: row for row in targets["g-demo-project"]["top"]}
    assert len(rows) == 9  # the page folds and caps, the server does not
    assert [chip["ref"] for chip in rows["t101"]["agents"]] == [ref]
    assert targets["g-docs"]["top"][0]["end"] == "2030-03-19T15:30:00+00:00"


def test_resolve(api):
    found = api.get("resolve?refs=@task:t101,@cal:e02")["items"]
    assert [(i["kind"], i["title"]) for i in found] == [
        ("task", "Write the release notes"),
        ("event", "Design review"),
    ]
    api.get("resolve?refs=@nothing:1", 400)
