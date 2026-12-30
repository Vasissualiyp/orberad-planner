"""Starting an agent from an item: the pre-filled choices, then the start and the link."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.clock import parse as parse_time
from agentctl_core.kernel.errors import ActlError

from .chips import chips_for
from .kinds import ItemKind, check_ref, kinds
from .pins import Pins, live_targets
from .prompts import ref_value
from .store import Links
from .watch import EndWatcher

LINK_FAILED = (
    "Started, but the link could not be saved: the agent cannot read the item. Attach it again."
)
OVERRIDES = ("kind", "host", "cwd", "model", "name", "group", "note", "on_end")
_AGENT_FIELDS = ("kind", "host", "cwd", "model")


def _overrides(given: dict) -> dict[str, str]:
    unknown = sorted(set(given) - set(OVERRIDES))
    if unknown:
        raise ValueError(f"unexpected field: {unknown[0]}")
    out = {}
    for key, value in given.items():
        if value is None or value == "":
            continue
        if not isinstance(value, str) or len(value) > 4000:
            raise ValueError(f"{key} must be a text")
        out[key] = value
    if out.get("on_end", "none") not in ("comment", "none"):
        raise ValueError("on_end must be comment or none")
    return out


def _startable(rt: Any, item: dict) -> tuple[dict, ItemKind]:
    item = check_ref(item, rt)
    kind = kinds(rt)[item["kind"]]
    if kind.prompt is None:
        raise ValueError("this item cannot start an agent")
    return item, kind


def _pinned_group(rt: Any, item: dict, registry: Any) -> str:
    """The one group the item is pinned to (a project counts as its group), or ""."""
    owners = Pins(rt).owners().get(f"{item['kind']}:{item['id']}", [])
    live = live_targets(registry)
    projects = {p.id: p.group for p in registry.projects}
    groups = {projects.get(t, t) for t in owners if t in live}
    groups = {g for g in groups if g in live}
    return groups.pop() if len(groups) == 1 else ""


def _latest_of(fleet: Any, group: str) -> Any | None:
    cards = [c for c in fleet.cards if c.main and c.group_id == group]
    return max(cards, key=lambda c: (parse_time(c.started_at), c.ref), default=None)


def _core_defaults(rt: Any, chosen: dict) -> dict:
    backend = rt.backend()
    if backend is None:
        return {}
    options = backend.start_options(host=chosen.get("host"), kind=chosen.get("kind"))
    return options.defaults


def _prefill(rt: Any, given: dict, latest: Any) -> tuple[dict[str, str], list[str]]:
    """kind, host, cwd and model, and which of them are guesses."""
    chosen: dict[str, str] = {k: given[k] for k in _AGENT_FIELDS if k in given}
    guessed = []
    preset = rt.settings.get("start_defaults") or {}
    core = None
    for field in _AGENT_FIELDS:
        if field in chosen:
            continue
        kind = chosen.get("kind")
        # a model only goes with the harness it belongs to
        value = getattr(latest, field) if latest is not None else None
        if value and (field != "model" or kind == latest.kind):
            chosen[field] = value
            guessed.append(field)
            continue
        value = preset.get(field)
        if value and not (field == "model" and preset.get("kind") not in (None, "", kind)):
            chosen[field] = value
            continue
        if field != "model":
            core = _core_defaults(rt, chosen) if core is None else core
            chosen[field] = str(core.get(field) or "")
    return {field: chosen.get(field, "") for field in _AGENT_FIELDS}, guessed


def _is_remote(rt: Any, host: str, fleet: Any) -> bool:
    if not host:
        return False
    local = {h.name for h in fleet.hosts if h.local}
    return host not in local


def _full_item(rt: Any, item: dict, info: dict) -> dict:
    if item["kind"] == "task":
        return rt.data.task_show(item["id"], comments=0)["task"]
    if item["kind"] == "event":
        return rt.data.event_show(item["id"])["event"]
    return {"title": info.get("title", "")}


def plan(rt: Any, item: dict, overrides: dict, *, fleet: Any, registry: Any) -> dict:
    """What a start would do. Nothing is changed."""
    item, kind = _startable(rt, item)
    given = _overrides(overrides)
    info = kind.resolve([item["id"]]).get(item["id"], {})
    group = given.get("group", "")
    pinned = "" if group else _pinned_group(rt, item, registry)
    group = group or pinned
    latest = _latest_of(fleet, group) if group else None
    chosen, guessed = _prefill(rt, given, latest)
    if pinned:
        guessed.append("group")
    note = given.get("note", "")
    full = _full_item(rt, item, info) if _is_remote(rt, chosen["host"], fleet) else None
    on_end = "none"
    if item["kind"] == "task":
        on_end = given.get("on_end") or rt.settings.get("on_end")
    working = chips_for(rt, fleet, item["kind"], [item["id"]])[item["id"]]
    return {
        "item": item,
        "title": info.get("title", ""),
        "prompt": kind.prompt(item["id"], note, full),
        **chosen,
        "name": given.get("name", ""),
        "group": group,
        "on_end": on_end,
        "guessed": guessed,
        "working": [c for c in working if c["state"] != "dead"],
    }


def _registry(rt: Any, backend: Any) -> Any:
    """The groups, or an empty registry where the program cannot tell them yet."""
    from agentctl_core.model.fleet import Registry

    try:
        return backend.groups()
    except (ActlError, NotImplementedError) as exc:
        rt.log.warning("could not read the groups: %s", exc)
        return Registry()


def _set_group(backend: Any, ref: str, group: str, actor: Any) -> dict | None:
    """Put the new agent in the group; the error to report when that fails."""
    try:
        backend.group_op("set", {"ids": [ref], "group": group}, actor, None)
    except (ActlError, NotImplementedError) as exc:
        return {"code": getattr(exc, "code", "unsupported"), "text": str(exc)}
    return None


def start(rt: Any, item: dict, overrides: dict, actor: Any) -> dict:
    """Start an agent for the item and link the two."""
    from agentctl_core.model.actions import StartSpec
    from agentctl_core.model.codec import to_dict

    backend = rt.backend()
    if backend is None:
        raise ValueError("agents cannot be started here")
    item, kind = _startable(rt, item)
    fleet = backend.fleet()
    what = plan(rt, item, overrides, fleet=fleet, registry=_registry(rt, backend))
    if not what["kind"]:
        raise ValueError("choose a harness")
    if not what["cwd"]:
        raise ValueError("choose a directory")
    card = backend.start(
        StartSpec(
            kind=what["kind"],
            cwd=what["cwd"],
            actor=actor,
            prompt=what["prompt"],
            host=what["host"] if _is_remote(rt, what["host"], fleet) else None,
            model=what["model"] or None,
            name=what["name"] or None,
            origin="planner",
            refs={"planner": ref_value(item["kind"], kind.source_id(), item["id"])},
        )
    )
    answer: dict[str, Any] = {"card": to_dict(card)}
    if what["group"] and (error := _set_group(backend, card.ref, what["group"], actor)):
        answer["group_error"] = error
    links = Links(rt)
    try:
        answer["link"] = links.apply(
            card.ref,
            add=[item],
            by="start",
            primary=item,
            on_end=what["on_end"] if item["kind"] == "task" else None,
        )
        EndWatcher(rt).baseline(card)
    except (ActlError, ValueError) as exc:
        # The agent runs, but without the link its tools read nothing: the person must know.
        # Failing now would invite a second start.
        rt.log.error("started %s but could not record its link: %s", card.ref, exc)
        answer["link"] = {"rev": links.view()["rev"], "links": {}}
        answer["link_error"] = {"code": getattr(exc, "code", "error"), "text": LINK_FAILED}
    return answer
