import pytest
from orberad.kernel.clock import FakeClock, parse

from orberad_planner.sources.base import SourceError
from orberad_planner.testing import fake_state as state_files
from orberad_planner.testing import fixture_data

WEEK = ("2030-03-18T00:00:00+00:00", "2030-03-25T00:00:00+00:00")


@pytest.fixture
def client(booted):
    return booted.services.require("command-bridge.client")


@pytest.fixture
def data(rt):
    rt.clock = FakeClock(parse(fixture_data.NOW))
    return rt.data


def stored(ident):
    return next(e for e in state_files.load("cal")["events"] if e["id"] == ident)


def test_list(data):
    found = data.cal_list(*WEEK)
    ids = [e["id"] for e in found["events"]]
    assert "e10" not in ids and {"standup-20300322", "e04", "e05", "e08", "e11"} <= set(ids)
    assert found["synced_at"] is None and not found["truncated"] and found["source"] == "bridge"
    by_id = {c["id"]: c for c in found["calendars"]}
    assert by_id["holidays"]["readonly"] and by_id["holidays"]["colour"]
    assert by_id[fixture_data.LONG_CALENDAR]["name"] == "9f8e7…"
    assert [e["cal"] for e in data.cal_list(*WEEK, cals=["holidays"])["events"]] == ["holidays"]
    assert data.cal_list(*WEEK, limit=2)["truncated"]


def test_calendar_settings_apply(fake_state):
    from orberad_planner import runtime
    from orberad_planner.testing.harness import boot_planner

    planner = {"calendars": {"work": {"name": "Office"}}, "hidden_calendars": ["holidays"]}
    boot_planner(config={"plugins": {"planner": planner}})
    found = {c["id"]: c for c in runtime.current().data.cal_list(*WEEK)["calendars"]}
    assert found["work"]["name"] == "Office" and found["work"]["letter"] == "O"
    assert found["holidays"]["hidden"] and not found["work"]["hidden"]


def test_show(data):
    assert (
        data.event_show("s-standup")["event"]["id"] == "standup-20300319"
    )  # 18th is over at 10:00
    assert data.event_show("e02")["event"]["attendees"][0]["partstat"] == "accepted"


def test_add_and_dry_run(data):
    fields = {"cal": "personal", "title": "Walk", "start": "2030-03-19T12:00:00+00:00"}
    preview = data.event_add(fields, dry_run=True)
    assert preview["event"]["id"] == "" and "Walk" in preview["preview"]
    made = data.event_add(fields)["event"]
    assert made["end"] == "2030-03-19T13:00:00+00:00" and stored(made["id"])["title"] == "Walk"
    day = data.event_add({"cal": "work", "title": "Off", "start": "2030-03-27"})["event"]
    assert day["all_day"] and day["end"] == "2030-03-28"
    with pytest.raises(SourceError) as refused:
        data.event_add({"cal": "holidays", "title": "x", "start": "2030-03-27"})
    assert refused.value.kind == "forbidden"


def fields(**extra):
    return {"cal": "work", "title": "t", "start": "2030-03-19T12:00:00+00:00", **extra}


REFUSED = [
    ("event_add", (fields(cal=""),), "cal: required"),
    ("event_add", (fields(end="2030-03-19T12:00:00+00:00"),), "after the start"),
    ("event_add", (fields(end="2030-03-20"),), "all-day"),
    ("event_add", (fields(start="2030-03-20", end="2030-03-20"),), "after the start"),
    ("event_add", (fields(all_day=True),), "all-day"),
    ("event_add", (fields(location="x" * 301),), "location"),
    ("event_add", (fields(attendees=[]),), "unexpected field: attendees"),
    ("event_edit", ("e02", {}), "nothing to change"),
    ("event_edit", ("e02", {"cal": "work"}), "unexpected field: cal"),
]


@pytest.mark.parametrize(("method", "args", "message"), REFUSED)
def test_refusals_ask_the_source_nothing(data, client, method, args, message):
    with pytest.raises(ValueError, match=message):
        getattr(data, method)(*args)
    assert client.calls == []


