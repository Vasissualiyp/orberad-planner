"""The short text forms. Text of other people is cleaned for the terminal."""

from __future__ import annotations

import json
from datetime import date, datetime

from agentctl_core.cli.output import clean
from agentctl_core.model import ids


def _when(value: str) -> datetime | date:
    return date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value)


def _due(value: str | None) -> str:
    if not value:
        return ""
    found = _when(value)
    day = f"{found:%a %d %b}"
    return f"due {day}" if len(value) == 10 else f"due {day} {found:%H:%M}"


def task_line(task: dict, projects: dict[str, str]) -> str:
    box = "☑" if task["done"] else "☐"
    priority = {0: "", 1: "!", 2: "!2", 3: "!3"}.get(task["priority"], "!!")
    agents = " ".join(ids.sid(*ids.parse_ref(a["ref"])) for a in task.get("agents", []))
    parts = [
        box,
        task["id"],
        clean(task["title"]) or "(no title)",
        clean(projects.get(task["project"], "")),
        _due(task["due"]),
        priority,
        f"← {agents}" if agents else "",
    ]
    return "  ".join(p for p in parts if p)


def event_line(event: dict, letters: dict[str, str]) -> str:
    start = _when(event["start"])
    times = "all day    " if event["all_day"] else f"{start:%H:%M}-{_when(event['end']):%H:%M}"
    letter = letters.get(event["cal"]) or event["cal"][:1].upper()
    title = clean(event["title"]) or "(no title)"
    return f"{start:%a %d}  {times}  {title}  [{letter}]  {event['id']}"


def _projects(answer: dict) -> dict[str, str]:
    return {p["id"]: p["title"] for p in answer.get("projects", [])}


def _letters(answer: dict) -> dict[str, str]:
    return {c["id"]: c["letter"] for c in answer.get("calendars", [])}


def tasks(answer: dict) -> str:
    if not answer["configured"]:
        return answer["hint"]
    projects = _projects(answer)
    return "\n".join(task_line(t, projects) for t in answer["tasks"]) or "no tasks"


def events(answer: dict) -> str:
    if not answer["configured"]:
        return answer["hint"]
    letters = _letters(answer)
    return "\n".join(event_line(e, letters) for e in answer["events"]) or "no events"


def agenda(answer: dict) -> str:
    if not answer["configured"]:
        return answer["hint"]
    letters = _letters(answer)
    days: dict[str, list[str]] = {}
    for event in sorted(answer["events"], key=lambda e: (e["start"][:10], not e["all_day"])):
        days.setdefault(event["start"][:10], []).append(event_line(event, letters))
    for task in answer["due"]:
        days.setdefault(task["due"][:10], []).append(task_line(task, {}))
    out = []
    if answer["overdue"]:
        out += ["Overdue", *(task_line(t, {}) for t in answer["overdue"])]
    for day in sorted(days):
        out += [f"{date.fromisoformat(day):%A %d %B}", *days[day]]
    return "\n".join(out) or "nothing planned"


def task(answer: dict) -> str:
    if not answer["configured"]:
        return answer["hint"]
    found = answer["task"]
    lines = [task_line({**found, "agents": answer["agents"]}, {})]
    if found["description"]:
        lines += ["", clean(found["description"], lines=True)]
    lines += [f"{clean(c['author'])}: {clean(c['text'])}" for c in found["comments"]]
    return "\n".join(lines)


def event(answer: dict) -> str:
    if not answer["configured"]:
        return answer["hint"]
    found = answer["event"]
    lines = [event_line(found, {})]
    lines += [clean(found[k]) for k in ("location",) if found.get(k)]
    if found["description"]:
        lines += ["", clean(found["description"], lines=True)]
    return "\n".join(lines)


def status(answer: dict) -> str:
    lines = []
    for kind, found in answer["sources"].items():
        state = found["label"] if found["configured"] else found["hint"]
        lines.append(f"{kind}: {state}" + ("" if found["ok"] or not found["configured"] else
                                           " (does not answer)"))  # fmt: skip
    return "\n".join(lines)


def _item_line(item: dict) -> str:
    """ "(gone)" only when the source said so; an item it could not look up shows its id alone."""
    title = clean(item["title"]) or ("(gone)" if item.get("state") == "gone" else "")
    if item["kind"] == "task":
        return f"☐ {item['id']}  {title}"
    series = " (series)" if item.get("series") else ""
    return f"▭ {item['id']}  {title}{series}"


def target(answer: dict) -> str:
    return "\n".join([clean(answer["name"]), *map(_item_line, answer["items"])])


def summary(answer: dict) -> str:
    out = []
    for tid, held in answer["targets"].items():
        out += [tid, *(_item_line(i) for i in held["top"])]
    return "\n".join(out) or "nothing is pinned"


def plan(answer: dict) -> str:
    found = answer["plan"]
    head = "  ".join(f"{k}={found[k]}" for k in ("kind", "host", "cwd", "model", "group"))
    return f"{clean(head)}\n{clean(found['prompt'], lines=True)}"


def started(answer: dict) -> str:
    error = answer.get("group_error")
    note = f"\nStarted, but could not put it in the group: {error['text']}" if error else ""
    if answer.get("link_error"):
        note += f"\n{answer['link_error']['text']}"
    return f"started {answer['card']['ref']}{note}"


def written(answer: dict) -> str:
    return json.dumps(answer, ensure_ascii=False)
