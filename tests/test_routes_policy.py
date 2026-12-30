"""Who may call what, what is logged, and the answers without or with a failing source."""

from __future__ import annotations

import json

import pytest

from orberad_planner.web.contrib import ROUTES
from web_server import BASE, Api


def _path(path: str) -> str:
    return path.replace("{id}", "t101").replace("{target}", "g-demo-project")


def test_a_viewer_reaches_nothing(api):
    viewer = api.server.session(role="viewer")
    assert len(ROUTES) == 22
    for method, path, _, _ in ROUTES:
        if method == "GET":
            reply = viewer.get(BASE + _path(path))
        else:
            reply = viewer.post(BASE + _path(path), {"via": "click"})
        assert (reply.status, reply.json()["code"]) == (403, "viewer"), path


def test_human_routes_want_the_mark_and_every_post_the_token(api):
    humans = [p for m, p, _, policy in ROUTES if m == "POST" and policy.human]
    assert set(humans) == {
        "events", "events/{id}/edit", "events/{id}/delete", "tasks", "tasks/{id}/edit",
        "tasks/{id}/done", "tasks/{id}/comment", "start", "links", "calendars/{id}",
    }  # fmt: skip
    for path in humans:
        reply = api.owner.post(BASE + _path(path), {})
        assert (reply.status, reply.json()["code"]) == (403, "human_only"), path
    reply = api.owner.post(BASE + "tasks", {"via": "click"}, {"x-orberad-csrf": "wrong"})
    assert (reply.status, reply.json()["code"]) == (403, "csrf")
    assert api.client.calls == []


def test_rate_limit(api):
    for _ in range(2):
        api.post("calendar/sync")
    api.post("calendar/sync", status=429)


def test_audit_lines_hold_no_title_or_text(api):
    api.post("tasks", {"title": "Confidential headline"})
    api.post("tasks/t101/comment", {"text": "private words"})
    api.post("items/g-demo-project", {"op": "add", "items": [{"kind": "task", "id": "t101"}]})
    lines = (api.rt.paths.state_dir / "auth" / "audit.jsonl").read_text()
    assert "planner.task_add" in lines and "planner.items" in lines
    assert "Confidential" not in lines and "private words" not in lines


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        ("upstream", 502, "upstream"),
        ("unavailable", 503, "unavailable"),
        ("forbidden", 403, "forbidden"),
        ("usage", 400, "bad_request"),
        ("not_found", 404, "not_found"),
        ("lock", 409, "stale"),
        ("unsupported", 409, "unsupported"),
    ],
)
def test_source_errors(api, kind, status, code):
    api.client.mode("*", f"fail:{kind}")
    assert api.get("tasks", status)["code"] == code


def test_without_a_source(fake_state, monkeypatch):
    monkeypatch.setenv("ORBERAD_PLANNER_STANDIN", "off")
    api = Api()
    try:
        for path in ("tasks", "tasks/t101", "events/e02", "agenda"):
            found = api.get(path)
            assert found["configured"] is False and "config.toml" in found["hint"], path
        assert api.post("tasks", {"title": "x"}, 409)["code"] == "not_configured"
        assert api.get("status")["sources"]["tasks"]["configured"] is False
        assert api.client.calls == []
    finally:
        api.stop()


def test_the_page_cannot_change_file_only_settings(fake_state):
    """settings.json is what the web page writes; the file-only keys are not read from it."""
    api = Api()
    try:
        path = api.rt.paths.state_dir / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        values = {"agent_tools": True, "tasks_source": "elsewhere", "week_start": 0}
        path.write_text(json.dumps({"v": 1, "rev": 1, "items": {"planner": values}}))
    finally:
        api.stop()
    api = Api()
    try:
        assert api.rt.settings.get("week_start") == 0
        assert api.rt.agent_tools is False
        assert api.rt.settings.get("tasks_source") == ""
    finally:
        api.stop()
