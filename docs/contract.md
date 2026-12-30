# Areas `tasks` 1.0 and `cal` 1.0

What the planner asks of the program behind `command-bridge`, and what it expects back. The bridge
contract says how a call is made (the envelope, `write`, `dry_run`, `if_rev`, errors, staleness);
this page says what these two areas add to it. A program lists the verbs it has in
`describe.verbs`; the page offers only what is there.

## Rules for both areas

- Ids are strings that match `[A-Za-z0-9_.-]{1,64}` (bridge contract 9.8). A row without a usable
  id is dropped.
- Times are ISO-8601 with an offset, or `YYYY-MM-DD` for a day without time. All-day events carry
  dates and the end is the day after the last one.
- Text is plain text. Unknown keys are dropped, long text is cut.
- `rev` changes whenever the object changes. A write with `if_rev` that no longer matches answers
  kind `lock` with `current_rev`.
- A write has `"write": true` in `describe.verbs`.

In the examples only `params` and the keys of the area are shown.

## Area `tasks`

| verb | params | answer |
|---|---|---|
| `tasks.list` (`ttl` 60) | `q?`, `project?` id, `label?` id, `due?` `any`, `overdue`, `today`, `7d` or `none`, `done?` (default false: open tasks only), `ids?` (at most 200), `limit?` (default 200, max 1000), `cursor?` | `tasks`, `projects`, `labels`, `next`, `total`, `truncated` |
| `tasks.show` (`ttl` 30) | `id`, `comments?` 0 to 20 (default 5) | `task` in full |
| `tasks.add` (write) | `title` (1 to 300) or `magic` (a quick-add line the program reads, 1 to 500); `description?`, `project?`, `due?`, `priority?` 0 to 5, `labels?` (label titles, at most 20) | `task`; with `dry_run` also `preview`, and `task` has an empty id |
| `tasks.edit` (write) | `id` and at least one of `title`, `description`, `project`, `due` (null clears), `priority`, `labels` | `task` |
| `tasks.done` (write) | `id`, `done` | `task` |
| `tasks.comment` (write) | `id`, `text` (1 to 4000) | `comment` |

`due` is judged in the person's time zone (`client.tz`). `if_rev` applies to `edit` and `done`.

