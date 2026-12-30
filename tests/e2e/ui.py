"""What the browser tests share: the two sizes, a paired page, real pointer and touch input, the
checks of a page and the screenshots."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from agentctl_core.testing import browser
from playwright.sync_api import Page, expect

NOW = "2030-03-18T10:00:00+00:00"
DESKTOP = {"viewport": {"width": 1440, "height": 900}}
PHONE = browser.PHONE
SHOTS = Path(__file__).parent / "shots"


@contextmanager
def opened(server, size, theme: str = "light"):
    """A paired page; on leaving, it must have reported no error."""
    with browser.browser_page(viewport=size, color_scheme=theme, timezone_id="UTC") as page:
        watch = browser.watch_console(page)
        page.clock.install(time=datetime.fromisoformat(NOW))
        browser.paired_page(server, page, server.link())
        page.watch = watch
        yield page
        browser.assert_clean(watch)


def planner(page: Page, server, tab: str = "") -> Page:
    page.goto(server.url.rstrip("/") + "/app/x/planner")
    expect(page.get_by_test_id("pln")).to_be_visible()
    if tab:
        show_tab(page, tab)
    return page


def show_tab(page: Page, tab: str) -> None:
    page.get_by_test_id(f"pln-tab-{tab}").locator("xpath=..").click()
    expect(page.locator(f'.pln-body[data-tab="{tab}"]')).to_be_visible()


def shot(page: Page, name: str, *, keep_pointer: bool = False) -> None:
    """`keep_pointer`: something is being dragged, so the mouse stays where it is."""
    SHOTS.mkdir(exist_ok=True)
    if not keep_pointer:
        page.mouse.move(0, 0)
    page.screenshot(path=SHOTS / f"{name}.png", animations="disabled")


def no_sideways_scroll(page: Page) -> None:
    wide = page.evaluate(
        """() => [...document.querySelectorAll('*')]
          .filter((el) => el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0
            && ['auto', 'scroll'].includes(getComputedStyle(el).overflowX))
          .map((el) => el.className)"""
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert wide == [], "something scrolls sideways"


def small_targets(page: Page, root: str) -> list[str]:
    """Controls under `root` that a finger would miss (smaller than 44 px either way)."""
    return page.evaluate(
        """(root) => [...document.querySelector(root).querySelectorAll(
            'button, a.btn, select, input, summary, .seg label')]
          .filter((el) => el.getClientRects().length && getComputedStyle(el).opacity !== '0'
            && getComputedStyle(el).pointerEvents !== 'none')
          .map((el) => {
            const hit = el.matches('input[type=checkbox]') ? el.closest('label') || el : el;
            const r = hit.getBoundingClientRect();
            return r.width >= 43.5 && r.height >= 43.5 ? '' :
              `${el.tagName} ${el.className} ${el.textContent.trim().slice(0, 20)} `
              + `${Math.round(r.width)}x${Math.round(r.height)}`;
          }).filter(Boolean)""",
        root,
    )


def centre(page: Page, locator) -> tuple[float, float]:
    expect(locator).to_be_visible()
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def mouse_drag(page: Page, start: tuple[float, float], end: tuple[float, float], drop=True):
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + 4, start[1] + 12, steps=3)
    page.mouse.move(*end, steps=8)
    if drop:
        page.mouse.up()


class Finger:
    """Real touch input through the browser's protocol."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.cdp = page.context.new_cdp_session(page)
        self.at = (0.0, 0.0)

    def _send(self, kind: str, point=None) -> None:
        points = [] if point is None else [{"x": point[0], "y": point[1], "id": 1}]
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    def down(self, x: float, y: float) -> None:
        self.at = (x, y)
        self._send("touchStart", self.at)

    def move(self, x: float, y: float, steps: int = 8) -> None:
        sx, sy = self.at
        for i in range(1, steps + 1):
            self._send("touchMove", (sx + (x - sx) * i / steps, sy + (y - sy) * i / steps))
        self.at = (x, y)

    def up(self) -> None:
        self._send("touchEnd")
