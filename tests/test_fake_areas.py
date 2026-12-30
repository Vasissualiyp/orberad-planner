import pytest

from orberad_planner.testing import fake_cal, fake_state, fake_tasks, fixture_data

pytestmark = pytest.mark.usefixtures("fake_state")


def call(area, verb, params=None, **request):
    write = bool(area.VERBS.get(verb, {}).get("write"))
    return area.handle(verb, {"params": params or {}, "write": write, **request}, None)


def test_every_task_verb():
    assert set(fake_tasks.VERBS) == {"list", "show", "add", "edit", "done", "comment"}
    assert len(call(fake_tasks, "list")["tasks"]) == 39
    assert call(fake_tasks, "show", {"id": "t107"})["task"]["description"].endswith("abc.def.ghi")
    assert call(fake_tasks, "add", {"title": "n"})["task"]["rev"] == "r1"
    assert call(fake_tasks, "edit", {"id": "t103", "title": "n"})["task"]["rev"] == "r2"
    assert call(fake_tasks, "done", {"id": "t103", "done": True})["task"]["rev"] == "r3"
    assert call(fake_tasks, "comment", {"id": "t103", "text": "ok"})["comment"]["author"] == "you"
    assert call(fake_tasks, "show", {"id": "t103"})["task"]["rev"] == "r4"


def test_every_calendar_verb():
    assert set(fake_cal.VERBS) == {"list", "show", "add", "edit", "delete", "sync"}
    window = {"from": "2030-03-18", "to": "2030-03-19"}
    assert {"e05", "e06"} <= {e["id"] for e in call(fake_cal, "list", window)["events"]}
    assert call(fake_cal, "show", {"id": "e02"})["event"]["organizer"]["name"] == "alice"
    new = {"cal": "work", "title": "n", "start": "2030-03-18T12:00:00+00:00"}
    assert call(fake_cal, "add", new)["event"]["rev"] == "r1"
    assert call(fake_cal, "edit", {"id": "e02", "location": "Room 3"})["event"]["rev"] == "r2"
    scoped = {"id": "s-standup", "scope": "all"}
    assert call(fake_cal, "delete", scoped)["deleted"] == "s-standup"
    assert not [e for e in fake_state_events() if e["series"]]
    assert call(fake_cal, "sync")["synced_at"] == fixture_data.NOW


def fake_state_events():
    return fake_state.load("cal")["events"]


@pytest.mark.parametrize(
    ("area", "verb", "params"),
    [
        (fake_tasks, "add", {"title": "n"}),
        (fake_tasks, "done", {"id": "t103", "done": True}),
        (fake_cal, "delete", {"id": "e02"}),
        (fake_cal, "sync", {}),
    ],
)
def test_a_write_needs_the_flag(area, verb, params):
    with pytest.raises(Exception) as found:
        area.handle(verb, {"params": params}, None)
    assert found.value.kind == "usage"


def test_a_wrong_revision_is_a_lock():
    for area, verb, params in (
        (fake_tasks, "edit", {"id": "t103", "title": "n"}),
        (fake_cal, "edit", {"id": "e02", "title": "n"}),
        (fake_cal, "delete", {"id": "e02"}),
    ):
        with pytest.raises(Exception) as found:
            call(area, verb, params, if_rev="r7")
        assert found.value.kind == "lock" and found.value.current_rev == "r1"


def test_a_dry_run_changes_nothing():
    before = fake_state_events(), fake_state.load("tasks")
    for area, verb, params in (
        (fake_tasks, "add", {"title": "n"}),
        (fake_tasks, "edit", {"id": "t103", "labels": ["brand new"]}),
        (fake_tasks, "done", {"id": "t103", "done": True}),
        (fake_cal, "edit", {"id": "e02", "title": "n"}),
        (fake_cal, "delete", {"id": "e02"}),
        (fake_cal, "sync", {}),
    ):
        answer = call(area, verb, params, dry_run=True)
        assert answer["ok"]
    assert (fake_state_events(), fake_state.load("tasks")) == before


def test_the_state_is_per_directory(tmp_path, monkeypatch):
    for name in ("a", "b"):
        monkeypatch.setenv("ORBERAD_PLANNER_FAKE_STATE", str(tmp_path / name))
        if name == "a":
            call(fake_tasks, "done", {"id": "t104", "done": True})
    assert not call(fake_tasks, "show", {"id": "t104"})["task"]["done"]
    monkeypatch.setenv("ORBERAD_FAKE_BRIDGE_STATE", str(tmp_path / "a"))
    assert call(fake_tasks, "show", {"id": "t104"})["task"]["done"]


def test_no_directory_no_state(monkeypatch):
    monkeypatch.delenv("ORBERAD_PLANNER_FAKE_STATE", raising=False)
    monkeypatch.delenv("ORBERAD_FAKE_BRIDGE_STATE", raising=False)
    with pytest.raises(RuntimeError, match="temporary directory"):
        fake_state.load("tasks")


def test_the_update_time_can_be_set(fake_state, monkeypatch):
    monkeypatch.setenv("ORBERAD_PLANNER_FAKE_NOW", "2030-04-01T00:00:00+00:00")
    found = call(fake_tasks, "done", {"id": "t104", "done": True})
    assert found["task"]["updated"] == "2030-04-01T00:00:00+00:00"