A **task row**: `id`, `title`, `done`, `due` (time, date or null), `start`, `end`, `priority`
(0 to 5), `project` (id or null), `labels` (label ids), `percent`, `repeat` (words such as "every
week", or null), `has_description`, `checklist` (`{"done", "total"}` or null), `updated`, `rev`,
`url` (`http` or `https`, or null). A **task in full** adds `description` (or `description_html`,
which is turned into text), `comments`, `related` (`{"id", "title", "kind"}`), `attachments`
(`{"name", "bytes"?}`) and `created`. A **comment** is `{"id", "author", "at", "text"}`. A
**project** is `{"id", "title", "parent", "colour", "archived"}`, a **label** `{"id", "title",
"colour"}`; a colour is `#rrggbb` or empty.

### Examples

```json
// tasks.list
{"params": {"due": "7d", "done": false, "limit": 200}}
{"ok": true, "v": 1, "as_of": "2030-03-18T10:00:00+00:00",
 "tasks": [{"id": "t101", "title": "Write the release notes", "done": false, "due": "2030-03-20",
            "start": null, "end": null, "priority": 2, "project": "p-docs", "labels": ["l-docs"],
            "percent": 0, "repeat": null, "has_description": true, "checklist": null,
            "updated": "2030-03-17T09:00:00+00:00", "rev": "r3", "url": null}],
 "projects": [{"id": "p-docs", "title": "Docs", "parent": null, "colour": "", "archived": false}],
 "labels": [{"id": "l-docs", "title": "docs", "colour": "#4e79a7"}],
 "next": null, "total": 1, "truncated": false}

// tasks.show
{"params": {"id": "t101", "comments": 1}}
{"ok": true, "v": 1, "task": {"id": "t101", "title": "Write the release notes", "done": false,
 "rev": "r3", "description": "Cover the new page.",
 "comments": [{"id": "c1", "author": "alice", "at": "2030-03-17T09:00:00+00:00",
               "text": "Draft is in the docs folder."}],
 "related": [], "attachments": [], "created": "2030-03-01T09:00:00+00:00"}}

// tasks.add, write
{"params": {"magic": "Call the printer +docs !2 2030-03-21"}}
{"ok": true, "v": 1, "task": {"id": "t120", "title": "Call the printer", "done": false,
 "due": "2030-03-21", "priority": 2, "project": "p-docs", "rev": "r1"}}

// tasks.edit, write, if_rev "r3"
{"params": {"id": "t101", "due": "2030-03-22"}}
{"ok": true, "v": 1, "task": {"id": "t101", "title": "Write the release notes",
 "due": "2030-03-22", "rev": "r4"}}

// tasks.done, write
{"params": {"id": "t101", "done": true}}
{"ok": true, "v": 1, "task": {"id": "t101", "title": "Write the release notes", "done": true,
 "percent": 100, "rev": "r5"}}

// tasks.comment, write
{"params": {"id": "t101", "text": "Sent for review."}}
{"ok": true, "v": 1, "comment": {"id": "c2", "author": "alice",
 "at": "2030-03-18T10:01:00+00:00", "text": "Sent for review."}}
```

## Area `cal`

| verb | params | answer |
|---|---|---|
| `cal.list` (`ttl` 120) | `from`, `to` (at most 62 days apart), `cals?` (calendar ids), `q?`, `limit?` (default 500, max 2000) | `calendars`, `events`, `synced_at`, `truncated` |
| `cal.show` (`ttl` 60) | `id` of an occurrence or of a series | `event` in full; a series id answers its next occurrence |
| `cal.add` (write) | `cal`, `title`, `start`, `end?` (default one hour later, all day: the next day), `all_day?`, `location?`, `description?` | `event` |
| `cal.edit` (write) | `id`, at least one of `title`, `start`, `end`, `all_day`, `location`, `description`; `scope` `one` or `all` when the event repeats | `event` |
| `cal.delete` (write) | `id`, `scope` as for edit | `deleted` |
| `cal.sync` (write) | none | `synced_at` |

Repeating events come expanded into occurrences. An event is in the window when it ends after
`from` and starts before `to`. A repeating event changed without `scope` answers `usage`; a
read-only calendar answers `forbidden`. `if_rev` applies to `edit` and `delete`. `sync` asks the
program to fetch from its calendar server.

A **calendar**: `{"id", "name", "colour", "readonly"}`. An **event row**: `id`, `series` (id or
null), `cal`, `title`, `start`, `end`, `all_day`, `tz`, `location`, `recurring`, `status`
(`confirmed`, `tentative`, `cancelled`), `has_description`, `attendees_n`, `updated`, `rev`. An
**event in full** adds `description`, `organizer` (`{"name", "email"}` or null), `attendees` (at
most 50, `{"name", "email", "role", "partstat"}`), `url`, `conference`, `categories`,
`rrule_text`.

### Examples

```json
// cal.list
{"params": {"from": "2030-03-18T00:00:00+00:00", "to": "2030-03-25T00:00:00+00:00", "limit": 500}}
{"ok": true, "v": 1,
 "calendars": [{"id": "work", "name": "Work", "colour": "#4e79a7", "readonly": false}],
 "events": [{"id": "e02", "series": null, "cal": "work", "title": "Design review",
             "start": "2030-03-19T14:00:00+00:00", "end": "2030-03-19T15:30:00+00:00",
             "all_day": false, "tz": "", "location": "Room 2", "recurring": false,
             "status": "confirmed", "has_description": true, "attendees_n": 2,
             "updated": "2030-03-10T09:00:00+00:00", "rev": "r1"}],
 "synced_at": "2030-03-18T09:55:00+00:00", "truncated": false}

// cal.show
{"params": {"id": "e02"}}
{"ok": true, "v": 1, "event": {"id": "e02", "cal": "work", "title": "Design review",
 "start": "2030-03-19T14:00:00+00:00", "end": "2030-03-19T15:30:00+00:00", "rev": "r1",
 "description": "Bring the sketches.",
 "organizer": {"name": "alice", "email": "alice@example.com"},
 "attendees": [{"name": "bob", "email": "bob@example.com", "role": "REQ-PARTICIPANT",
                "partstat": "ACCEPTED"}],
 "url": "", "conference": "", "categories": [], "rrule_text": ""}}

// cal.add, write
{"params": {"cal": "work", "title": "Planning", "start": "2030-03-21T09:00:00+00:00"}}
{"ok": true, "v": 1, "event": {"id": "new-1", "cal": "work", "title": "Planning",
 "start": "2030-03-21T09:00:00+00:00", "end": "2030-03-21T10:00:00+00:00", "rev": "r1"}}

// cal.edit, write, if_rev "r1"
{"params": {"id": "standup-20300319", "start": "2030-03-19T09:30:00+00:00",
            "end": "2030-03-19T09:45:00+00:00", "scope": "one"}}
{"ok": true, "v": 1, "event": {"id": "standup-20300319", "series": "s-standup", "cal": "work",
 "title": "Team stand-up", "start": "2030-03-19T09:30:00+00:00",
 "end": "2030-03-19T09:45:00+00:00", "rev": "r2"}}

// cal.delete, write
{"params": {"id": "e02"}}
{"ok": true, "v": 1, "deleted": "e02"}

// cal.sync, write
{"params": {}}
{"ok": true, "v": 1, "synced_at": "2030-03-18T10:00:00+00:00"}
```

A preview (`dry_run`) of any write answers `{"ok": true, "dry_run": true, "preview": "..."}` and
changes nothing.

## Changelog

- `tasks` 1.0, `cal` 1.0: the verbs above.
