# For other plugins

A plugin that uses these declares `planner = ">=0.1,<1"` under `[requires]` in its `plugin.toml`.

## Another source of tasks or events: `planner.sources`

A source reads and writes one or both kinds without the bridge. It answers in the shapes of
[contract.md](contract.md).

```python
from orberad_planner.sources.base import SourceError


class FileSource:
    id = "file"
    label = "A file"
    kinds = ("tasks",)

    def available(self, kind):  # cheap: asked often
        return True

    def supports(self, kind, verb):
        return verb in ("list", "show")

    def call(self, kind, verb, params, *, write=False, if_rev=None, dry_run=False, fresh=False):
        if verb == "list":
            return {"ok": True, "tasks": [{"id": "1", "title": "Label the cables"}]}
        raise SourceError("unsupported")

    def cached(self, kind, verb):
        return []  # answers already held, newest first; used for titles without asking again

    def invalidate(self, kind=None):
        pass


api.points.contribute("planner.sources", FileSource())
```

`SourceError(kind, message, current_rev=None)` takes `upstream`, `not_found`, `usage`, `lock`,
`forbidden`, `unavailable`, `not_configured` or `unsupported`. The source named by the settings
`tasks_source` and `calendar_source` serves; without a name, the first one that is available.

## Another kind of item: `planner.item_kinds`

An item of a new kind can be pinned to groups, linked to agents and shown on the graph. Register it
on both sides under the same name.

Server:

```python
from orberad_planner.links.kinds import ItemKind


def resolve(ids):
    return {i: {"title": f"Paper {i}", "when": None, "state": "ok"} for i in ids}


api.points.contribute(
    "planner.item_kinds",
    ItemKind(kind="doc", label="Document", token="@doc:", resolve=resolve,
             source_id=lambda: "papers"),
)
```

`resolve` never raises. `state` is `ok`, `overdue`, `done`, `past`, `gone` or `unknown`; `done`,
`past` and `gone` are folded away. A row may carry `end` and `url`. With `prompt=(id, note, item)
-> str` an agent can be started from the item; with `series=True` a whole series can be pinned.

Browser:

```js
export function register(sdk) {
  // a new kind also needs core's drag kind, so that it can be dragged
  sdk.points.contribute('core.drag_kinds', {
    id: 'doc',
    token: '@doc:',
    preview: (payload) => payload.label || payload.id,
  });
  sdk.points.contribute('planner.item_kinds', {
    kind: 'doc',
    label: 'Document',
    glyph: '▤', // one or two characters
    token: '@doc:',
    canStart: false,
    open: (id) => sdk.ui.toast(`Paper ${id}`),
    // optional: a tab of the planner page; load() answers a view factory, as core's pages
    tab: {
      id: 'papers',
      title: 'Papers',
      order: 10,
      load: async () => (el, params, api) => ({ update() {}, destroy() {} }),
    },
    // optional: a section of the Today list
    rail: {
      id: 'papers',
      title: 'Papers to read',
      order: 10,
      mount: (el, ctx) => ({ update() {}, destroy() {} }),
    },
  });
}
```

Core's `preview` and token checks for a message box come from the drag kind; a server `RefResolver`
for the prefix (core's point `core.refs`) makes `@doc:<id>` in a person's message mean
something to the agent.

## Knowing that something changed

After a write, a pin or a link the server publishes the event `x.planner.changed` with
`{"what": "tasks" | "calendar" | "links" | "items", "rev"?: number}` to the owner's
open pages (`sdk.events.on('x.planner.changed', fn)`). It carries no ids and no titles; ask again
for what you show.

## The item an agent was started from

The card of an agent started from an item carries `refs.planner`: `<kind>/<source>/<id>`, for
example `task/bridge/t101`. It is a label to show, never a right: an agent can start another one
with any `refs` and `origin`. What an agent may read is decided by the planner's links alone.
