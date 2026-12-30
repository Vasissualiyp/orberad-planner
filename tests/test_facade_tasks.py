import pytest

from orberad_planner.sources.base import SourceError
from orberad_planner.testing import fake_state as state_files


@pytest.fixture
def client(booted):
    return booted.services.require("command-bridge.client")


@pytest.fixture
def data(rt):
    return rt.data


def stored(ident):
    return next(t for t in state_files.load("tasks")["tasks"] if t["id"] == ident)


def journaled(booted):
    lines = []
    for path in sorted(booted.paths.journal_dir.glob("*.jsonl")):
        lines += [line for line in path.read_text().splitlines() if "planner.changed" in line]
    return lines


def test_status_and_support(data):
    assert data.source_id("tasks") == "bridge" and data.supports("tasks", "add")
    assert data.status()["tasks"]["configured"]


def test_list(data):
    found = data.tasks_list()
    assert found["total"] == 39 and len(found["tasks"]) == 39 and found["next"] is None
    assert found["source"] == "bridge" and found["as_of"] == "2030-03-18T10:00:00+00:00"
    assert "stale" not in found and [p["id"] for p in found["projects"]] == [
        "inbox",
        "demo",
        "home",
    ]
    assert [t["id"] for t in data.tasks_list(due="overdue")["tasks"]] == ["t102"]
    assert [t["id"] for t in data.tasks_list(due="today")["tasks"]] == ["t101"]
    assert "t104" in [t["id"] for t in data.tasks_list(due="none")["tasks"]]
    assert [t["id"] for t in data.tasks_list(label="l-urgent")["tasks"]] == ["t102"]
    assert [t["id"] for t in data.tasks_list(ids=["t106"], done=True)["tasks"]] == ["t106"]
    assert data.tasks_list(ids=[])["tasks"] == []
    first = data.tasks_list(project="inbox", limit=30)
    rest = data.tasks_list(project="inbox", limit=30, cursor=first["next"])
    assert len(first["tasks"]) == 30 and len(rest["tasks"]) == 3 and rest["next"] is None


def test_show(data):
    task = data.task_show("t101", comments=1)["task"]
    assert task["comments"][0]["author"] == "bob" and len(task["comments"]) == 1
    assert task["checklist"] == {"done": 2, "total": 5}
    with pytest.raises(SourceError) as missing:
        data.task_show("t999")
    assert missing.value.kind == "not_found"


def test_add_and_dry_run(data, booted):
    preview = data.task_add({"magic": "Order ink *code +Home !2 tomorrow"}, dry_run=True)
    assert preview["dry_run"] and preview["task"]["id"] == ""
    assert preview["task"]["project"] == "home" and preview["task"]["due"] == "2030-03-19"
    assert data.tasks_list()["total"] == 39 and journaled(booted) == []
    made = data.task_add({"title": "Order ink", "labels": ["code", "new one"], "priority": 2})
    assert made["task"]["id"] == "t141" and made["task"]["labels"] == ["l-code", "l-new-one"]
    assert stored("t141")["title"] == "Order ink"
    assert '"what":"tasks"' in journaled(booted)[0]
    assert "Order ink" not in journaled(booted)[0]


REFUSED = [
    ("task_add", ({},), "one of the two"),
    ("task_add", ({"title": "a", "magic": "b"},), "one of the two"),
    ("task_add", ({"title": "a\nb"},), "one line"),
    ("task_add", ({"title": "x" * 301},), "title"),
    ("task_add", ({"title": "a", "owner": "b"},), "unexpected field: owner"),
    ("task_add", ({"title": "a", "priority": 6},), "priority"),
    ("task_add", ({"title": "a", "priority": True},), "priority"),
    ("task_add", ({"title": "a", "due": "soon"},), "due"),
    ("task_add", ({"title": "a", "labels": ["x"] * 21},), "labels"),
    ("task_add", ({"title": "a", "description": "d" * 8001},), "description"),
    ("task_edit", ("t101", {}), "nothing to change"),
    ("task_edit", ("t101", {"done": True}), "unexpected field: done"),
    ("task_edit", ("t101", {"description": "a ‹redacted:secret›"}), "hidden secret"),
    ("task_edit", ("a b", {"title": "x"}), "not an id"),
    ("task_done", ("t101", "yes"), "true or false"),
    ("task_comment", ("t101", "  "), "text"),
    ("task_comment", ("t101", "x" * 4001), "text"),
    ("task_show", ("../x",), "not an id"),
]


@pytest.mark.parametrize(("method", "args", "message"), REFUSED)
def test_refusals_ask_the_source_nothing(data, client, method, args, message):
    with pytest.raises(ValueError, match=message):
        getattr(data, method)(*args)
    assert client.calls == []


