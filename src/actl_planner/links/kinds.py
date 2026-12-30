"""Item kinds: what can be linked, pinned and started from (point planner.item_kinds)."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from agentctl_core.kernel.errors import PointError

from . import prompts

KIND_NAME = re.compile(r"[a-z][a-z0-9-]{0,15}")
ID_PATTERN = r"^[A-Za-z0-9_.-]{1,64}$"
_IDS_PER_LIST = 200  # the most a tasks list takes
_EVENT_LOOKUPS = 10


@dataclass(frozen=True)
class ItemKind:
    """One kind of item. `resolve` never raises; `prompt` is None when it cannot start an agent."""

    kind: str
    label: str
    token: str
    resolve: Callable[[Sequence[str]], dict[str, dict]]
    source_id: Callable[[], str]
    id_pattern: str = ID_PATTERN
    series: bool = False
    prompt: Callable[[str, str, dict | None], str] | None = None  # (id, note, item)
    aliases: tuple[str, ...] = ()


def check_kind(item: Any, owner: str) -> None:
    """Point validator."""
    if not KIND_NAME.fullmatch(item.kind):
        raise PointError(f"{owner}: not an item kind name: {item.kind!r}")
    if not (item.token.startswith("@") and item.token.endswith(":")):
        raise PointError(f"{owner}: a token looks like '@name:', not {item.token!r}")


def _unknown() -> dict:
    return {"title": "", "when": None, "state": "unknown"}


def _gone() -> dict:
    return {"title": "", "when": None, "state": "gone"}


def _valid(ids: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(i for i in ids if re.fullmatch(ID_PATTERN, i)))


def _row(
    title: str, when: str | None, state: str, url: str | None = None, end: str | None = None
) -> dict:
    row = {"title": title, "when": when, "state": state}
    if end:
        row["end"] = end
    if url:
        row["url"] = url
    return row


def _cached(rt: Any, source_kind: str, ids: list[str]) -> dict[str, dict]:
    found = rt.data.titles(source_kind, ids)
    return {
        i: _row(
            r.get("title", ""),
            r.get("when"),
            r.get("state") or "unknown",
            r.get("url"),
            r.get("end"),
        )
        for i, r in found.items()
        if i in ids
    }


def _task_state(rt: Any, task: dict) -> str:
    from ..data.when import due_at

    if task.get("done"):
        return "done"
    due = due_at(task.get("due"))
    return "overdue" if due is not None and due < rt.clock.now() else "ok"


def _event_state(rt: Any, event: dict) -> str:
    from ..data.when import is_date, parse

    end = event.get("end") or event.get("start") or ""
    at = parse(f"{end}T00:00:00+00:00" if is_date(end) else end)
    return "past" if at is not None and at <= rt.clock.now() else "ok"


def _resolve_tasks(rt: Any, ids: Sequence[str]) -> dict[str, dict]:
    wanted = _valid(ids)
    out = {i: _unknown() for i in wanted}
    try:
        out.update(_cached(rt, "tasks", wanted))
        missing = [i for i in wanted if out[i]["state"] == "unknown"][:_IDS_PER_LIST]
        if not missing:
            return out
        answer = rt.data.tasks_list(ids=missing, done=True, limit=_IDS_PER_LIST)
        found = {t["id"]: t for t in answer["tasks"]}
        complete = not (answer.get("truncated") or answer.get("stale"))
        for i in missing:
            if i in found:
                task = found[i]
                state = _task_state(rt, task)
                out[i] = _row(task.get("title", ""), task.get("due"), state, task.get("url"))
            elif complete:
                out[i] = _gone()
    except Exception as exc:
        rt.log.warning("could not look up tasks: %s", exc)
    return out


def _resolve_events(rt: Any, ids: Sequence[str]) -> dict[str, dict]:
    wanted = _valid(ids)
    out = {i: _unknown() for i in wanted}
    try:
        out.update(_cached(rt, "calendar", wanted))
        missing = [i for i in wanted if out[i]["state"] == "unknown"]
        for i in missing[:_EVENT_LOOKUPS]:
            try:
                event = rt.data.event_show(i)["event"]
            except Exception as exc:
                if getattr(exc, "kind", "") != "not_found":
                    raise  # the source is down: asking for the others is no use
                out[i] = _gone()
                continue
            state = _event_state(rt, event)
            out[i] = _row(
                event.get("title", ""),
                event.get("start"),
                state,
                event.get("url"),
                event.get("end"),
            )
    except Exception as exc:
        rt.log.warning("could not look up events: %s", exc)
    return out


def builtin_kinds(rt: Any) -> tuple[ItemKind, ItemKind]:
    """Tasks and events of the active sources."""
    task = ItemKind(
        kind="task",
        label="Task",
        token="@task:",  # noqa: S106 - a reference prefix, not a secret
        resolve=lambda ids: _resolve_tasks(rt, ids),
        source_id=lambda: rt.data.source_id("tasks") or "bridge",
        prompt=prompts.task_prompt,
        aliases=("@tasks:",),
    )
    event = ItemKind(
        kind="event",
        label="Event",
        token="@event:",  # noqa: S106
        resolve=lambda ids: _resolve_events(rt, ids),
        source_id=lambda: rt.data.source_id("calendar") or "bridge",
        series=True,
        prompt=prompts.event_prompt,
        aliases=("@cal:",),
    )
    return task, event


def kinds(rt: Any) -> dict[str, ItemKind]:
    return {item.kind: item for item in rt.items("planner.item_kinds")}


def _kind_of(table: dict[str, ItemKind], name: Any) -> ItemKind:
    found = table.get(name) if isinstance(name, str) else None
    if found is None:
        raise ValueError("unknown kind of item")
    return found


def check_ref(ref: Any, rt: Any) -> dict:
    """A JSON ItemRef, validated against the kinds."""
    if not isinstance(ref, dict) or set(ref) - {"kind", "id", "series"}:
        raise ValueError("not an item reference")
    kind = _kind_of(kinds(rt), ref.get("kind"))
    item_id = ref.get("id")
    if not isinstance(item_id, str) or not re.fullmatch(kind.id_pattern, item_id):
        raise ValueError("not an item id")
    series = ref.get("series", False)
    if not isinstance(series, bool):
        raise ValueError("series must be true or false")
    if series and not kind.series:
        raise ValueError(f"a {kind.kind} has no series")
    out = {"kind": kind.kind, "id": item_id}
    if series:
        out["series"] = True
    return out


def parse_ref(text: str, rt: Any, kind: str | None = None) -> dict:
    """A token, an alias of it, or a bare id of a known kind."""
    table = kinds(rt)
    text = str(text).strip()
    if text.startswith("@"):
        for item in table.values():
            for prefix in (item.token, *item.aliases):
                if not text.startswith(prefix):
                    continue
                if kind is not None and kind != item.kind:
                    raise ValueError(f"expected a {kind}, not {item.kind}")
                return check_ref({"kind": item.kind, "id": text[len(prefix) :]}, rt)
        raise ValueError("unknown token")
    if kind is None:
        raise ValueError("expected a token such as @task:<id>")
    return check_ref({"kind": kind, "id": text}, rt)
