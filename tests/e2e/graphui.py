"""What the tests of the graph share: getting there, the zoom, the pills and places to drop on."""

from __future__ import annotations

import json
import math

from playwright.sync_api import Page, expect

DEMO, DOCS = "g-demo-project", "g-docs"
TASK = {"kind": "task", "id": "t101"}
OVERDUE = {"kind": "task", "id": "t102"}
DONE = {"kind": "task", "id": "t106"}
REVIEW = {"kind": "event", "id": "e02"}


def pin(server, target: str, *items: dict) -> None:
    server.post(f"items/{target}", {"op": "add", "items": list(items)})


def pinned(server, target: str) -> set[str]:
    held = server.get("items")["targets"].get(target, {}).get("top", [])
    return {f"{row['kind']}:{row['id']}" for row in held}


def graph(page: Page, server) -> Page:
    page.evaluate("localStorage.setItem('orberad.view', JSON.stringify('graph'))")
    page.goto(server.url.rstrip("/") + "/app/agents")
    expect(page.locator(".graph-svg .gc").first).to_be_visible()
    return page


def pill(page: Page, item: str, target: str = DEMO):
    mark = "data-project" if target.startswith("p-") else "data-group"
    return page.locator(
        f'.graph-svg [data-testid="pln-pill"][data-item="{item}"][{mark}="{target}"]'
    )


def zoom(page: Page) -> float:
    return page.evaluate("JSON.parse(localStorage.getItem('orberad.graph.view') || '{\"k\": 1}').k")


def zoom_to(page: Page, k: float, at: str = DEMO) -> None:
    """With the wheel over a group, as a person would."""
    disc = page.locator(f'.graph-svg .gc[data-gid="{at}"] .disc')
    box = disc.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    # the graph has not stored a view before the first move of the camera
    page.mouse.wheel(0, -1)
    page.wait_for_timeout(100)
    page.mouse.wheel(0, -math.log(k / zoom(page)) / 0.0015)
    page.wait_for_function(
        "(k) => Math.abs(JSON.parse(localStorage.getItem('orberad.graph.view')).k - k) < 0.05",
        arg=k,
    )
    settled(page)


def settled(page: Page) -> None:
    """The pills are drawn again after a zoom or a move of the circles: wait until they stay."""
    page.wait_for_function(
        """async () => {
          const first = () => document.querySelector('.graph-svg .pln-gitems');
          const held = first();
          await new Promise((done) => setTimeout(done, 250));
          return held === first();
        }"""
    )


def places(page: Page) -> str:
    """Where the graph has put its circles, rhombi and agents."""
    return json.dumps(
        page.evaluate(
            """() => [...document.querySelectorAll('.graph-svg :is(.gc, .nd, .pj)')]
              .map((el) => el.getAttribute('transform')).sort()"""
        )
    )


def spot(page: Page, gid: str) -> tuple[float, float]:
    """A point inside the group's disc where a drop lands on the group, not on an agent."""
    disc = page.locator(f'.graph-svg .gc[data-gid="{gid}"] .disc')
    expect(disc).to_be_visible()
    found = page.evaluate(
        """(gid) => {
          const r = document.querySelector(`.graph-svg .gc[data-gid="${gid}"] .disc`)
            .getBoundingClientRect();
          for (let fy = 0.2; fy < 0.9; fy += 0.07) for (const fx of [0.5, 0.35, 0.65, 0.25, 0.75]) {
            const x = r.x + r.width * fx, y = r.y + r.height * fy;
            const top = document.elementFromPoint(x, y);
            if (top?.closest('.gc')?.dataset.gid === gid) return [x, y];
          }
          return null;
        }""",
        gid,
    )
    assert found, f"no free spot in {gid}"
    return found[0], found[1]
