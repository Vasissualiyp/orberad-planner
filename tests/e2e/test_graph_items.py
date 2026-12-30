"""Pinned items on the graph: pills at three zoom steps, the toggles, drag to move and copy, the
phone's way to the same."""

from __future__ import annotations

import pytest
import ui
from graphui import (
    DEMO,
    DOCS,
    DONE,
    OVERDUE,
    REVIEW,
    TASK,
    graph,
    pill,
    pin,
    pinned,
    places,
    spot,
    zoom_to,
)
from playwright.sync_api import expect

from process_helpers import wait_for

PILLS = '.graph-svg [data-testid="pln-pill"]'


def fill(server) -> None:
    pin(server, DEMO, TASK, OVERDUE, REVIEW, DONE)
    pin(server, "p-demo-project", {"kind": "task", "id": "t103"})
    many = [{"kind": "task", "id": f"t{n}"} for n in range(109, 117)]
    pin(server, DOCS, *many)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_three_zoom_steps_and_the_layout_stays(server, theme):
    with ui.opened(server, ui.DESKTOP, theme) as page:
        graph(page, server)
        zoom_to(page, 1.0)
        page.wait_for_timeout(600)
        before = places(page)
        fill(server)
        expect(pill(page, "task:t101")).to_contain_text("Write the release")
        expect(pill(page, "event:e02")).to_contain_text("▭ Design review")
        expect(pill(page, "task:t106")).to_have_count(0)  # done: folded away
        expect(pill(page, "task:t103", "p-demo-project")).to_be_visible()
        # six of the eight, then the rest as a number
        expect(page.locator(f'{PILLS}[data-group="{DOCS}"]')).to_have_count(7)
        expect(page.locator(f'{PILLS}[data-group="{DOCS}"][data-item="more"] text')).to_have_text(
            "+2"
        )
        assert places(page) == before, "pins must not move the graph"
        ui.shot(page, f"graph-items-full-{theme}")
        zoom_to(page, 0.6)
        expect(pill(page, "task:t101").locator("text")).to_have_text("☐")
        ui.shot(page, f"graph-items-glyph-{theme}")
        zoom_to(page, 0.35)
        badge = page.locator(f'{PILLS}[data-group="{DEMO}"]')
        expect(badge).to_have_count(1)
        expect(badge.locator("text")).to_have_text("▭1 ☐2")
        ui.shot(page, f"graph-items-badge-{theme}")


def test_a_pill_opens_its_item_and_more_opens_the_list(server, desktop):
    fill(server)
    page = graph(desktop, server)
    zoom_to(page, 1.0)
    pill(page, "task:t101").click()
    expect(page.get_by_test_id("pln-task-sheet")).to_contain_text("Write the release notes")
    expect(page.get_by_test_id("pln-pins")).to_contain_text("in demo-project")
    page.keyboard.press("Escape")
    page.locator(f'{PILLS}[data-group="{DEMO}"][data-item="event:e02"]').click(button="right")
    expect(page.get_by_role("menuitem", name="Move to group…")).to_be_visible()
    page.keyboard.press("Escape")
    page.locator(f'{PILLS}[data-group="{DOCS}"][data-item="more"]').click()
    sheet = page.get_by_test_id("pln-items-sheet")
    expect(sheet.get_by_test_id("pln-item-row")).to_have_count(8)


def test_the_toggles_per_kind_are_kept_on_the_device(server, desktop):
    fill(server)
    page = graph(desktop, server)
    zoom_to(page, 1.0)
    expect(pill(page, "task:t101")).to_be_visible()
    page.get_by_role("button", name="Items on the graph").click()
    ui.shot(page, "graph-items-toggles-light")
    page.get_by_role("menuitem", name="☑ Tasks").click()
    expect(pill(page, "task:t101")).to_have_count(0)
    expect(pill(page, "event:e02")).to_be_visible()
    page.reload()
    expect(pill(page, "event:e02")).to_be_visible()
    expect(pill(page, "task:t101")).to_have_count(0)


