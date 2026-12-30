from orberad_planner.data.agenda import due_split
from orberad_planner.data.when import parse

DAY = parse("2030-03-18T00:00:00+00:00")
NOW = DAY + 10 * 3600


def task(ident, due, done=False):
    return {"id": ident, "due": due, "done": done}


def ids(tasks):
    return [t["id"] for t in tasks]


def test_due_and_overdue():
    tasks = [
        task("evening", "2030-03-18T17:00:00+00:00"),
        task("date", "2030-03-18"),
        task("morning", "2030-03-18T09:00:00+00:00"),
        task("old", "2030-03-15"),
        task("older-done", "2030-03-01", done=True),
        task("tomorrow", "2030-03-19T00:00:00+00:00"),
        task("none", None),
    ]
    found = due_split(tasks, DAY, DAY + 86400, NOW)
    assert ids(found["due"]) == ["morning", "evening", "date"]
    assert ids(found["overdue"]) == ["old", "morning"]


def test_a_date_becomes_overdue_the_next_local_day():
    tasks = [task("d", "2030-03-18")]
    midnight = DAY + 86400
    assert due_split(tasks, DAY, midnight, midnight - 2)["overdue"] == []
    assert ids(due_split(tasks, DAY, midnight, midnight)["overdue"]) == ["d"]
    # two hours east of UTC the day ends two hours earlier
    assert ids(due_split(tasks, DAY, midnight, midnight - 3600, 7200)["overdue"]) == ["d"]
