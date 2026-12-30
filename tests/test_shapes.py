from orberad_planner.data import shapes
from orberad_planner.testing import fixture_data

BEARER = "Authorization: Bearer abc.def.ghi"


def test_missing_keys_get_defaults_and_unknown_ones_are_dropped():
    row = shapes.task_row({"id": "t1", "extra": "x", "priority": "high", "due": "soon"})
    assert row == {
        "id": "t1",
        "title": "",
        "done": False,
        "due": None,
        "start": None,
        "end": None,
        "priority": 0,
        "project": None,
        "labels": [],
        "percent": 0,
        "repeat": None,
        "has_description": False,
        "checklist": None,
        "updated": "",
        "rev": "",
        "url": None,
    }


def test_rows_without_a_usable_id_are_dropped():
    for bad in (None, "t1", {}, {"id": 4}, {"id": "a b"}, {"id": "x" * 65}, {"id": "t1\n"}):
        assert shapes.task_row(bad) is None
        assert shapes.project(bad) is None and shapes.comment(bad) is None
    assert shapes.rows([{"id": "a"}, {"id": "../b"}], shapes.label, 5) == [
        {"id": "a", "title": "", "colour": ""}
    ]


def test_text_is_capped_and_redacted():
    full = shapes.task_full(
        {
            "id": "t1",
            "title": "password=hunter2hunter2 " + "x" * 400,
            "description": BEARER + " " + "y" * 9000,
            "url": "javascript:alert(1)",
            "comments": [{"id": f"c{n}", "text": "z" * 2000} for n in range(30)],
            "attachments": [{"name": "n" * 300, "bytes": 3}, {}],
            "related": [{"id": "t2", "title": "r" * 300}],
        }
    )
    assert len(full["title"]) == 300 and "hunter2" not in full["title"]
    assert len(full["description"]) == 8000 and "abc.def" not in full["description"]
    assert full["url"] is None
    assert full["comments"][0]["id"] == "c10" and len(full["comments"]) == 20
    assert len(full["comments"][0]["text"]) == 1000
    assert full["attachments"] == [{"name": "n" * 200, "bytes": 3}]
    assert len(full["related"][0]["title"]) == 120


def test_html_description_becomes_text():
    full = shapes.task_full(fixture_data.tasks()[0])
    assert full["description"] == "Steps\n\n- collect changes\n- [x] draft"
    assert "description_html" not in full and full["has_description"]


def test_calendar_colour_letter_hidden_and_hash_names():
    raw = {c["id"]: c for c in fixture_data.calendars()}
    work = shapes.calendar(raw["work"], {"work": {"colour": "#000000"}}, [], 0)
    assert work["colour"] == "#d9822b" and work["letter"] == "W" and not work["hidden"]
    prefs = {"holidays": {"name": "days off", "colour": "#111111"}}
    holidays = shapes.calendar(raw["holidays"], prefs, ["holidays"], 1)
    assert holidays["name"] == "days off" and holidays["letter"] == "D"
    assert holidays["colour"] == "#111111" and holidays["hidden"] and holidays["readonly"]
    long = shapes.calendar(raw[fixture_data.LONG_CALENDAR], {}, [], 14)
    assert long["name"] == "9f8e7…" and long["colour"] == shapes.PALETTE[2]
    uuid = {"id": "u", "name": "123e4567-e89b-12d3-a456-426614174000"}
    assert shapes.calendar(uuid, {}, [], 0)["name"] == "123e4…"


def test_events():
    events = {e["id"]: e for e in fixture_data.events()}
    all_day = shapes.event_row(events["e04"])
    assert all_day["all_day"] and all_day["end"] == "2030-03-23"
    assert shapes.event_row({**events["e04"], "cal": None}) is None
    assert shapes.event_row({**events["e04"], "start": "never"}) is None
    hostile = shapes.event_full(events["e09"])
    assert "hunter2" not in hostile["description"] and "<img" in hostile["description"]
    review = shapes.event_full(events["e02"])
    assert review["attendees_n"] == 2 and review["attendees"][1]["email"] == "bob@example.com"
    assert shapes.event_full({**events["e03"], "status": "odd"})["status"] == "confirmed"


def test_the_palette_has_twelve_colours():
    assert len(set(shapes.PALETTE)) == 12
