"""What core's plugin check says, and the plugin in a real fixture server with each bridge."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from orberad.testing import plugins, web

from process_helpers import Mcp, orberad
from web_server import BASE, CWD

ROOT = Path(__file__).resolve().parents[1]
STANDIN = "orberad_planner.testing.standin:CONTRIBUTOR"


def test_the_manifest_and_the_tree():
    assert plugins.contract(ROOT) == []


@pytest.fixture(params=["standin", "real"])
def setup(request, fake_state, tmp_path):
    """(environment for the server and commands, how to start without a source)"""
    if request.param == "standin":
        home = plugins.home_with(ROOT, tmp_path / "contract")
        env = {"ORBERAD_HOME": str(home), "ORBERAD_CONTRIB": STANDIN}
        return env, {**env, "ORBERAD_PLANNER_STANDIN": "off"}
    tree = request.getfixturevalue("bridge_tree")
    fake = request.getfixturevalue("fake_bridge")
    fake.area("tasks", "orberad_planner.testing.fake_tasks")
    fake.area("cal", "orberad_planner.testing.fake_cal")
    home = plugins.home_with([ROOT, tree], tmp_path / "contract")
    fake.write_config(home)
    bare = plugins.home_with([ROOT, tree], tmp_path / "bare")
    return {"ORBERAD_HOME": str(home)}, {"ORBERAD_HOME": str(bare)}


def test_in_a_fixture_server(setup):
    env, bare = setup
    doctor = orberad(env, "doctor", "--json")
    boot = {e["id"]: e["status"] for e in json.loads(doctor.stdout)["boot"]}
    assert boot["planner"] == "ok", doctor.stdout
    with web.ServerProcess("--fixture", env=env) as server:
        http = web.pair(server.url, server.pair_link)

        def get(path: str) -> dict:
            reply = http.get(BASE + path)
            assert reply.status == 200, (path, reply.body, server.logs)
            return reply.json()

        def post(path: str, body: dict) -> dict:
            reply = http.post(BASE + path, {"via": "click", **body})
            assert reply.status == 200, (path, reply.body, server.logs)
            return reply.json()

        sources = get("status")["sources"]
        assert sources["tasks"]["configured"] and sources["calendar"]["configured"]
        week = "from=2030-03-18T00:00:00%2B00:00&to=2030-03-21T00:00:00%2B00:00"
        assert "standup-20300318" in [e["id"] for e in get(f"agenda?{week}")["events"]]
        done = post("tasks/t104/done", {"done": True})
        assert done["task"]["done"] is True and get("tasks/t104")["task"]["done"] is True
        assert post("tasks/t104/done", done["undo"])["task"]["done"] is False
        item = {"kind": "task", "id": "t101"}
        card = post("start", {"item": item, "kind": "fake", "cwd": CWD})["card"]
        assert card["refs"]["planner"] == "task/bridge/t101"
        held = get(f"links?agents={card['ref']}")["agents"][card["ref"]]
        assert [(r["id"], r["primary"]) for r in held["task"]] == [("t101", True)]
        link = http.post("/api/pair", {"via": "click", "viewer": True}).json()["link"]
        assert web.pair(server.url, link).get(BASE + "status").status == 403
    listed = orberad(env, "planner", "tasks", "--json")
    assert listed.returncode == 0, listed.stderr
    assert "t101" in listed.stdout
    with web.ServerProcess("--fixture", env=bare) as server:
        http = web.pair(server.url, server.pair_link)
        assert http.get(BASE + "tasks").json()["configured"] is False
    mcp = Mcp(env, "nobody")
    try:
        names = {t["name"] for t in mcp.ask("tools/list")["tools"]}
    finally:
        mcp.close()
    assert {"planner_task", "planner_task_comment", "planner_event", "planner_items"} <= names


FILE_ONLY = {
    "tasks_source": "elsewhere",
    "calendar_source": "elsewhere",
    "start_defaults": {"kind": "fake", "host": "", "cwd": "/tmp", "model": ""},
    "agent_tools": True,
    "agent_emails": True,
    "agent_comments_per_hour": 60,
}


def test_the_web_refuses_every_file_only_setting(fake_state, tmp_path):
    """What picks a source, a directory or a harness, or gives agents more, is the config file's
    alone; the rest of the settings is the web page's."""
    from orberad_planner.settings import SCHEMA

    marked = {k for k, rule in SCHEMA["properties"].items() if rule.get("x-file-only")}
    assert marked == set(FILE_ONLY)
    # core hands a plugin its settings at the start: the page must say a change waits for it
    for key, rule in SCHEMA["properties"].items():
        assert rule.get("x-restart") is (None if key in FILE_ONLY else True), key
    home = plugins.home_with(ROOT, tmp_path / "settings")
    env = {"ORBERAD_HOME": str(home), "ORBERAD_CONTRIB": STANDIN}
    with web.ServerProcess("--fixture", env=env) as server:
        http = web.pair(server.url, server.pair_link)

        def save(values: dict) -> int:
            body = {"via": "click", "owner": "planner", "values": values}
            return http.post("/api/settings", body).status

        for key, value in FILE_ONLY.items():
            assert save({key: value}) == 400, key
        assert save({"week_start": 0, "agenda_days": 7}) == 200
        held = http.get("/api/settings").json()["values"]["planner"]
        assert (held["week_start"], held["agenda_days"]) == (0, 7)
        assert not set(held) & set(FILE_ONLY)
