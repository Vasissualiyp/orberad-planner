"""Tasks and what agents get from them: done and undo, the forms, the sheet, the start sheet, the
card badge and the chat, attaching and dragging."""

from __future__ import annotations

import re

import ui
from playwright.sync_api import expect


def row(page, ident):
    return page.locator(f'[data-row="task:{ident}"]')


def task_of(server, ident):
    return server.get(f"tasks/{ident}")["task"]


def test_done_and_undo_from_the_toast_and_the_key(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    row(page, "t104").locator(".pln-cb").click()
    expect(row(page, "t104")).to_have_count(0)
    assert task_of(server, "t104")["done"] is True
    page.get_by_role("button", name="Undo").click()
    expect(row(page, "t104")).to_have_count(1)
    assert task_of(server, "t104")["done"] is False
    row(page, "t104").locator(".pln-main").focus()
    page.keyboard.press("x")
    expect(row(page, "t104")).to_have_count(0)
    page.keyboard.press("u")
    expect(row(page, "t104")).to_have_count(1)
    assert task_of(server, "t104")["done"] is False


def test_filters_are_kept_on_the_device(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    page.get_by_label("search tasks").fill("zzz-nothing")
    expect(page.get_by_test_id("pln-tasks")).to_contain_text("No task matches")
    page.get_by_label("search tasks").fill("")
    page.get_by_label("due", exact=True).select_option("overdue")
    expect(row(page, "t102")).to_be_visible()
    expect(row(page, "t104")).to_have_count(0)
    page.reload()
    expect(page.get_by_label("due", exact=True)).to_have_value("overdue")
    expect(row(page, "t102")).to_be_visible()


def test_add_with_a_quick_line_and_a_preview(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    page.get_by_test_id("pln-new").click()
    page.get_by_test_id("pln-quick").fill("Book the room tomorrow !2")
    expect(page.get_by_test_id("pln-preview")).to_contain_text("Will add: Book the room")
    page.get_by_test_id("pln-save").click()
    expect(page.get_by_test_id("pln-task-form")).to_have_count(0)
    expect(page.get_by_test_id("pln-tasks")).to_contain_text("Book the room")
    stored = [t for t in server.fake("tasks")["tasks"] if t["title"] == "Book the room"]
    assert stored[0]["priority"] == 2 and stored[0]["due"] == "2030-03-19"


def test_sheet_comment_and_edit(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    row(page, "t101").locator(".pln-main").click()
    sheet = page.get_by_test_id("pln-task-sheet")
    expect(sheet).to_contain_text("Checklist 2 of 5")
    expect(sheet).to_contain_text("alice")
    ui.shot(page, "task-sheet-desktop-light")
    sheet.get_by_test_id("pln-comment-text").fill("Looks <b>good</b>")
    sheet.get_by_test_id("pln-comment-post").click()
    expect(sheet.locator(".pln-comments")).to_contain_text("Looks <b>good</b>")
    sheet.get_by_test_id("pln-act-edit").click()
    form = page.get_by_test_id("pln-task-form")
    form.get_by_label("title").fill("Renamed in the test")
    form.get_by_test_id("pln-save").click()
    expect(page.get_by_test_id("pln-tasks")).to_contain_text("Renamed in the test")
    assert task_of(server, "t101")["title"] == "Renamed in the test"
    page.get_by_role("button", name="Undo").click()
    expect(page.get_by_test_id("pln-tasks")).not_to_contain_text("Renamed in the test")


def test_texts_of_others_are_text(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    row(page, "t107").locator(".pln-main").click()
    sheet = page.get_by_test_id("pln-task-sheet")
    expect(sheet).to_contain_text("<")
    assert page.evaluate("window.__xss === undefined")
    assert sheet.locator("img, script, iframe").count() == 0


def start_agent(page, server, ident) -> str:
    row(page, ident).get_by_role("button", name=re.compile("^actions")).click()
    page.get_by_role("menuitem", name="Start agent").click()
    sheet = page.get_by_test_id("pln-start-sheet")
    expect(sheet.get_by_test_id("pln-prompt")).to_contain_text(f"@task:{ident}")
    expect(sheet.get_by_test_id("pln-start")).to_be_enabled()
    return sheet


def test_start_sheet_then_the_badge_and_the_chips(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    sheet = start_agent(page, server, "t101")
    expect(sheet.get_by_test_id("pln-prompt")).not_to_contain_text("demo")
    expect(sheet).to_contain_text("Post a summary on the task")
    with ui.opened(server, ui.DESKTOP, "dark") as dark:
        ui.planner(dark, server, "tasks")
        start_agent(dark, server, "t101")
        ui.shot(dark, "start-sheet-desktop-dark")
    sheet.get_by_label("directory").fill("~/src/demo-project")
    sheet.get_by_label("name", exact=True).fill("from-the-planner")
    sheet.get_by_test_id("pln-start").click()
    page.wait_for_url(re.compile(r"/app/agents/"))
    chips = page.get_by_test_id("pln-chat-items")
    expect(chips).to_contain_text("☐")
    expect(chips.get_by_role("button", name=re.compile("Detach"))).to_have_count(0)
    expect(page.locator(".list")).to_contain_text("t101")
    ui.shot(page, "agent-chat-desktop-light")
    chips.get_by_test_id("pln-chip").click()
    expect(page.get_by_test_id("pln-task-sheet")).to_contain_text("#t101")
    page.keyboard.press("Escape")
    # the button by the message box puts the reference into it
    page.get_by_test_id("pln-compose").click()
    page.get_by_test_id("pln-item-pick").get_by_label("search").fill("")
    page.get_by_test_id("pln-item-pick").get_by_text("task t103").click()
    expect(page.locator(".composer")).to_contain_text("t103")
    # a second agent on the same task is told about the first
    ui.planner(page, server, "tasks")
    sheet = start_agent(page, server, "t101")
    expect(sheet.get_by_test_id("pln-working")).to_contain_text("from-the-planner")
    expect(sheet.get_by_test_id("pln-start")).to_have_text("Start another")


def test_attach_from_the_sheet_and_detach(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    row(page, "t103").locator(".pln-main").click()
    page.get_by_test_id("pln-act-attach").click()
    first = page.get_by_test_id("pln-agent-pick").locator("[data-agent]").first
    ref = first.get_attribute("data-agent")
    first.click()
    expect(page.get_by_text("Attached @task:t103")).to_be_visible()
    held = server.get(f"links?agents={ref}")["agents"][ref]["task"]
    assert [r["id"] for r in held] == ["t103"]
    expect(row(page, "t103").locator(".pln-agent")).to_have_count(1)
    page.get_by_test_id("pln-task-sheet").get_by_role("button", name=re.compile("^Detach")).click()
    expect(row(page, "t103").locator(".pln-agent")).to_have_count(0)


def test_a_row_dragged_onto_an_agent_chip_attaches(server, desktop):
    cards = server.http.get("/api/fleet").json()["cards"]
    ref = next(c["ref"] for c in cards if c["main"] and c["state"] != "dead")
    server.post("links", {"agent": ref, "add": [{"kind": "task", "id": "t103"}]})
    page = ui.planner(desktop, server, "tasks")
    chip = row(page, "t103").locator(".pln-agent")
    expect(chip).to_have_count(1)
    start = ui.centre(page, row(page, "t101").locator(".pln-name"))
    ui.mouse_drag(page, start, ui.centre(page, chip))
    expect(page.get_by_text("Attached @task:t101")).to_be_visible()
    held = server.get(f"links?agents={ref}")["agents"][ref]["task"]
    assert {r["id"] for r in held} == {"t103", "t101"}


def test_pin_to_a_group_and_filter_by_it(server, desktop):
    page = ui.planner(desktop, server, "tasks")
    row(page, "t104").locator(".pln-main").click()
    page.get_by_test_id("pln-act-group").click()
    page.get_by_test_id("pln-target-pick").locator('[data-target="g-demo-project"]').click()
    expect(page.get_by_test_id("pln-pins")).to_contain_text("in demo-project")
    page.keyboard.press("Escape")
    page.get_by_label("group", exact=True).select_option("g-docs")
    expect(row(page, "t104")).to_have_count(0)
    page.get_by_label("group", exact=True).select_option("g-demo-project")
    expect(row(page, "t104")).to_be_visible()


def test_phone_sheet_and_insert(server, phone):
    page = ui.planner(phone, server, "tasks")
    row(page, "t101").locator(".pln-main").click()
    sheet = page.get_by_test_id("pln-task-sheet")
    expect(sheet).to_contain_text("Checklist")
    ui.shot(page, "task-sheet-phone-light")
    ui.no_sideways_scroll(page)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    sheet.get_by_test_id("pln-act-insert").click()
    expect(page.get_by_text("Copied @task:t101")).to_be_visible()


def test_the_today_panel_section_in_the_sidebar(server, desktop):
    today = desktop.get_by_test_id("pln-today")
    expect(today).to_contain_text("due today")
    expect(today.locator("[data-row^='event:']").first).to_be_visible()
    ui.shot(desktop, "agents-today-desktop-light")
