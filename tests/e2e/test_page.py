"""The page: agenda, tabs, both sizes and themes, the keys and the hint without an assistant."""

from __future__ import annotations

import pytest
import ui
from playwright.sync_api import expect

SIZES = [("desktop", ui.DESKTOP), ("phone", ui.PHONE)]


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("name,size", SIZES)
def test_agenda_and_tasks(server, name, size, theme):
    # what is overdue is judged by the server's own clock, which the synthetic data is ahead of
    server.post("tasks", {"title": "Return the library book", "due": "2020-01-01"})
    with ui.opened(server, size, theme) as page:
        ui.planner(page, server)
        agenda = page.get_by_test_id("pln-agenda")
        expect(agenda).to_contain_text("Design review")
        expect(agenda).to_contain_text("Today, Mon 18 Mar")
        expect(page.get_by_test_id("pln-now")).to_be_visible()
        expect(agenda.locator(".pln-overdue")).to_contain_text("Overdue")
        expect(page.get_by_test_id("pln-stamp")).to_contain_text("As of")
        ui.no_sideways_scroll(page)
        ui.shot(page, f"agenda-{name}-{theme}")
        if name == "phone":
            assert ui.small_targets(page, ".pln") == []
        ui.show_tab(page, "tasks")
        expect(page.get_by_test_id("pln-task").first).to_be_visible()
        ui.no_sideways_scroll(page)
        ui.shot(page, f"tasks-{name}-{theme}")
        if name == "phone":
            assert ui.small_targets(page, ".pln") == []
            page.get_by_test_id("pln-filters").click()
            expect(page.get_by_label("linked", exact=False).first).to_be_visible()
            ui.no_sideways_scroll(page)
            ui.shot(page, f"tasks-filters-phone-{theme}")
            assert ui.small_targets(page, ".pln-filters") == []


def test_keys_move_between_tabs_and_rows(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    expect(page.get_by_test_id("pln-task").first).to_be_visible()
    page.keyboard.press("j")
    page.keyboard.press("j")
    expect(page.locator(".pln-row.pln-sel")).to_have_count(1)
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("pln-task-sheet")).to_contain_text("#t")
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("pln-task-sheet")).to_have_count(0)
    page.keyboard.press("]")
    expect(page.get_by_test_id("pln-tab-agenda")).to_be_checked()
    page.keyboard.press("[")
    expect(page.get_by_test_id("pln-tab-tasks")).to_be_checked()
    page.keyboard.press("n")
    expect(page.get_by_test_id("pln-task-form")).to_be_visible()


@pytest.mark.parametrize("name,size", SIZES)
def test_without_an_assistant_there_is_a_hint(bare_server, name, size):
    with ui.opened(bare_server, size) as page:
        ui.planner(page, bare_server)
        hint = page.get_by_test_id("pln-hint").first
        expect(hint).to_contain_text("Connect your assistant")
        ui.shot(page, f"hint-{name}")
        for tab, words in (("tasks", "your tasks"), ("calendar", "your calendar")):
            ui.show_tab(page, tab)
            expect(page.get_by_test_id("pln-hint").first).to_contain_text(words)
        ui.no_sideways_scroll(page)


def test_a_viewer_gets_no_planner(server):
    reply = server.http.post("/api/pair", {"via": "click", "viewer": True}).json()
    from agentctl_core.testing import browser

    with browser.browser_page(viewport=ui.DESKTOP) as page:
        watch = browser.watch_console(page)
        browser.paired_page(server, page, reply["link"])
        expect(page.get_by_role("link", name="Planner")).to_have_count(0)
        browser.assert_clean(watch)
