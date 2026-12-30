"""What must not happen, and what is said when something is off: drops and holds that move nothing,
the whole series, a task changed meanwhile, a stale or read-only source, the key to the page."""

from __future__ import annotations

import ui
from playwright.sync_api import expect
from test_calendar import REVIEW, chip, day_view, event, minute_point, week

from process_helpers import wait_for

FIRST = "standup-20300319"


def test_a_drop_outside_the_grid_moves_nothing(server, desktop):
    week(desktop, server)
    page = desktop
    before = event(server, REVIEW)["start"]
    ui.mouse_drag(page, ui.centre(page, chip(page, REVIEW)), ui.centre(page, page.locator("h1")))
    expect(page.locator(".pln-cal-float")).to_have_count(0)
    assert event(server, REVIEW)["start"] == before
    expect(page.get_by_test_id("pln-event-sheet")).to_have_count(0)


def test_a_hold_without_moving_opens_the_sheet(server, phone):
    page = phone
    day_view(page, server)
    before = event(server, REVIEW)["start"]
    finger = ui.Finger(page)
    minute_point(page, "2030-03-19", 15 * 60)
    finger.down(*ui.centre(page, chip(page, REVIEW)))
    expect(page.locator(".pln-cal-float")).to_be_visible()
    finger.up()
    expect(page.get_by_test_id("pln-event-sheet")).to_contain_text("Design review")
    assert event(server, REVIEW)["start"] == before


def test_all_events_moves_the_series_and_delete_asks_too(server, desktop):
    week(desktop, server)
    page = desktop
    target = minute_point(page, "2030-03-19", 8 * 60)
    ui.mouse_drag(page, ui.centre(page, chip(page, FIRST)), target)
    page.get_by_test_id("pln-scope-all").click()
    wait_for(lambda: event(server, "standup-20300320")["start"][11:16] == "08:00")
    expect(chip(page, FIRST)).to_contain_text("08:00")
    chip(page, FIRST).click()
    page.get_by_test_id("pln-act-delete").click()
    expect(page.get_by_test_id("pln-scope")).to_contain_text("Delete only this one")
    page.get_by_test_id("pln-scope-one").click()
    expect(chip(page, FIRST)).to_have_count(0)
    expect(chip(page, "standup-20300320")).to_be_visible()


def test_a_task_changed_meanwhile_says_so(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    box = page.locator('[data-row="task:t104"] .pln-cb')
    expect(box).to_be_visible()
    # the request carries the revision of a page that has not heard of a change
    page.watch.allow(r"409 .*tasks/t104/done")
    page.route("**/api/x/planner/tasks/t104/done", _as_seen_before)
    box.click()
    expect(page.get_by_text("Changed elsewhere, reloaded")).to_be_visible()
    assert server.get("tasks/t104")["task"]["done"] is False


def _as_seen_before(route):
    route.continue_(post_data={**route.request.post_data_json, "rev": "0"})


def test_a_stale_source_says_since_when(server, desktop):
    def aged(route):
        reply = route.fetch()
        body = reply.json()
        body["stale"] = {"since": body["as_of"], "error": "unavailable"}
        route.fulfill(response=reply, json=body)

    desktop.route("**/api/x/planner/agenda?*", aged)
    page = ui.planner(desktop, server)
    expect(page.get_by_test_id("pln-stamp")).to_contain_text("Out of date since")


def test_read_only_sources_offer_no_writes(server, desktop):
    def read_only(route):
        reply = route.fetch()
        body = reply.json()
        for source in body["sources"].values():
            source["verbs"] = []
        route.fulfill(response=reply, json=body)

    desktop.route("**/api/x/planner/status", read_only)
    page = ui.planner(desktop, server, "tasks")
    expect(page.get_by_test_id("pln-task").first).to_be_visible()
    expect(page.get_by_test_id("pln-new")).to_be_hidden()
    page.keyboard.press("n")
    expect(page.get_by_test_id("pln-task-form")).to_have_count(0)
    expect(page.locator('[data-row="task:t104"] .pln-cb')).to_be_disabled()
    ui.show_tab(page, "calendar")
    expect(chip(page, REVIEW)).to_be_visible()
    expect(chip(page, REVIEW)).not_to_have_attribute("data-movable", "")


def test_the_key_g_p_opens_the_planner(server, desktop):
    desktop.keyboard.press("g")
    desktop.keyboard.press("p")
    expect(desktop.get_by_test_id("pln-agenda")).to_be_visible()