def test_drag_moves_ctrl_copies_and_undo_takes_it_back(server, desktop):
    pin(server, DEMO, TASK, REVIEW)
    pin(server, DOCS, REVIEW)
    page = graph(desktop, server)
    zoom_to(page, 0.85)
    ui.mouse_drag(page, ui.centre(page, pill(page, "task:t101")), spot(page, DOCS))
    wait_for(lambda: "task:t101" in pinned(server, DOCS))
    assert "task:t101" not in pinned(server, DEMO)
    toast = page.locator(".toast", has_text="Moved Write the release notes to docs")
    expect(toast.get_by_test_id("pln-toast-start")).to_be_visible()
    ui.shot(page, "graph-items-moved-light")
    toast.get_by_role("button", name="Undo").click()
    wait_for(lambda: "task:t101" in pinned(server, DEMO))
    assert "task:t101" not in pinned(server, DOCS)
    expect(pill(page, "task:t101")).to_be_visible()

    page.keyboard.down("Control")
    ui.mouse_drag(page, ui.centre(page, pill(page, "task:t101")), spot(page, DOCS))
    page.keyboard.up("Control")
    wait_for(lambda: "task:t101" in pinned(server, DOCS))
    assert "task:t101" in pinned(server, DEMO)

    # moved onto a group that has it already: Undo must leave that group's pin alone
    ui.mouse_drag(page, ui.centre(page, pill(page, "event:e02")), spot(page, DOCS))
    wait_for(lambda: "event:e02" not in pinned(server, DEMO))
    page.locator(".toast", has_text="Design review").get_by_role("button", name="Undo").click()
    wait_for(lambda: "event:e02" in pinned(server, DEMO))
    assert "event:e02" in pinned(server, DOCS)


def test_a_drop_on_nothing_moves_nothing(server, desktop):
    pin(server, DEMO, TASK)
    page = graph(desktop, server)
    zoom_to(page, 0.85)
    ui.mouse_drag(page, ui.centre(page, pill(page, "task:t101")), (600, 120))
    page.wait_for_timeout(300)
    assert pinned(server, DEMO) == {"task:t101"}
    expect(page.get_by_test_id("pln-task-sheet")).to_have_count(0)  # the drag is no click


def tap(page, locator) -> None:
    finger = ui.Finger(page)
    finger.down(*ui.centre(page, locator))
    finger.up()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_on_a_phone_a_tap_reaches_what_a_drag_does(server, theme):
    pin(server, DEMO, TASK, REVIEW)
    with ui.opened(server, ui.PHONE, theme) as page:
        graph(page, server)
        expect(pill(page, "task:t101")).to_be_visible()
        ui.shot(page, f"graph-items-phone-{theme}")
        tap(page, pill(page, "task:t101"))
        sheet = page.get_by_test_id("pln-task-sheet")
        expect(sheet).to_contain_text("Write the release notes")
        expect(sheet.get_by_test_id("pln-pins")).to_contain_text("in demo-project")
        ui.shot(page, f"graph-items-phone-sheet-{theme}")
        sheet.get_by_role("button", name="Move from demo-project to another group").click()
        expect(page.get_by_test_id("pln-target-pick")).to_be_visible()
        page.get_by_test_id("pln-target-pick").locator(f'[data-target="{DOCS}"]').click()
        wait_for(lambda: pinned(server, DOCS) == {"task:t101"})
        assert pinned(server, DEMO) == {"event:e02"}
        # copy and remove are there too
        expect(sheet.get_by_test_id("pln-act-group")).to_be_visible()
        sheet.get_by_role("button", name="Remove from docs").click()
        wait_for(lambda: pinned(server, DOCS) == set())


