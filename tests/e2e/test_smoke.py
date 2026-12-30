"""The page loads with every part of the plugin and reports nothing."""

from __future__ import annotations

import pytest
import ui
from graphui import graph
from playwright.sync_api import expect


@pytest.mark.parametrize("size", [ui.DESKTOP, ui.PHONE], ids=["desktop", "phone"])
def test_every_part_loads(server, size):
    with ui.opened(server, size) as page:
        ui.planner(page, server)
        for tab in ("agenda", "calendar", "tasks"):
            ui.show_tab(page, tab)
            expect(page.locator(f'.pln-body[data-tab="{tab}"]')).to_be_visible()
        graph(page, server)
        expect(page.locator('.graph-svg [data-layer="planner.items"]')).to_be_attached()
        page.goto(server.url.rstrip("/") + "/app/groups")
        expect(page.locator(".grp-row").first).to_be_visible()
