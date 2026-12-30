"""Task routes."""

from __future__ import annotations


def test_list_has_agents_and_pins(api):
    ref = api.start("t101")
    api.post("items/g-demo-project", {"op": "add", "items": [{"kind": "task", "id": "t103"}]})
    found = api.get("tasks")
    rows = {t["id"]: t for t in found["tasks"]}
    assert rows["t101"]["agents"][0]["ref"] == ref
    assert rows["t103"]["pins"] == ["g-demo-project"]
    assert found["projects"] and found["labels"] and found["configured"]


def test_linked_and_group_filters(api):
    assert api.get("tasks?linked=1")["tasks"] == []
    api.start("t101")
    assert [t["id"] for t in api.get("tasks?linked=1")["tasks"]] == ["t101"]
    api.post("items/g-demo-project", {"op": "add", "items": [{"kind": "task", "id": "t103"}]})
    found = api.get("tasks?group=g-demo-project")
    assert "t103" in [t["id"] for t in found["tasks"]]
    assert found["projects"]


def test_filters_and_paging(api):
    assert [t["id"] for t in api.get("tasks?due=overdue")["tasks"]] == ["t102"]
    first = api.get("tasks?limit=10")
    assert len(first["tasks"]) == 10 and first["next"]
    second = api.get(f"tasks?limit=10&cursor={first['next']}")
    assert {t["id"] for t in first["tasks"]}.isdisjoint(t["id"] for t in second["tasks"])
    api.get("tasks?limit=301", 400)
    api.get("tasks?linked=maybe", 400)


def test_one_task(api):
    found = api.get("tasks/t101?comments=1")
    assert len(found["task"]["comments"]) == 1
    assert found["can"] == {"edit": True, "done": True, "comment": True}
    api.get("tasks/nothing", 404)


def test_add_edit_done_comment(api):
    made = api.post("tasks", {"title": "Order toner", "project": "home"})["task"]
    edited = api.post(f"tasks/{made['id']}/edit", {"changes": {"priority": 2}})
    assert edited["undo"]["changes"] == {"priority": 0}
    done = api.post(f"tasks/{made['id']}/done", {"done": True})
    assert done["task"]["done"] and done["undo"]["done"] is False
    said = api.post(f"tasks/{made['id']}/comment", {"text": "ordered"})
    assert said["comment"]["text"] == "ordered"
    assert api.post("tasks", {"title": "x", "dry_run": True})["dry_run"] is True
    api.post("tasks/t101/done", {"done": "yes"}, 400)