def test_the_toggles_stand_in_the_more_sheet_of_a_phone(server, phone):
    pin(server, DEMO, TASK, REVIEW)
    page = graph(phone, server)
    expect(pill(page, "task:t101")).to_be_visible()
    page.locator(".ribbon-slot", has_text="More").click()
    page.get_by_text("Items on the graph").click()
    page.get_by_role("menuitem", name="☑ Tasks").click()
    expect(pill(page, "task:t101")).to_have_count(0)
    expect(pill(page, "event:e02")).to_be_visible()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_section_on_the_groups_page(server, theme):
    pin(server, DEMO, TASK, OVERDUE, REVIEW, DONE)
    pin(server, "p-demo-project", {"kind": "task", "id": "t103"})
    with ui.opened(server, ui.DESKTOP, theme) as page:
        page.goto(server.url.rstrip("/") + "/app/groups")
        demo = page.locator(f'.grp-row[data-gid="{DEMO}"]')
        rows = demo.locator('[data-testid="pln-item-row"]')
        expect(rows).to_have_count(5)  # three of the group, one of the project, one folded away
        expect(rows.filter(has_text="Old done task")).to_be_hidden()
        demo.get_by_test_id("pln-past").first.locator("summary").click()
        expect(rows.filter(has_text="Old done task")).to_be_visible()
        for empty in page.locator(f'.grp-row[data-gid="{DOCS}"] .titled').all():
            expect(empty).to_be_hidden()  # nothing pinned: no title either
        demo.scroll_into_view_if_needed()
        ui.shot(page, f"groups-items-desktop-{theme}")
        if theme == "dark":
            return
        # a row dragged to another group's row moves there
        source = rows.filter(has_text="Design review").locator(".pln-main")
        other = page.locator(f'.grp-row[data-gid="{DOCS}"] .grp-head')
        ui.mouse_drag(page, ui.centre(page, source), ui.centre(page, other))
        wait_for(lambda: "event:e02" in pinned(server, DOCS))
        assert "event:e02" not in pinned(server, DEMO)
        expect(page.locator(f'.grp-row[data-gid="{DOCS}"]')).to_contain_text("Design review")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_section_on_a_phone(server, theme):
    pin(server, DEMO, TASK, REVIEW, DONE)
    with ui.opened(server, ui.PHONE, theme) as page:
        page.goto(server.url.rstrip("/") + "/app/groups")
        demo = page.locator(f'.grp-row[data-gid="{DEMO}"]')
        row = demo.locator('[data-testid="pln-item-row"]').filter(has_text="Design review")
        expect(row).to_be_visible()
        row.scroll_into_view_if_needed()
        ui.no_sideways_scroll(page)
        assert ui.small_targets(page, ".pln-section-items") == []
        ui.shot(page, f"groups-items-phone-{theme}")
        row.get_by_role("button", name="actions: Design review").click()
        page.get_by_role("menuitem", name="Move to group…").click()
        page.get_by_test_id("pln-target-pick").locator(f'[data-target="{DOCS}"]').click()
        wait_for(lambda: "event:e02" in pinned(server, DOCS))


def test_a_drop_pins_with_undo(server, desktop):
    """From the Today section of the sidebar onto a group header of the list."""
    page = desktop
    page.goto(server.url.rstrip("/") + "/app/agents")
    today = page.get_by_test_id("pln-today")
    expect(today).to_be_visible()
    header = page.locator(f'.list [data-group="{DEMO}"]').first
    row = today.locator(".pln-main", has_text="Overlap A")
    ui.mouse_drag(page, ui.centre(page, row), ui.centre(page, header))
    wait_for(lambda: len(pinned(server, DEMO)) == 1)
    toast = page.locator(".toast", has_text="Added Overlap A to demo-project")
    expect(toast.get_by_test_id("pln-toast-start")).to_be_visible()
    ui.shot(page, "list-pinned-toast-light")
    toast.get_by_role("button", name="Undo").click()
    wait_for(lambda: pinned(server, DEMO) == set())


def test_a_repeating_event_asks_for_one_or_all(server, desktop):
    page = ui.planner(desktop, server)
    page.locator('[data-row="event:standup-20300319"] .pln-main').click()
    sheet = page.get_by_test_id("pln-event-sheet")
    sheet.get_by_test_id("pln-act-group").click()
    page.get_by_test_id("pln-target-pick").locator(f'[data-target="{DEMO}"]').click()
    expect(page.get_by_test_id("pln-scope")).to_contain_text("repeats")
    ui.shot(page, "pin-series-question-light")
    page.get_by_test_id("pln-scope-all").click()
    wait_for(lambda: pinned(server, DEMO) == {"event:s-standup"})
