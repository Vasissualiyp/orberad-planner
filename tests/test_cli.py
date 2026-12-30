"""`actl planner`: what each subcommand prints, and whom it refuses."""

from __future__ import annotations

import io
import json
import sys

import pytest
from agentctl_core.agents import rails
from agentctl_core.cli import main

from web_server import CWD


@pytest.fixture
def run(booted, monkeypatch, capsys):
    # the tests may run inside an agent; here they stand in for the person
    monkeypatch.setattr(rails, "_under_harness", lambda pid, proc: False)

    def call(*args: str, status: int = 0, as_json: bool = True):
        out = io.StringIO()
        capsys.readouterr()
        argv = ["planner", *args, *(["--json"] if as_json else [])]
        found = main.run(argv, booted, out, sys.stderr)
        errors = capsys.readouterr().err
        assert found == status, (argv, found, out.getvalue(), errors)
        if status:
            return errors
        return json.loads(out.getvalue()) if as_json else out.getvalue()

    return call


def test_reads(run):
    assert run("status")["sources"]["tasks"]["configured"]
    found = run("agenda", "--from", "2030-03-18T00:00:00+00:00", "--days", "2")
    assert "t101" in [t["id"] for t in found["due"]]
    events = run("cal", "--from", "2030-03-18T00:00:00+00:00", "--cal", "work")["events"]
    assert {e["cal"] for e in events} == {"work"}
    assert run("event", "e02")["event"]["title"] == "Design review"
    assert len(run("tasks", "--due", "overdue")["tasks"]) == 1
    assert run("task", "t101", "--comments", "1")["task"]["title"] == "Write the release notes"


def test_text_forms(run):
    assert "☐  t102  Fix flaky login test" in run("tasks", as_json=False)
    assert "Design review  [W]  e02" in run("event", "e02", as_json=False)
    agenda = run("agenda", "--from", "2030-03-18T00:00:00+00:00", as_json=False)
    assert "Monday 18 March" in agenda and "[W]  standup-20300318" in agenda
    assert "Write the release notes" in run("task", "t101", as_json=False)


def test_task_writes(run):
    made = run("task", "add", "Order", "toner", "--project", "home", "--priority", "2")["task"]
    assert made["title"] == "Order toner"
    assert run("task", "add", "x", "--dry-run")["dry_run"]
    edited = run("task", "edit", made["id"], "--title", "Toner", "--due", "2030-03-20")
    assert edited["task"]["due"] == "2030-03-20"
    assert run("task", "edit", made["id"], "--no-due")["task"]["due"] is None
    assert run("task", "done", made["id"])["task"]["done"]
    assert not run("task", "done", made["id"], "--undo")["task"]["done"]
    assert run("task", "comment", made["id"], "two", "words")["comment"]["text"] == "two words"


def test_event_writes(run):
    made = run(
        "event", "add", "--cal", "work", "--title", "Retro", "--start", "2030-03-22T15:00:00+00:00"
    )["event"]
    assert run("event", "edit", made["id"], "--title", "Retro 2")["event"]["title"] == "Retro 2"
    assert "add --yes" in run("event", "delete", made["id"], status=2)
    assert run("event", "delete", made["id"], "--yes") == {"deleted": made["id"]}
    assert "synced_at" in run("sync")


def test_links_pins_and_start(run):
    assert run("start", "@task:t101", "-k", "fake", "-C", CWD, "--dry-run")["plan"]["prompt"]
    ref = run("start", "@task:t101", "-k", "fake", "-C", CWD, "--no-comment")["card"]["ref"]
    assert run("link", ref, "@event:e02")["links"]["event"] == ["e02"]
    assert "event" not in run("link", ref, "@event:e02", "--rm")["links"]
    assert run("pin", "g-demo-project", "@task:t101")["items"] == {"task": ["t101"]}
    assert run("items", "g-demo-project")["items"][0]["id"] == "t101"
    assert run("items")["targets"]
    moved = run("move-items", "g-demo-project", "g-docs", "@task:t101", "--copy")
    assert moved["to_items"] == {"task": ["t101"]}
    assert run("unpin", "g-demo-project", "@task:t101")["items"] == {}
    assert run("pin", "g-docs", "@event:s-standup", "--series")["changed"]


def test_failures_and_exit_codes(run):
    assert "not_found" in run("task", "nothing", status=4)
    assert "bad_request" in run("task", "add", status=2)
    assert "bad_request" in run("start", "t101", status=2)
    run("items", "nowhere", status=4)


def test_an_agent_is_refused_everything(run, monkeypatch):
    monkeypatch.setenv("ACTL_AGENT", "fake-somebody")
    for args in (("status",), ("tasks",), ("task", "add", "x")):
        assert "inside_agent" in run(*args, status=3)


def test_an_item_is_called_gone_only_when_the_source_said_so():
    from actl_planner.cli import render

    row = {"kind": "task", "id": "t9", "title": "", "state": "gone"}
    assert render._item_line(row) == "☐ t9  (gone)"
    assert render._item_line({**row, "state": "unknown"}).rstrip() == "☐ t9"
    assert render._item_line({**row, "title": "Buy paper", "state": "ok"}) == "☐ t9  Buy paper"
