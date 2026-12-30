"""Carrying items across the shell: an event into a message box, a task onto an agent and onto a
group, the Today panel in a pane of a workspace."""

from __future__ import annotations

import pytest
import ui
from agentctl_core.web.fixture import agent_refs
from graphui import DEMO, DOCS, TASK, pin, pinned
from playwright.sync_api import expect
from test_calendar import REVIEW, chip, event, week

from process_helpers import wait_for

PANELS = {
    "type": "split",
    "dir": "h",
    "ratio": 0.35,
    "a": {"type": "panel", "id": "p-todayaaaa", "panel": "planner.today", "state": {}},
    "b": {"type": "panel", "id": "p-chataaaaa", "panel": "chat", "state": {}},
}


def workspace(page, server, ref: str) -> None:
    root = {**PANELS, "b": {**PANELS["b"], "state": {"ref": ref}}}
    reply = server.http.post(
        "/api/workspaces/w-planner",
        {"name": "Day", "root": root, "expect_rev": 0},
    )
    assert reply.status == 200, reply.body
    page.goto(server.url.rstrip("/") + "/app/workspaces/w-planner")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_today_in_a_pane_and_an_event_into_a_message_box(server, theme):
    with ui.opened(server, ui.DESKTOP, theme) as page:
        workspace(page, server, agent_refs()["long"])
        today = page.locator('section.wsp [data-testid="pln-today"]')
        expect(today).to_contain_text("Overlap A")
        expect(today).to_contain_text("due today")
        box = page.locator("section.wsp .composer textarea")
        expect(box).to_be_visible()
        ui.shot(page, f"today-pane-{theme}")
        row = today.locator(".pln-main", has_text="Overlap A")
        ident = row.locator("xpath=ancestor::*[@data-row]").get_attribute("data-row")
        ui.mouse_drag(page, ui.centre(page, row), ui.centre(page, box))
        expect(box).to_have_value(f"@{ident} ")
        expect(page.locator("section.wsp .composer")).to_contain_text("Overlap A")
        ui.shot(page, f"today-pane-dropped-{theme}")


def test_a_task_dropped_on_an_agent_is_attached(server, desktop):
    page = ui.planner(desktop, server)
    agent = page.get_by_test_id("pln-needs").locator("[data-ref]").first
    expect(agent).to_be_visible()
    ref = agent.get_attribute("data-ref")
    row = page.locator('[data-row="task:t101"] .pln-main').first
    ui.mouse_drag(page, ui.centre(page, row), ui.centre(page, agent))
    expect(page.get_by_text("Attached @task:t101")).to_be_visible()
    held = server.get(f"links?agents={ref}")["agents"][ref]
    assert [r["id"] for r in held["task"]] == ["t101"]


def test_a_task_dropped_on_a_group_is_moved_there(server, desktop):
    pin(server, DEMO, TASK)
    page = desktop
    page.goto(server.url.rstrip("/") + "/app/groups")
    row = page.locator(f'.grp-row[data-gid="{DEMO}"] [data-testid="pln-item-row"] .pln-main')
    other = page.locator(f'.grp-row[data-gid="{DOCS}"] .grp-head')
    ui.mouse_drag(page, ui.centre(page, row), ui.centre(page, other))
    wait_for(lambda: pinned(server, DOCS) == {"task:t101"})
    assert pinned(server, DEMO) == set()


def test_a_calendar_chip_that_leaves_the_grid_is_the_shells_drag(server, desktop):
    week(desktop, server)
    page = desktop
    before = event(server, REVIEW)["start"]
    heading = ui.centre(page, page.locator(".pln-head h1"))
    ui.mouse_drag(page, ui.centre(page, chip(page, REVIEW)), heading, drop=False)
    # the shell takes the pointer over where it left, and shows its drag from the next movement on
    page.mouse.move(heading[0] + 40, heading[1], steps=4)
    expect(page.locator("body")).to_have_attribute("data-dragging", "event")
    expect(page.locator(".pln-cal-float")).to_have_count(0)
    page.mouse.up()
    expect(page.locator("body")).not_to_have_attribute("data-dragging", "event")
    assert event(server, REVIEW)["start"] == before