def test_bad_scope_and_window(data, client):
    for call in (
        lambda: data.event_delete("e02", scope="some"),
        lambda: data.event_edit("e02", {"title": "x"}, scope="some"),
        lambda: data.cal_list("2030-03-01", "2030-06-01"),
    ):
        with pytest.raises(ValueError):
            call()
    assert client.calls == []


def test_move_sends_only_the_times_and_undo_restores(data, client):
    moved = {"start": "2030-03-21T15:00:00+00:00", "end": "2030-03-21T16:00:00+00:00"}
    found = data.event_edit("e03", {"title": "Dentist", **moved})
    sent = next(c for c in client.calls if c["verb"] == "cal.edit")
    assert sent["params"] == {"id": "e03", **moved} and sent["if_rev"] == "r1"
    undo = found["undo"]
    assert undo["changes"]["start"] == "2030-03-20T16:00:00+00:00" and undo["rev"] == "r2"
    data.event_edit("e03", undo["changes"], scope=undo["scope"], rev=undo["rev"])
    assert stored("e03")["start"] == "2030-03-20T16:00:00+00:00"


def test_resize_checks_the_new_end_against_the_old_start(data):
    with pytest.raises(ValueError, match="after the start"):
        data.event_edit("e03", {"end": "2030-03-20T15:00:00+00:00"})
    assert stored("e03")["rev"] == "r1"


def test_to_all_day_and_back(data):
    found = data.event_edit("e03", {"start": "2030-03-20", "end": "2030-03-21", "all_day": True})
    assert found["event"]["all_day"]
    data.event_edit("e03", found["undo"]["changes"])
    assert stored("e03")["start"] == "2030-03-20T16:00:00+00:00" and not stored("e03")["all_day"]


def test_a_repeating_event_needs_a_scope(data):
    with pytest.raises(SourceError) as refused:
        data.event_edit("standup-20300319", {"title": "Sync"})
    assert refused.value.kind == "usage" and "all events" in refused.value.message
    data.event_edit("standup-20300319", {"title": "Sync"}, scope="one")
    assert stored("standup-20300320")["title"] == "Team stand-up"
    data.event_edit(
        "standup-20300320",
        {"start": "2030-03-20T10:00:00+00:00", "end": "2030-03-20T10:15:00+00:00"},
        scope="all",
    )
    assert stored("standup-20300322")["start"] == "2030-03-22T10:00:00+00:00"


def test_preview_lock_delete_and_read_only(data, booted):
    preview = data.event_edit("e03", {"title": "Checkup"}, dry_run=True)
    assert preview["dry_run"] and stored("e03")["title"] == "Dentist"
    with pytest.raises(SourceError) as locked:
        data.event_edit("e03", {"title": "Checkup"}, rev="r9")
    assert locked.value.kind == "lock" and locked.value.current_rev == "r1"
    with pytest.raises(SourceError) as forbidden:
        data.event_delete("e05")
    assert forbidden.value.kind == "forbidden"
    assert data.event_delete("e03") == {"deleted": "e03"}
    assert "e03" not in [e["id"] for e in data.cal_list(*WEEK)["events"]]
    journal = "".join(p.read_text() for p in booted.paths.journal_dir.glob("*.jsonl"))
    assert journal.count('"what":"calendar"') == 1 and "Checkup" not in journal


def test_sync(data):
    assert data.cal_sync() == {"synced_at": fixture_data.NOW}
    assert data.cal_list(*WEEK)["synced_at"] == fixture_data.NOW


def test_titles_of_events_and_series(data, client):
    data.cal_list(*WEEK)
    before = len(client.calls)
    found = data.titles("event", ["e02", "s-standup", "standup-20300318", "e05", "nope"])
    assert found["e02"] == {
        "title": "Design review",
        "when": "2030-03-19T14:00:00+00:00",
        "end": "2030-03-19T15:30:00+00:00",
        "state": "ok",
    }
    assert found["s-standup"]["when"] == "2030-03-19T09:00:00+00:00"
    assert found["standup-20300318"]["state"] == "past" and found["e05"]["state"] == "ok"
    assert "nope" not in found and len(client.calls) == before
