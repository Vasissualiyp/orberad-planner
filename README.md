# orberad-planner

<img src="docs/orberad.svg" align="right" width="72" alt="The logo of Orberad">

A plugin of [Orberad](https://github.com/Vasissualiyp/orberad): your agenda, calendar and tasks beside your
agents, with items pinned to the groups they belong to.

![The agenda: agents that need you, then today's events and due tasks](docs/screenshots/agenda.png)

## What it does

- A page "Planner" (keys `g p`) with three tabs. **Agenda**: the next days, events and due tasks.
  **Calendar**: day, week and month (on a phone day and month); drag an event to move it (with a
  finger: hold, then drag), pull its lower edge to change its length, undo either. **Tasks**: add, edit, finish,
  comment, filter.
- A **Today** list under the agent list, also a panel of a workspace.
- From a task or event: start an agent with it, attach it to an agent, type it into a message, or
  pin it to a group or project.
- Pinned items show **on the graph** as small pills under their group, and on the **Groups** page.
  Drag one to another group to move it (Ctrl or Command: copy), with Undo. Far out they shrink to
  an icon and then to a count; done and past ones fold away; each kind can be switched off.
  On a phone a tap opens the item, with Move and Remove.
- Calendars can be renamed and recoloured from the calendar's filter menu.

## What you need

- Orberad 1.13 or newer (below 2).
- A source of tasks and events. The built-in one needs the plugin
  [command-bridge](https://github.com/Vasissualiyp/orberad-command-bridge) and a program of yours (your assistant) that
  offers the areas `tasks` and `cal`, described in [docs/contract.md](docs/contract.md). The program connects whatever
  you use, for example CalDAV or Vikunja. Another plugin can add a source of its own.

Without a source the page says so and nothing runs.

## Install

1. Install [Orberad](https://github.com/Vasissualiyp/orberad).
2. Add the bridge, then this plugin:

   ```sh
   orberad plugin add https://github.com/Vasissualiyp/orberad-command-bridge
   orberad plugin add https://github.com/Vasissualiyp/orberad-planner
   ```

3. Name your program in `~/.config/orberad/config.toml`
   ([how the bridge runs it](https://github.com/Vasissualiyp/orberad-command-bridge#configuration)):

   ```toml
   [plugins.command-bridge]
   command = ["my-assistant"]
   ```

4. Run `orberad web restart`.
5. Open **Planner** (keys `g p`). In a terminal, `orberad planner status` says which source is used.

**From a checkout** instead of `orberad plugin add`, name the directories in `config.toml`, then restart:

```toml
[plugins]
paths = ["/home/alice/src/orberad-command-bridge", "/home/alice/src/orberad-planner"]
```

**Update, switch off, remove:**

```sh
orberad plugin update planner
orberad plugin disable planner       # and: orberad plugin enable planner
orberad plugin remove planner        # keeps its settings and state; --purge deletes them
orberad web restart                # after any of these
```

A directory named in `paths` cannot be removed with `remove`: take it out of the file. See
[Plugins](https://github.com/Vasissualiyp/orberad/blob/main/docs/plugins.md).

## Use it

Open the menu of a task or event to start an agent with it, attach it to an agent, or pin it to a group. Pinned items
show on the graph as pills under their group.

![The graph with tasks and an event pinned under their groups](docs/screenshots/graph.png)

<p>
  <img src="docs/screenshots/calendar.png" width="70%" alt="A week in the calendar">
  <img src="docs/screenshots/phone.png" width="24%" alt="The agenda on a phone">
</p>

The pictures show made-up data from the test stand-in.

## Settings

In `[plugins.planner]` of `config.toml`.

**Config file only** (the web page shows them and cannot change them), because they pick where data
comes from, where agents start, or what agents may do:

| setting | default | meaning |
|---|---|---|
| `tasks_source`, `calendar_source` | empty | the source to use; empty: the first available |
| `start_defaults` | empty | `kind`, `host`, `cwd`, `model` offered when an agent is started from an item |
| `agent_tools` | `false` | let agents read every task, event and pin |
| `agent_emails` | `false` | show attendee e-mail addresses to agents |
| `agent_comments_per_hour` | `6` | task comments an agent may post in an hour, 0 to 60 |

**Also from the web page** (a change counts from the next start of the server, `orberad web restart`):

| setting | default | meaning |
|---|---|---|
| `week_start` | `1` | first day of the week, 0 is Sunday |
| `agenda_days` | `3` | days in the Agenda, 1 to 14 |
| `hidden_calendars` | none | calendars hidden on a new device |
| `calendars` | none | `{id: {name, colour}}`; a choice made in the filter menu comes first |
| `on_end` | `comment` | comment on the task when its agent finishes, or `none` |
| `agent_comments_per_day` | `6` | such end comments per agent and day, 0 to 50 |

## Privacy and security

- Only the owner sees anything of the planner. A viewer device gets nothing, not even titles.
- Changing a task or an event, and starting an agent, take a click by a person.
- An agent reads only the item a person gave it: started from it, attached to it, or typed
  `@task:<id>` or `@event:<id>` to it from the web page. It can comment on such a task and change
  nothing else. Reading everything needs `agent_tools = true` in the config file.
- What counts is the planner's own list of links, which only those acts of a person write. The
  `refs` and `origin` on an agent's record prove nothing, since an agent can start a helper with
  any of them. A successor gets the links of its source only when a person made the handoff in
  the web page.
- Links are kept on the machine where the planner's web server runs. An agent started on another
  machine has none there, so its tools refuse; its first message carries the item instead.
- The command line is for people: an agent is refused. Agents read through their fleet tools.
- Text from a source is shown as text only, never as HTML.
- The plugin itself reaches no network and runs no program. It stores ids (links, pins), never
  titles, apart from the calendar names you choose yourself.
- Answers of the source are cached on your machine by `command-bridge`.

## Command line

`orberad planner --help` lists the subcommands: `status`, `agenda`, `cal`, `event`, `sync`, `tasks`,
`task`, `start`, `link`, `items`, `pin`, `unpin` and `move-items`. Inside an agent the command is
refused.

## Bridge area

The program behind `command-bridge` implements the areas `tasks` 1.0 and `cal` 1.0:
[docs/contract.md](docs/contract.md).

## Limits / not verified yet

- The tests use a stand-in for the assistant's program. No real calendar or task server is part of them.
- Pins and links are kept on the machine of the planner's web server. An agent on another machine gets the item in its
  first message, and its tools refuse.

## For other plugins

Another source, another kind of item, and the events to listen to:
[docs/for-plugins.md](docs/for-plugins.md).

## Development

With `orberad` installed with its `dev` extra, and `orberad-command-bridge` cloned beside this
directory (or named by `ORBERAD_BRIDGE`):

```sh
python -m pytest                # every test, the browser ones too; no PYTHONPATH, nothing installed
python -m pytest -m "not e2e"   # without the browser
scripts/check fast              # lint, unit and JavaScript tests; PYTHON names the interpreter
scripts/check e2e               # browser tests (Playwright); screenshots go to tests/e2e/shots
orberad plugin check .
```

The tests that need the real bridge are skipped when it is missing.

## Licence

AGPL-3.0-or-later. See [LICENSE](LICENSE).
