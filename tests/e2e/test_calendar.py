"""The calendar with real pointer and touch input: move, resize, hold, undo, the repeating
question, a new event in an empty spot, the filter and the month."""

from __future__ import annotations

import pytest
import ui
from playwright.sync_api import expect

from process_helpers import wait_for

REVIEW = "e02"  # Design review, Tue 19 Mar 14:00-15:30


def chip(page, ident):
    return page.locator(f'[data-row="event:{ident}"]').first


def event(server, ident):
    return server.get(f"events/{ident}")["event"]


def minute_point(page, day, minute):
    """Where `minute` of `day` is, scrolled into sight."""
    column = page.locator(f'.pln-cal-col[data-day="{day}"]')
    expect(column).to_be_visible()
    # measured in the same step as the scroll: the grid may be drawn again between two calls
    x, y = page.evaluate(
        """([day, minute]) => {
          const col = document.querySelector(`.pln-cal-col[data-day="${day}"]`);
          const body = col.closest('.pln-cal-body');
          body.scrollTop = col.offsetTop + col.offsetHeight * minute / 1440 - body.clientHeight / 2;
          const r = col.getBoundingClientRect();
          return [r.x + r.width / 2, r.y + r.height * minute / 1440];
        }""",
        [day, minute],
    )
    return x, y


def week(page, server):
    ui.planner(page, server, "calendar")
    expect(chip(page, REVIEW)).to_be_visible()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_week_and_month(server, theme):
    with ui.opened(server, ui.DESKTOP, theme) as page:
        week(page, server)
        expect(page.get_by_test_id("pln-cal-label")).to_have_text("Mon 18 Mar – Sun 24 Mar")
        expect(page.locator(".pln-cal-now")).to_have_count(1)
        ui.shot(page, f"calendar-week-desktop-{theme}")
        page.keyboard.press("m")
        expect(page.locator(".pln-cal-month")).to_be_visible()
        expect(page.locator(".pln-cal-body")).not_to_have_attribute("aria-busy", "true")
        expect(page.get_by_test_id("pln-cal-label")).to_have_text("Mar 2030")
        ui.shot(page, f"calendar-month-desktop-{theme}")
        page.keyboard.press("d")
        page.keyboard.press("l")
        expect(page.get_by_test_id("pln-cal-label")).to_have_text("Tue 19 Mar")
        page.keyboard.press(".")
        expect(page.get_by_test_id("pln-cal-label")).to_have_text("Mon 18 Mar")


def test_a_slow_month_never_shows_the_old_week_under_its_title(server, desktop):
    week(desktop, server)
    page = desktop
    held = []

    def hold(route):
        held.append(route)

    page.route("**/api/x/planner/calendar?*", hold)
    page.keyboard.press("m")
    expect(page.locator(".pln-cal-month")).to_be_visible()
    expect(page.locator(".pln-cal-scroll")).to_have_count(0)
    expect(page.get_by_test_id("pln-cal-label")).to_have_text("Mar 2030")
    expect(page.locator('[data-v="month"]')).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".pln-cal-body")).to_have_attribute("aria-busy", "true")
    expect(page.get_by_text("Loading…")).to_be_visible()
    for route in held:
        route.continue_()
    expect(page.locator(".pln-cal-body")).not_to_have_attribute("aria-busy", "true")
    expect(page.get_by_text("Loading…")).to_have_count(0)
    expect(page.locator(".pln-cal-month .pln-cal-ev").first).to_be_visible()


def test_a_month_that_fails_is_not_an_empty_month(server, desktop):
    week(desktop, server)
    page = desktop
    refusal = {"error": "The source does not answer.", "code": "upstream"}
    page.route("**/api/x/planner/calendar?*", lambda r: r.fulfill(status=502, json=refusal))
    page.keyboard.press("m")
    expect(page.locator(".pln-empty")).to_contain_text("did not answer")
    expect(page.locator(".pln-cal-month")).to_have_count(0)
    page.unroute("**/api/x/planner/calendar?*")
    page.keyboard.press("w")
    expect(chip(page, REVIEW)).to_be_visible()
    page.watch.allow(r"502 .*planner/calendar")


def test_drag_moves_and_undo_brings_back(server, desktop):
    week(desktop, server)
    page = desktop
    target = minute_point(page, "2030-03-20", 10 * 60 + 45)
    start = ui.centre(page, chip(page, REVIEW))
    ui.mouse_drag(page, start, target, drop=False)
    expect(page.locator(".pln-cal-float")).to_contain_text("Wed 20 Mar")
    ui.shot(page, "calendar-dragging-desktop-light", keep_pointer=True)
    page.mouse.up()
    expect(page.get_by_text("Moved to Wed 20 Mar")).to_be_visible()
    moved = event(server, REVIEW)
    assert moved["start"].startswith("2030-03-20T10:45") and moved["end"].startswith(
        "2030-03-20T12:15"
    )
    page.get_by_role("button", name="Undo").click()
    wait_for(lambda: event(server, REVIEW)["start"][:16] == "2030-03-19T14:00")