def test_bad_list_arguments(data, client):
    for options in ({"due": "later"}, {"limit": 0}, {"project": "a b"}, {"ids": ["x"] * 201}):
        with pytest.raises(ValueError):
            data.tasks_list(**options)
    assert client.calls == []


def test_edit_sends_only_what_changed_and_can_be_undone(data, client, booted):
    changes = {"title": "Buy printer paper", "priority": 2, "due": "2030-03-20"}
    found = data.task_edit("t104", changes)
    sent = [c for c in client.calls if c["verb"] == "tasks.edit"]
    assert sent[0]["params"] == {"id": "t104", "priority": 2, "due": "2030-03-20"}
    assert sent[0]["if_rev"] == "r1" and found["task"]["rev"] == "r2"
    assert found["undo"] == {"changes": {"priority": 0, "due": None}, "rev": "r2"}
    data.task_edit("t104", found["undo"]["changes"], rev=found["undo"]["rev"])
    assert stored("t104")["priority"] == 0 and stored("t104")["due"] is None
    assert len(journaled(booted)) == 2


def test_edit_labels_by_title(data, client):
    found = data.task_edit("t101", {"labels": ["docs", "code"]})
    assert found["undo"]["changes"] == {}
    assert not any(c["verb"] == "tasks.edit" for c in client.calls)
    found = data.task_edit("t101", {"labels": ["urgent"], "project": "home"})
    assert found["undo"]["changes"] == {"labels": ["code", "docs"], "project": "demo"}


def test_undo_never_writes_back_a_hidden_or_converted_text(data):
    assert data.task_edit("t107", {"description": "clean"})["undo"]["changes"] == {}
    assert data.task_edit("t101", {"description": "plain"})["undo"]["changes"] == {}
    found = data.task_edit("t101", {"description": "other"})
    assert found["undo"]["changes"] == {"description": "plain"}


def test_a_changed_task_answers_lock(data):
    data.task_done("t104", True)
    with pytest.raises(SourceError) as locked:
        data.task_edit("t104", {"title": "x"}, rev="r1")
    assert locked.value.kind == "lock" and locked.value.current_rev == "r2"
    with pytest.raises(SourceError):
        data.task_edit("t104", {"title": "Buy printer paper"}, rev="r1")
    assert stored("t104")["title"] == "Buy printer paper"


def test_done_comment_and_journal(data, booted):
    found = data.task_done("t104", True, rev="r1")
    assert found["task"]["done"] and found["undo"] == {"done": False, "rev": "r2"}
    comment = data.task_comment("t104", "bought\ntwo reams")["comment"]
    assert comment["text"] == "bought\ntwo reams" and stored("t104")["comments"]
    assert len(journaled(booted)) == 2


def test_no_source(fake_state, monkeypatch):
    monkeypatch.setenv("ORBERAD_PLANNER_STANDIN", "off")
    from orberad_planner import runtime
    from orberad_planner.testing.harness import boot_planner

    boot_planner()
    data = runtime.current().data
    for call in (data.tasks_list, lambda: data.task_done("t1", True), data.cal_sync):
        with pytest.raises(SourceError) as found:
            call()
        assert found.value.kind == "not_configured"
    assert data.titles("task", ["t101"]) == {} and data.source_id("tasks") is None


def test_titles_come_from_the_cache_only(data, client):
    assert data.titles("task", ["t101"]) == {}
    assert client.calls == []
    data.tasks_list(done=True)
    before = len(client.calls)
    found = data.titles("task", ["t101", "t102", "t106", "t999"])
    assert found["t101"] == {
        "title": "Write the release notes",
        "when": "2030-03-18T17:00:00+00:00",
        "done": False,
        "state": found["t101"]["state"],
    }
    assert found["t106"]["state"] == "done" and "t999" not in found
    assert len(client.calls) == before


def test_titles_states_at_the_fixture_time(data, rt):
    from orberad.kernel.clock import FakeClock, parse

    rt.clock = FakeClock(parse("2030-03-18T10:00:00+00:00"))
    data.task_show("t102")
    data.task_show("t101")
    assert data.titles("tasks", ["t102"])["t102"]["state"] == "overdue"
    assert data.titles("tasks", ["t101"])["t101"]["state"] == "ok"


def test_an_agents_answer_with_a_secret_can_still_be_commented(rt):
    from orberad_planner.data.text import clean_block
    from orberad_planner.links.watch import sendable

    text = sendable(clean_block("done, password=hunter2hunter2", 200))
    assert "hunter2" not in rt.data.task_comment("t101", text)["comment"]["text"]
