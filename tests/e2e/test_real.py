"""The page on a real server: real backend, real command-bridge with its fake program, real tmux
and the fake agent."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import ui
from orberad.agents import records
from orberad.testing import plugins, web
from playwright.sync_api import expect

from process_helpers import wait_for

ROOT = Path(__file__).resolve().parents[2]


class Real:
    def __init__(self, running: web.ServerProcess) -> None:
        self.running, self.url = running, running.url
        self.http = web.pair(running.url, running.pair_link)

    def link(self) -> str:
        return self.http.post("/api/pair", {"via": "click"}).json()["link"]

    def task(self, ident: str) -> dict:
        return self.http.get(f"/api/x/planner/tasks/{ident}").json()["task"]


@pytest.fixture
def real(bridge_tree, real_tmux_bin, fake_state, request, tmp_path, monkeypatch):
    fake = request.getfixturevalue("fake_bridge")  # there only with the bridge
    fake.area("tasks", "orberad_planner.testing.fake_tasks")
    fake.area("cal", "orberad_planner.testing.fake_cal")
    home = plugins.home_with([ROOT, bridge_tree], tmp_path / "orberad-real")
    fake.write_config(home)
    env = {"ORBERAD_HOME": str(home)}
    monkeypatch.setenv("ORBERAD_HOME", str(home))
    with web.ServerProcess(env=env) as running:
        try:
            yield Real(running)
        finally:
            records.context().tmux().kill_server()


def test_tick_a_task_and_start_an_agent_on_a_real_server(real, tmp_path):
    with ui.opened(real, ui.DESKTOP) as page:
        ui.planner(page, real, "tasks")
        row = page.locator('[data-row="task:t104"]')
        row.locator(".pln-cb").click()
        expect(row).to_have_count(0)
        assert real.task("t104")["done"] is True
        page.get_by_role("button", name="Undo").click()
        expect(row).to_have_count(1)
        assert real.task("t104")["done"] is False

        page.locator('[data-row="task:t101"] .pln-main').click()
        page.get_by_test_id("pln-act-start").click()
        sheet = page.get_by_test_id("pln-start-sheet")
        expect(sheet.get_by_test_id("pln-start")).to_be_enabled()
        sheet.get_by_label("kind").select_option("fake")
        sheet.get_by_label("directory").fill(str(tmp_path))
        expect(sheet.get_by_test_id("pln-start")).to_be_enabled()
        sheet.get_by_test_id("pln-start").click()
        page.wait_for_url(re.compile(r"/app/agents/"))
        expect(page.get_by_test_id("pln-chat-items")).to_contain_text("☐")
        # the watcher writes on the task that the agent finished
        wait_for(
            lambda: any("finished" in c["text"] for c in real.task("t101").get("comments", []))
        )
        ui.shot(page, "real-agent-chat-desktop-light")