def test_escape_cancels_a_drag(server, desktop):
    week(desktop, server)
    page = desktop
    target = minute_point(page, "2030-03-20", 600)
    ui.mouse_drag(page, ui.centre(page, chip(page, REVIEW)), target, drop=False)
    page.keyboard.press("Escape")
    page.mouse.up()
    expect(page.locator(".pln-cal-float")).to_have_count(0)
    assert event(server, REVIEW)["start"].startswith("2030-03-19T14:00")


def test_resize_with_the_mouse(server, desktop):
    week(desktop, server)
    page = desktop
    end = minute_point(page, "2030-03-19", 17 * 60)
    handle = chip(page, REVIEW).get_by_test_id("pln-cal-handle")
    ui.mouse_drag(page, ui.centre(page, handle), end)
    expect(page.get_by_text("Now Tue 19 Mar 14:00–17:00")).to_be_visible()
    found = event(server, REVIEW)
    assert found["start"].startswith("2030-03-19T14:00")
    assert found["end"].startswith("2030-03-19T17:00")


def test_a_repeating_event_asks_this_or_all(server, desktop):
    week(desktop, server)
    page = desktop
    first = "standup-20300319"
    before = event(server, first)["start"]
    target = minute_point(page, "2030-03-19", 8 * 60)
    ui.mouse_drag(page, ui.centre(page, chip(page, first)), target)
    expect(page.get_by_test_id("pln-scope")).to_contain_text("repeats")
    page.get_by_test_id("pln-scope-cancel").click()
    assert event(server, first)["start"] == before
    target = minute_point(page, "2030-03-19", 8 * 60)
    ui.mouse_drag(page, ui.centre(page, chip(page, first)), target)
    page.get_by_test_id("pln-scope-one").click()
    wait_for(lambda: event(server, first)["start"][11:16] == "08:00")
    assert event(server, "standup-20300320")["start"][11:16] == before[11:16]


def test_a_click_in_the_all_day_lane_makes_an_all_day_event(server, desktop):
    week(desktop, server)
    page = desktop
    lane = page.locator('.pln-cal-ad[data-day="2030-03-20"]')
    box = lane.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    form = page.get_by_test_id("pln-event-form")
    expect(form.get_by_label("All day")).to_be_checked()
    expect(form.get_by_label("date", exact=True)).to_have_value("2030-03-20")
    form.get_by_label("title").fill("A whole day")
    form.get_by_test_id("pln-save").click()
    made = wait_for(
        lambda: next(
            (e for e in server.get("calendar?from=2030-03-18&to=2030-03-25")["events"]
             if e["title"] == "A whole day"),
            None,
        )
    )  # fmt: skip
    assert (made["all_day"], made["start"], made["end"]) == (True, "2030-03-20", "2030-03-21")


def test_new_in_an_empty_spot_edit_and_delete(server, desktop):
    week(desktop, server)
    page = desktop
    page.mouse.click(*minute_point(page, "2030-03-20", 13 * 60 + 10))
    form = page.get_by_test_id("pln-event-form")
    expect(page.locator(".pln-cal-ghost")).to_have_count(1)
    expect(form.get_by_label("start")).to_have_value("13:00")
    expect(form.get_by_label("end", exact=True)).to_have_value("14:00")
    form.get_by_label("title").fill("Made in the test")
    ui.shot(page, "event-form-desktop-light")
    form.get_by_test_id("pln-save").click()
    made = page.locator(".pln-cal-ev", has_text="Made in the test")
    expect(made).to_be_visible()
    expect(page.locator(".pln-cal-ghost")).to_have_count(0)
    made.click()
    sheet = page.get_by_test_id("pln-event-sheet")
    expect(sheet).to_contain_text("13:00–14:00")
    ui.shot(page, "event-sheet-desktop-light")
    sheet.get_by_test_id("pln-act-edit").click()
    form = page.get_by_test_id("pln-event-form")
    expect(form.get_by_test_id("pln-save")).to_be_disabled()
    form.get_by_label("title").fill("Renamed in the test")
    form.get_by_test_id("pln-save").click()
    renamed = page.locator(".pln-cal-ev", has_text="Renamed in the test")
    renamed.click()
    page.get_by_test_id("pln-act-delete").click()
    page.get_by_role("button", name="Delete").last.click()
    expect(renamed).to_have_count(0)


def test_read_only_and_the_calendar_filter(server, desktop):
    week(desktop, server)
    page = desktop
    holiday = chip(page, "e05")
    expect(holiday).not_to_have_attribute("data-movable", "")
    page.get_by_test_id("pln-cal-filter").click()
    page.get_by_role("menuitem", name="Holidays").click()
    expect(page.locator('[data-row="event:e05"]')).to_have_count(0)
    page.get_by_test_id("pln-cal-sync").click()
    expect(page.get_by_text("Calendar synced")).to_be_visible()


