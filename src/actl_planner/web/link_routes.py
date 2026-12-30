"""Starting agents, links, pins and token lookup. The functions without `req` also serve the
command line."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agentctl_core.kernel.errors import NotFound

from ..links import start as starting
from ..links.chips import chips_for
from ..links.kinds import check_ref, kinds, parse_ref
from ..links.pins import CAP_TOTAL, Pins, live_targets
from ..links.store import Links
from .common import ask, body, guard, rt

_REFS_MAX = 50


def plan_start(rt: Any, backend: Any, item: dict, overrides: dict) -> dict:
    fleet, registry = backend.fleet(), backend.groups()
    return {"plan": starting.plan(rt, item, overrides, fleet=fleet, registry=registry)}


def _resolved(rt: Any, by_kind: dict[str, list[str]]) -> dict[str, dict]:
    table = kinds(rt)
    return {
        kind: table[kind].resolve(list(dict.fromkeys(ids)))
        for kind, ids in by_kind.items()
        if kind in table
    }


def links(rt: Any, agents: Sequence[str] | None = None) -> dict:
    view = Links(rt).view()
    wanted = view["agents"] if not agents else {a: view["agents"].get(a, {}) for a in agents}
    by_kind: dict[str, list[str]] = {}
    for held in wanted.values():
        for kind, rows in held.items():
            by_kind.setdefault(kind, []).extend(r["id"] for r in rows)
    found = _resolved(rt, by_kind)

    def row(kind: str, held: dict) -> dict:
        info = found.get(kind, {}).get(held["id"], {})
        return {
            "id": held["id"],
            "primary": bool(held.get("primary")),
            "title": info.get("title", ""),
            "state": info.get("state", "unknown"),
        }

    return {
        "rev": view["rev"],
        "agents": {
            ref: {kind: [row(kind, r) for r in rows] for kind, rows in held.items()}
            for ref, held in wanted.items()
        },
    }


def item_target(rt: Any, backend: Any, target: str) -> dict:
    registry = backend.groups()
    if target not in live_targets(registry):
        raise NotFound("no such group or project")
    group = next((g for g in registry.groups if g.id == target), None)
    named = group or next(p for p in registry.projects if p.id == target)
    pins = Pins(rt)
    held = {kind: rows for kind, rows in pins.of(target).items() if kind in kinds(rt)}
    found = _resolved(rt, {kind: [r["id"] for r in rows] for kind, rows in held.items()})
    fleet = backend.fleet()
    items = []
    for kind, rows in held.items():
        agents = chips_for(rt, fleet, kind, [r["id"] for r in rows])
        for row in rows:
            info = found[kind].get(row["id"], {})
            item = {"kind": kind, "id": row["id"]}
            if row.get("series"):
                item["series"] = True
            item.update(
                title=info.get("title", ""),
                when=info.get("when"),
                state=info.get("state", "unknown"),
                agents=agents[row["id"]],
                by=row["by"],
                at=row["at"],
            )
            items.append(item)
    return {
        "target": target,
        "type": "group" if group else "project",
        "name": named.name,
        "items": items,
        "rev": pins.view()["rev"],
    }


def change_items(rt: Any, backend: Any, target: str, found: dict, *, by: str) -> dict:
    items = found.get("items")
    if not isinstance(items, list):
        raise ValueError("items: a list")
    return Pins(rt).apply(
        target,
        found.get("op"),
        items,
        registry=backend.groups(),
        by=by,
        to=found.get("to"),
        copy=found.get("copy") is True,
        expect_rev=found.get("expect_rev"),
    )


def change_links(rt: Any, found: dict, *, by: str) -> dict:
    add, rm = found.get("add") or [], found.get("rm") or []
    if not isinstance(add, list) or not isinstance(rm, list) or len(add) + len(rm) > _REFS_MAX:
        raise ValueError(f"add and rm: lists of at most {_REFS_MAX} items")
    return Links(rt).apply(
        found.get("agent"), add=add, rm=rm, by=by, expect_rev=found.get("expect_rev")
    )


def resolve(rt: Any, tokens: Sequence[str]) -> dict:
    if len(tokens) > _REFS_MAX:
        raise ValueError(f"at most {_REFS_MAX} references")
    refs = [(token, parse_ref(token, rt)) for token in tokens]
    by_kind: dict[str, list[str]] = {}
    for _, ref in refs:
        by_kind.setdefault(ref["kind"], []).append(ref["id"])
    found = _resolved(rt, by_kind)
    items = []
    for token, ref in refs:
        info = found[ref["kind"]].get(ref["id"], {})
        items.append(
            {
                "token": token,
                "kind": ref["kind"],
                "id": ref["id"],
                "title": info.get("title", ""),
                "when": info.get("when"),
                "state": info.get("state", "unknown"),
            }
        )
    return {"items": items}


@guard("tasks")
def post_start(req: Any) -> dict:
    found = body(req, ("item", "dry_run", *starting.OVERRIDES), ("item",))
    item = check_ref(found.pop("item"), rt())
    if found.pop("dry_run", False) is True:
        return plan_start(rt(), req.app.backend, item, found)
    return starting.start(rt(), item, found, req.actor)


@guard("tasks")
def get_links(req: Any) -> dict:
    agents = ask(req, "agents")
    wanted = [a for a in agents.split(",") if a] if agents else None
    if wanted and len(wanted) > _REFS_MAX:
        raise ValueError(f"at most {_REFS_MAX} agents")
    return links(rt(), wanted)


@guard("tasks")
def post_links(req: Any) -> dict:
    found = body(req, ("agent", "add", "rm", "expect_rev"), ("agent",))
    return change_links(rt(), found, by="web")


def summary(rt: Any, backend: Any) -> dict:
    """Every pinned item of every live group and project, with the agents on it."""
    found = Pins(rt).summary(backend.groups(), top=CAP_TOTAL)
    wanted: dict[str, list[str]] = {}
    for held in found["targets"].values():
        for row in held["top"]:
            wanted.setdefault(row["kind"], []).append(row["id"])
    fleet = backend.fleet()
    agents = {kind: chips_for(rt, fleet, kind, ids) for kind, ids in wanted.items()}
    for held in found["targets"].values():
        for row in held["top"]:
            row["agents"] = agents[row["kind"]][row["id"]]
    return found


@guard("tasks")
def get_items(req: Any) -> dict:
    return summary(rt(), req.app.backend)


@guard("tasks")
def get_item_target(req: Any) -> dict:
    return item_target(rt(), req.app.backend, req.params["target"])


@guard("tasks")
def post_item_target(req: Any) -> dict:
    found = body(req, ("op", "items", "to", "copy", "expect_rev"), ("op", "items"))
    return change_items(rt(), req.app.backend, req.params["target"], found, by="web")


@guard("tasks")
def get_resolve(req: Any) -> dict:
    refs = ask(req, "refs", default="")
    return resolve(rt(), [t for t in refs.split(",") if t])
