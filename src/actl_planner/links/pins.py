"""Items pinned to groups and projects (store "pins"). Ids only, never titles."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agentctl_core.kernel.clock import iso, parse
from agentctl_core.kernel.errors import NotFound

from .kinds import check_ref, kinds

CAP_PER_KIND = 100
CAP_TOTAL = 3000
MAX_PER_CALL = 50
UNGROUPED = "__none"
_ORPHAN_DAYS = 14


def live_targets(registry: Any) -> set[str]:
    """Ids of the groups and projects that items can be pinned to."""
    groups = {g.id for g in registry.groups if not g.archived and g.id != UNGROUPED}
    projects = {p.id for p in registry.projects if p.group in groups or p.group == UNGROUPED}
    return groups | projects


def _merged_into(registry: Any, target: str) -> str | None:
    """Where a removed group went, following later merges; None when it was not merged."""
    seen = {target}
    found = registry.gone.get(target)
    while found in registry.gone and found not in seen:
        seen.add(found)
        found = registry.gone[found]
    return found


def _check_target(registry: Any, target: Any) -> None:
    if target == UNGROUPED:
        raise ValueError("Ungrouped is not a group")
    if not isinstance(target, str) or target not in live_targets(registry):
        raise NotFound("no such group or project")


def _copy(items: dict) -> dict:
    return {kind: list(rows) for kind, rows in items.items()}


def _count(data: dict) -> int:
    held = [*data["targets"].values(), *(o["items"] for o in data["orphans"].values())]
    return sum(len(rows) for items in held for rows in items.values())


def _shape(data: dict) -> dict:
    data.setdefault("targets", {})
    data.setdefault("orphans", {})
    return data


def _merge(into: dict, items: dict) -> None:
    for kind, rows in items.items():
        mine = into.setdefault(kind, [])
        have = {(r["src"], r["id"]) for r in mine}
        mine.extend(r for r in rows if (r["src"], r["id"]) not in have)


def _ids(items: dict) -> dict[str, list[str]]:
    return {kind: [r["id"] for r in rows] for kind, rows in items.items()}


class Pins:
    def __init__(self, rt: Any) -> None:
        self.rt = rt
        self._store = rt.store("pins")

    def _read(self) -> dict:
        return _shape(self._store.read())

    def view(self) -> dict:
        data = self._read()
        return {"rev": data["rev"], "targets": data["targets"]}

    def of(self, target: str) -> dict[str, list[dict]]:
        return self._read()["targets"].get(target, {})

    def apply(
        self,
        target: str,
        op: str,
        items: Sequence[dict],
        *,
        registry: Any,
        by: str,
        to: str | None = None,
        copy: bool = False,
        expect_rev: int | None = None,
    ) -> dict:
        if op not in ("add", "rm", "move"):
            raise ValueError("unknown operation")
        if not 1 <= len(items) <= MAX_PER_CALL:
            raise ValueError(f"give 1 to {MAX_PER_CALL} items")
        items = [check_ref(item, self.rt) for item in items]
        _check_target(registry, target)
        if op == "move":
            if to is None:
                raise ValueError("say where to move to")
            _check_target(registry, to)
            if to == target:
                raise ValueError("the items are there already")
        table = kinds(self.rt)
        sources = {item["kind"]: table[item["kind"]].source_id() for item in items}
        changed = False

        def edit(data: dict) -> dict | None:
            nonlocal changed
            data = _shape(data)
            before = {t: _copy(v) for t, v in data["targets"].items()}
            for tid in (target, to):
                if tid in data["orphans"]:  # it is live again
                    mine = data["targets"].setdefault(tid, {})
                    _merge(mine, data["orphans"].pop(tid)["items"])
            total = _count(data)
            mine = data["targets"].setdefault(target, {})
            if op == "add":
                for item in items:
                    self._add(mine, item, sources[item["kind"]], by)
            else:
                taken: dict = {}
                for item in items:
                    rows = mine.get(item["kind"], [])
                    hit = [r for r in rows if r["id"] == item["id"]]
                    taken.setdefault(item["kind"], []).extend(hit)
                    if not (op == "move" and copy):
                        mine[item["kind"]] = [r for r in rows if r not in hit]
                if op == "move":
                    other = data["targets"].setdefault(to, {})
                    _merge(other, taken)
                    self._check_caps(other)
            data["targets"] = {
                tid: {k: v for k, v in held.items() if v}
                for tid, held in data["targets"].items()
                if any(held.values())
            }
            grown = _count(data)
            if grown > total and grown > CAP_TOTAL:
                raise ValueError(f"at most {CAP_TOTAL} pins in all")
            if data["targets"] == before:
                return None
            changed = True
            return data

        data = _shape(self._store.update(edit, expect_rev=expect_rev))
        if changed:
            self.rt.changed("items", rev=data["rev"])
        answer = {
            "rev": data["rev"],
            "target": target,
            "items": _ids(data["targets"].get(target, {})),
            "changed": changed,
        }
        if op == "move":
            answer["to_items"] = _ids(data["targets"].get(to, {}))
        return answer

    def _add(self, mine: dict, item: dict, src: str, by: str) -> None:
        rows = mine.setdefault(item["kind"], [])
        if any(r["id"] == item["id"] and r["src"] == src for r in rows):
            return
        row = {"src": src, "id": item["id"], "at": iso(clock=self.rt.clock), "by": by}
        if item.get("series"):
            row["series"] = True
        rows.append(row)
        self._check_caps(mine)

    @staticmethod
    def _trim(held: dict) -> None:
        for kind, rows in held.items():
            held[kind] = rows[:CAP_PER_KIND]

    @staticmethod
    def _check_caps(held: dict) -> None:
        for kind, rows in held.items():
            if len(rows) > CAP_PER_KIND:
                raise ValueError(f"at most {CAP_PER_KIND} {kind}s can be pinned to one place")

    def owners(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for tid, held in self._read()["targets"].items():
            for kind, rows in held.items():
                for row in rows:
                    found = out.setdefault(f"{kind}:{row['id']}", [])
                    if tid not in found:
                        found.append(tid)
        return out

    def reconcile(self, registry: Any, now: float) -> bool:
        """Pins of a merged group move to where it went; pins of other vanished targets are set
        aside, come back when their target does, and are dropped after 14 days."""
        if registry.stale:
            return False
        live = live_targets(registry)
        changed = False

        def edit(data: dict) -> dict | None:
            nonlocal changed
            data = _shape(data)
            targets, orphans = data["targets"], data["orphans"]
            for held in (targets, orphans):
                for tid in list(held):
                    into = _merged_into(registry, tid)
                    if tid in live or into not in live:
                        continue
                    items = held.pop(tid)
                    moved = items["items"] if held is orphans else items
                    _merge(targets.setdefault(into, {}), moved)
                    self._trim(targets[into])
                    changed = True
            for tid in list(targets):
                if tid not in live:
                    old = orphans.get(tid, {}).get("items", {})
                    items = targets.pop(tid)
                    _merge(items, old)
                    orphans[tid] = {"since": iso(now), "items": items}
                    changed = True
            for tid in list(orphans):
                if tid in live:
                    _merge(targets.setdefault(tid, {}), orphans.pop(tid)["items"])
                    changed = True
                elif now - parse(orphans[tid]["since"]) > _ORPHAN_DAYS * 86400:
                    del orphans[tid]
                    changed = True
            return data if changed else None

        data = self._store.update(edit)
        if changed:
            self.rt.changed("items", rev=data["rev"])
        return changed

    def summary(self, registry: Any, *, top: int = 6) -> dict:
        data = self._read()
        live = live_targets(registry)
        table = kinds(self.rt)
        shown: dict[str, list[tuple[str, dict]]] = {}
        counts: dict[str, dict[str, int]] = {}
        index: dict[str, list[str]] = {}
        for tid, held in data["targets"].items():
            if tid not in live:
                continue
            every = [(kind, row) for kind, rows in held.items() if kind in table for row in rows]
            if not every:
                continue
            counts[tid] = {kind: len(rows) for kind, rows in held.items() if kind in table}
            for kind, row in every:
                index.setdefault(f"{kind}:{row['id']}", []).append(tid)
            every.sort(key=lambda pair: pair[1]["at"], reverse=True)  # newest pins first
            shown[tid] = every[:top]
        wanted: dict[str, list[str]] = {}
        for pairs in shown.values():
            for kind, row in pairs:
                wanted.setdefault(kind, []).append(row["id"])
        found = {kind: table[kind].resolve(list(dict.fromkeys(i))) for kind, i in wanted.items()}
        targets = {
            tid: {"n": counts[tid], "top": [_item_row(k, r, found[k]) for k, r in pairs]}
            for tid, pairs in shown.items()
        }
        return {"rev": data["rev"], "targets": targets, "index": index}


def _item_row(kind: str, row: dict, found: dict) -> dict:
    info = found.get(row["id"], {})
    out = {"kind": kind, "id": row["id"]}
    if row.get("series"):
        out["series"] = True
    out["title"] = info.get("title", "")
    out["when"] = info.get("when")
    out["state"] = info.get("state", "unknown")
    if info.get("end"):
        out["end"] = info["end"]
    return out