def day_view(page, server, day_steps=1):
    ui.planner(page, server, "calendar")
    expect(page.get_by_test_id("pln-cal-week")).to_be_visible()
    for _ in range(day_steps):
        page.get_by_test_id("pln-cal-next").tap()
    expect(chip(page, REVIEW)).to_be_visible()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_phone_day_and_month(server, theme):
    with ui.opened(server, ui.PHONE, theme) as page:
        ui.planner(page, server, "calendar")
        expect(page.locator(".pln-cal-col")).to_have_count(1)
        expect(page.get_by_test_id("pln-cal-week")).to_be_visible()
        expect(page.get_by_test_id("pln-cal-week")).to_contain_text("Mon 18 Mar")
        ui.no_sideways_scroll(page)
        ui.shot(page, f"calendar-day-phone-{theme}")
        assert ui.small_targets(page, ".pln-head") == []
        assert ui.small_targets(page, ".pln-cal-head") == []
        page.locator('[data-testid="pln-cal-month"]').tap()
        expect(page.locator(".pln-cal-month")).to_be_visible()
        ui.no_sideways_scroll(page)
        ui.shot(page, f"calendar-month-phone-{theme}")
        page.locator('.pln-cal-cell[data-day="2030-03-21"]').tap()
        expect(page.get_by_test_id("pln-cal-label")).to_have_text("Thu 21 Mar")


def test_phone_hold_to_move_and_resize(server, phone):
    page = phone
    day_view(page, server)
    finger = ui.Finger(page)
    target = minute_point(page, "2030-03-19", 17 * 60)
    start = ui.centre(page, chip(page, REVIEW))
    # a quick move is a scroll, not a move of the event
    finger.down(*start)
    finger.move(start[0], start[1] + 60)
    finger.up()
    expect(page.locator(".pln-cal-float")).to_have_count(0)
    assert event(server, REVIEW)["start"].startswith("2030-03-19T14:00")
    target = minute_point(page, "2030-03-19", 17 * 60)
    start = ui.centre(page, chip(page, REVIEW))
    finger.down(*start)
    expect(page.locator(".pln-cal-float")).to_be_visible()
    finger.move(*target)
    ui.shot(page, "calendar-hold-phone-light", keep_pointer=True)
    finger.up()
    expect(page.get_by_text("Moved to Tue 19 Mar")).to_be_visible()
    moved = event(server, REVIEW)["start"]
    assert moved[11:16] > "15:00", moved
    page.get_by_role("button", name="Undo").tap()
    wait_for(lambda: event(server, REVIEW)["start"][11:16] == "14:00")
    expect(chip(page, REVIEW)).to_contain_text("14:00")
    # a tap selects and opens; after closing, the selected event carries the handle
    minute_point(page, "2030-03-19", 15 * 60)
    chip(page, REVIEW).tap()
    expect(page.get_by_test_id("pln-event-sheet")).to_contain_text("Design review")
    page.keyboard.press("Escape")
    handle = chip(page, REVIEW).get_by_test_id("pln-cal-handle")
    expect(handle).to_be_visible()
    end = minute_point(page, "2030-03-19", 17 * 60)
    ui.shot(page, "calendar-selected-phone-light")
    finger.down(*ui.centre(page, handle))
    finger.move(*end)
    finger.up()
    wait_for(lambda: event(server, REVIEW)["end"][11:16] == "17:00")
    assert event(server, REVIEW)["start"][11:16] == "14:00"


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [ui.DESKTOP, ui.PHONE], ids=["desktop", "phone"])
def test_a_calendar_gets_a_name_and_a_colour(server, size, theme):
    with ui.opened(server, size, theme) as page:
        ui.planner(page, server, "calendar")  # a phone opens on the day
        letters = page.locator(".pln-cal-ev b", has_text="D")
        expect(page.locator(".pln-cal-ev").first).to_be_visible()
        page.get_by_test_id("pln-cal-filter").press("Enter")
        page.get_by_role("menuitem", name="Names and colours…").click()
        first = page.locator('[data-testid^="pln-cal-rename-"]').first
        button = first.get_attribute("data-testid")
        first.click()
        page.get_by_test_id("pln-cal-name").fill("Deep work")
        page.get_by_test_id("pln-cal-colour").fill("#7a2fd0")
        ui.shot(page, f"calendar-rename-{size['viewport']['width']}-{theme}")
        page.get_by_test_id("pln-cal-save").click()
        expect(page.get_by_text("Calendar updated")).to_be_visible()
        expect(letters.first).to_be_attached()  # the grid has been drawn again
        page.get_by_test_id("pln-cal-filter").press("Enter")
        expect(page.get_by_role("menuitem", name="☑ D Deep work")).to_be_visible()
        ui.shot(page, f"calendar-renamed-{size['viewport']['width']}-{theme}")
        page.get_by_role("menuitem", name="Names and colours…").click()
        page.get_by_test_id(button).click()
        # the clock stands still here, so a notice of the fixture stays over the buttons
        page.get_by_test_id("pln-cal-reset").press("Enter")
        expect(letters).to_have_count(0)
        page.get_by_test_id("pln-cal-filter").press("Enter")
        expect(page.get_by_role("menuitem", name="☑ D Deep work")).to_have_count(0)
