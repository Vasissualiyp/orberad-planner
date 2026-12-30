"""A second small plugin, written here, adds an item kind with a tab and a section: it shows in the
planner, on the graph and among the toggles."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
import ui
from graphui import DEMO, graph, pill, pin
from orberad.testing import plugins, web
from playwright.sync_api import expect

from conftest import ROOT, STANDIN, Server

MANIFEST = """
manifest = 1
id = "papers"
name = "Papers"
version = "0.1.0"
description = "Documents for the planner's tests."
license = "AGPL-3.0-or-later"
[requires]
core = ">=1.13,<2"
planner = ">=0.1,<1"
[entry]
python = "orberad_papers:contributor"
"""

CONTRIBUTOR = """
from pathlib import Path

from orberad.kernel.contrib import AssetBundle


class Contributor:
    id = "papers"
    owner = "papers"
    requires = ("planner",)
    optional = ()

    def register(self, api):
        from orberad_planner.links.kinds import ItemKind

        def resolve(ids):
            return {i: {"title": "Paper " + i, "when": None, "state": "ok"} for i in ids}

        kind = ItemKind(
            kind="doc",
            label="Document",
            token="@doc:",
            resolve=resolve,
            source_id=lambda: "papers",
        )
        api.points.contribute("planner.item_kinds", kind)
        static = str(Path(__file__).parent / "static")
        api.points.contribute(
            "core.assets", AssetBundle(owner="papers", directory=static, entries=("index.js",))
        )


contributor = Contributor()
"""

SCRIPT = """
const paragraph = (text) => {
  const p = document.createElement('p');
  p.textContent = text;
  p.dataset.testid = 'papers';
  return p;
};
export function register(sdk) {
  sdk.points.contribute('core.drag_kinds', {
    id: 'doc',
    token: '@doc:',
    preview: (payload) => payload.label || payload.id,
  });
  sdk.points.contribute('planner.item_kinds', {
    kind: 'doc',
    label: 'Document',
    glyph: '▤',
    token: '@doc:',
    canStart: false,
    open: (id) => sdk.ui.toast(`Opened paper ${id}`),
    tab: {
      id: 'papers',
      title: 'Papers',
      order: 10,
      load: async () => (el) => {
        el.append(paragraph('No new papers.'));
        return { update() {}, destroy() {} };
      },
    },
    rail: {
      id: 'papers',
      title: 'Papers to read',
      order: 10,
      mount(el) {
        el.append(paragraph('Nothing to read.'));
        return { update() {}, destroy() {} };
      },
    },
  });
}
"""


def tree(root: Path) -> Path:
    files = {
        "plugin.toml": MANIFEST,
        "src/orberad_papers/__init__.py": CONTRIBUTOR,
        "src/orberad_papers/static/index.js": SCRIPT,
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text).lstrip())
    return root


@pytest.fixture
def both(tmp_path, fake_state, monkeypatch):
    home = plugins.home_with([ROOT, tree(tmp_path / "papers")], tmp_path / "both")
    monkeypatch.setenv("ORBERAD_HOME", str(home))
    env = {
        "ORBERAD_HOME": str(home),
        "ORBERAD_CONTRIB": STANDIN,
        "ORBERAD_PLANNER_FAKE_STATE": str(fake_state),
        "ORBERAD_PLANNER_FAKE_NOW": ui.NOW,
    }
    with web.ServerProcess("--fixture", "--seed", "0", env=env) as running:
        yield Server(running, fake_state)


def test_the_tab_the_section_the_pill_and_the_toggle(both):
    with ui.opened(both, ui.DESKTOP) as page:
        ui.planner(page, both, "papers")
        expect(page.get_by_test_id("papers")).to_have_text("No new papers.")
        expect(page.get_by_test_id("pln-new")).to_be_hidden()
        ui.shot(page, "other-kind-tab-light")
        page.keyboard.press("]")
        expect(page.locator('.pln-body[data-tab="agenda"]')).to_be_visible()
        page.goto(both.url.rstrip("/") + "/app/agents")
        today = page.get_by_test_id("pln-today")
        expect(today).to_contain_text("Papers to read")
        expect(today).to_contain_text("Nothing to read.")
        pin(both, DEMO, {"kind": "doc", "id": "d1"})
        graph(page, both)
        expect(pill(page, "doc:d1")).to_contain_text("▤ Paper d1")
        pill(page, "doc:d1").click()
        expect(page.get_by_text("Opened paper d1")).to_be_visible()
        page.get_by_role("button", name="Items on the graph").click()
        page.get_by_role("menuitem", name="☑ Documents").click()
        expect(pill(page, "doc:d1")).to_have_count(0)
