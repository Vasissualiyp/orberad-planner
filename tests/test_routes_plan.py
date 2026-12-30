"""Status, Agenda, calendar and event routes."""

from __future__ import annotations

WEEK = "from=2030-03-18T00:00:00%2B00:00&to=2030-03-25T00:00:00%2B00:00"


def test_status(api):
    found = api.get("status")
    assert found["sources"]["tasks"]["configured"] and found["sources"]["calendar"]["ok"]
    assert [(k["kind"], k["can_start"]) for k in found["kinds"]] == [
        ("task", True),
        ("event", True),
    ]
    assert found["settings"] == {
        "week_start": 1,
        "agenda_days": 3,
        "hidden_calendars": [],
        "on_end": "comment",
    }


def test_agenda_defaults_to_today_and_the_next_days(api):
    ref = api.start("t101")
    found = api.get("agenda")
    ids = [e["id"] for e in found["events"]]
    assert "standup-20300318" in ids and "e10" not in ids
    assert [t["id"] for t in found["overdue"]] == ["t102"]
    assert "t101" in [t["id"] for t in found["due"]]
    assert found["agents"]["task:t101"][0]["ref"] == ref
    assert found["configured"] and found["as_of"] and found["missing"] == []
    assert isinstance(found["needs_you"], list)
    # the rows name their labels, so the answer carries the titles
    titles = {label["id"]: label["title"] for label in found["labels"]}
    assert titles["l-code"] == "code"


def test_a_calendar_gets_a_name_and_a_colour_of_the_persons(api):
    def work() -> dict:
        calendars = api.get(f"calendar?{WEEK}")["calendars"]
        return next(c for c in calendars if c["id"] == "work")

    api.post("calendars/work", {"name": "  Lab  ", "colour": "#00AA55"})
    assert (work()["name"], work()["colour"], work()["letter"]) == ("Lab", "#00aa55", "L")
    assert work()["own"] == {"name": "Lab", "colour": "#00aa55"}
    api.post("calendars/work", {"colour": ""})
    assert (work()["name"], work()["colour"]) == ("Lab", "#d9822b")
    api.post("calendars/work", {"name": ""})
    assert work()["name"] == "Work" and "own" not in work()
    for bad in ({"name": "x" * 61}, {"colour": "red"}, {"colour": "#12345"}, {"name": 3}, {}):
        api.post("calendars/work", bad, 400)
    api.post("calendars/work", {"hidden": True}, 400)
    api.post("calendars/not%20an%20id", {"name": "x"}, 400)


def test_agenda_refuses_a_long_window_and_a_bad_zone(api):
    api.get("agenda?from=2030-03-01T00:00:00%2B00:00&to=2030-04-01T00:00:00%2B00:00", 400)
    api.get("agenda?tz=Nowhere/Here", 400)


def test_calendar_and_pins_of_a_series(api):
    api.post(
        "items/g-demo-project",
        {"op": "add", "items": [{"kind": "event", "id": "s-standup", "series": True}]},
    )
    found = api.get(f"calendar?{WEEK}")
    assert {c["id"] for c in found["calendars"]} >= {"personal", "work", "holidays"}
    assert found["pins"]["event:s-standup"] == ["g-demo-project"]
    only = api.get(f"calendar?{WEEK}&cals=personal")
    assert {e["cal"] for e in only["events"]} == {"personal"}
    api.get("calendar", 400)


def test_one_event_and_what_can_be_done_with_it(api):
    found = api.get("events/e02")
    assert found["event"]["attendees"][0]["email"] == "alice@example.com"
    assert found["can"] == {"edit": True, "delete": True}
    assert api.get("events/e05")["can"] == {"edit": False, "delete": False}
    assert api.get("events/nothing", 404)["code"] == "not_found"


def test_add_edit_delete_and_sync(api):
    fields = {"cal": "work", "title": "Retro", "start": "2030-03-22T15:00:00+00:00"}
    preview = api.post("events", {**fields, "dry_run": True})
    assert preview["dry_run"] is True
    made = api.post("events", fields)["event"]
    moved = api.post(
        f"events/{made['id']}/edit",
        {"changes": {"start": "2030-03-22T16:00:00+00:00", "end": "2030-03-22T17:00:00+00:00"}},
    )
    assert moved["undo"]["changes"]["start"] == "2030-03-22T15:00:00+00:00"
    again = api.post(f"events/{made['id']}/edit", {"changes": {"title": "R"}, "rev": "r0"}, 409)
    assert again["code"] == "stale" and again["current_rev"]
    assert api.post(f"events/{made['id']}/delete", {}, 400)["code"] == "confirm_required"
    assert api.post(f"events/{made['id']}/delete", {"confirm": True}) == {"deleted": made["id"]}
    assert "synced_at" in api.post("calendar/sync")
    assert api.post("events", {**fields, "colour": "x"}, 400)["code"] == "bad_request"
