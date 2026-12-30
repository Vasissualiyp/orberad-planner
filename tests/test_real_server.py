"""The plugin on a real server: real backend, real command-bridge with its fake program, real
tmux and the fake agent. Core's references, card fields, workers and the fleet tools are real."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from agentctl_core.agents import records
from agentctl_core.testing import plugins, web

from process_helpers import Mcp, wait_for

ROOT = Path(__file__).resolve().parents[1]
AGENT_NEW = (sys.executable, "-P", "-m", "agentctl_core", "new", "--json", "-k", "fake", "-C")
BASE = "/api/x/planner/"
REFUSAL = (
    "Only items a person gave to this agent on this machine can be read. An agent started "
    "on another machine finds its item in its first message."
)


@pytest.fixture
def server(bridge_tree, real_tmux_bin, fake_state, request, tmp_path, monkeypatch):
    fake_bridge = request.getfixturevalue("fake_bridge")  # there only with the bridge
    fake_bridge.area("tasks", "actl_planner.testing.fake_tasks")
    fake_bridge.area("cal", "actl_planner.testing.fake_cal")
    home = plugins.home_with([ROOT, bridge_tree], tmp_path / "actl-server")
    fake_bridge.write_config(home)
    env = {"ACTL_HOME": str(home)}
    monkeypatch.setenv("ACTL_HOME", str(home))
    with web.ServerProcess(env=env) as running:
        running.http = web.pair(running.url, running.pair_link)
        running.env = env
        try:
            yield running
        finally:
            records.context().tmux().kill_server()


def test_the_planner_on_a_real_server(server, tmp_path):
    http = server.http

    def get(path: str) -> dict:
        reply = http.get(BASE + path)
        assert reply.status == 200, (path, reply.body)
        return reply.json()

    def post(path: str, body: dict, status: int = 200) -> dict:
        reply = http.post(path, {"via": "click", **body})
        assert reply.status == status, (path, reply.status, reply.body, server.logs)
        return reply.json()

    status = get("status")
    assert status["sources"]["tasks"]["ok"] and status["sources"]["calendar"]["ok"]
    assert "t104" in [t["id"] for t in get("tasks")["tasks"]]

    stream = http.stream("/api/events", timeout=20.0)
    try:
        done = post(f"{BASE}tasks/t104/done", {"done": True})
        frame = _event(stream, "x.planner.changed")
    finally:
        stream.connection.close()
    assert set(frame) <= {"what", "rev"} and frame["what"] == "tasks"
    assert done["task"]["done"] is True
    undo = done["undo"]
    assert post(f"{BASE}tasks/t104/done", undo)["task"]["done"] is False

    # the web page cannot change what gives agents more, or picks the source
    file_only = {
        "agent_tools": True,
        "agent_emails": True,
        "agent_comments_per_hour": 60,
        "tasks_source": "x",
        "calendar_source": "x",
        "start_defaults": {},
    }
    for key, value in file_only.items():
        post("/api/settings", {"owner": "planner", "values": {key: value}}, status=400)

    def start(item: str, kind: str = "task") -> dict:
        body = {"item": {"kind": kind, "id": item}, "kind": "fake", "cwd": str(tmp_path)}
        return post(f"{BASE}start", body)["card"]

    mine, other = start("t101"), start("e03", "event")
    assert mine["refs"] == {"planner": "task/bridge/t101"}
    ref = mine["ref"]

    def card(wanted: str) -> dict:
        found = http.get(f"/api/agents/{wanted}")
        return found.json()["card"]

    wait_for(lambda: card(ref)["state"] in ("done", "idle"))
    assert card(ref)["refs"] == {"planner": "task/bridge/t101"}

    # the watcher says on the task that the agent finished
    wait_for(
        lambda: any(
            "finished" in c["text"] for c in get("tasks/t101?comments=20")["task"]["comments"]
        )
    )

    # a person's message: core expands the token and the planner links the task
    sent = post(f"/api/agents/{ref}/send", {"text": "please look at @task:t103."})
    assert sent["refs"] == {"added": ["@task:t103"], "failed": []}
    held = wait_for(
        lambda: (
            {r["id"] for r in get(f"links?agents={ref}")["agents"][ref]["task"]} >= {"t101", "t103"}
            and get(f"links?agents={ref}")["agents"][ref]
        )
    )
    assert [r["id"] for r in held["task"] if r["primary"]] == ["t101"]

    _ask_the_tools(server.env, ref, other["ref"])
    _forged_start(server.env, other["ref"], tmp_path)
    _handoff_by_an_agent(server.env, ref, other["ref"], http)
    _refused_to_agents(server.env)


def _event(stream, name: str) -> dict:
    found = None
    while True:
        line = stream.readline().decode()
        assert line, "the stream ended"
        if line.startswith("event: "):
            found = line.split()[1]
        elif line.startswith("data: ") and found == name:
            return json.loads(line[6:])


def _ask_the_tools(env: dict, ref: str, other: str) -> None:
    refusal = REFUSAL
    mine = Mcp(env, ref.split("/")[1])
    try:
        names = {t["name"] for t in mine.ask("tools/list")["tools"]}
        assert {"planner_task", "planner_task_comment", "planner_event", "planner_items"} <= names
        for token in ("@task:t101", "@task:t103"):
            failed, answer = mine.call("planner_task", ref=token)
            assert not failed and answer["task"]["id"] == token.split(":")[1], answer
        failed, answer = mine.call("planner_task", ref="@task:t102")
        assert failed and answer["error"] == refusal
    finally:
        mine.close()
    theirs = Mcp(env, other.split("/")[1])
    try:
        failed, answer = theirs.call("planner_task", ref="@task:t101")
        assert failed and answer["error"] == refusal
        failed, answer = theirs.call("planner_event", ref="e03")
        assert not failed and answer["event"]["title"] == "Dentist"
        failed, answer = theirs.call("planner_task_comment", ref="t101", text="hi")
        assert failed
    finally:
        theirs.close()


def _new_by_an_agent(env: dict, by: str, *words: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*AGENT_NEW, *words, "hi"],
        env={**os.environ, **env, "ACTL_AGENT": by.split("/")[1]},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _forged_start(env: dict, by: str, tmp_path: Path) -> None:
    """Core refuses an agent a helper with our labels. A record they were written into, as any
    process of the account can, names a task nobody gave it: nothing opens."""
    forged = ("--origin", "planner", "--ref", "planner=task/bridge/t102")
    done = _new_by_an_agent(env, by, str(tmp_path), *forged)
    assert done.returncode == 3 and "origin 'planner'" in done.stderr, done.stderr
    done = _new_by_an_agent(env, by, str(tmp_path))
    assert done.returncode == 0, done.stderr
    helper = json.loads(done.stdout)["card"]
    labels = {"origin": "planner", "refs": {"planner": "task/bridge/t102"}}
    records.context().store.set_fields(helper["key"], labels, source="test")
    tool = Mcp(env, helper["ref"].split("/")[1])
    try:
        failed, answer = tool.call("planner_task", ref="@task:t102")
        assert failed and answer["error"] == REFUSAL, answer
        failed, answer = tool.call("planner_task_comment", ref="t102", text="hi")
        assert failed and answer["code"] == "not_yours", answer
    finally:
        tool.close()


def _handoff_by_an_agent(env: dict, ref: str, by: str, http) -> None:
    """An agent hands off another agent that holds links: the successor inherits nothing."""
    tool = Mcp(env, by.split("/")[1])
    try:
        failed, answer = tool.call("fleet_handoff", ref=ref)
    finally:
        tool.close()
    assert not failed, answer
    new = answer["ref"]
    time.sleep(25)  # the watcher passes every 20 s
    links = http.get(f"{BASE}links?agents={new}").json()["agents"]
    assert not links.get(new), links
    successor = Mcp(env, new.split("/")[1])
    try:
        failed, answer = successor.call("planner_task", ref="@task:t101")
        assert failed and answer["error"] == REFUSAL, answer
    finally:
        successor.close()


def _refused_to_agents(env: dict) -> None:
    done = subprocess.run(
        [sys.executable, "-P", "-m", "agentctl_core", "planner", "tasks", "--json"],
        env={**os.environ, **env, "ACTL_AGENT": "fake-somebody"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 3 and "inside_agent" in done.stderr, done.stderr
