"""Which agents are linked to which items (store "links"). Ids only, never titles."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Any

from agentctl_core.kernel.clock import iso, parse

from .kinds import check_ref, kinds

BY = ("start", "web", "cli", "handoff", "message")
CAP_PER_KIND = 20
CAP_AGENTS = 400
_GONE_DAYS = 30


def _agents(data: dict) -> dict:
    return data.setdefault("agents", {})


def _forget(data: dict, ref: str) -> None:
    _agents(data).pop(ref, None)
    data.get("gone_at", {}).pop(ref, None)
    data.get("inherited", {}).pop(ref, None)


def _oldest_gone(data: dict) -> str | None:
    gone = data.get("gone_at", {})
    return min(gone, key=lambda ref: (gone[ref], ref)) if gone else None


def _check_agent(ref: Any) -> None:
    if not isinstance(ref, str) or "/" not in ref or not 2 < len(ref) <= 200:
        raise ValueError("not an agent reference")


class Links:
    def __init__(self, rt: Any) -> None:
        self.rt = rt
        self._store = rt.store("links")

    def view(self) -> dict:
        data = self._store.read()
        return {"rev": data["rev"], "agents": data.get("agents", {})}

    def of(self, ref: str) -> dict[str, list[dict]]:
        return self._store.read().get("agents", {}).get(ref, {})

    def apply(
        self,
        ref: str,
        *,
        add: Sequence[dict] = (),
        rm: Sequence[dict] = (),
        by: str,
        expect_rev: int | None = None,
        primary: dict | None = None,
        on_end: str | None = None,
    ) -> dict:
        _check_agent(ref)
        if by not in BY:
            raise ValueError("unknown origin of a link")
        if on_end not in (None, "comment", "none"):
            raise ValueError("on_end must be comment or none")
        add = [check_ref(item, self.rt) for item in add]
        rm = [check_ref(item, self.rt) for item in rm]
        if primary is not None:
            primary = check_ref(primary, self.rt)
            add = [*add, primary]
        table = kinds(self.rt)
        sources = {item["kind"]: table[item["kind"]].source_id() for item in add}
        changed = False

        def edit(data: dict) -> dict | None:
            nonlocal changed
            agents = _agents(data)
            rows = {kind: list(found) for kind, found in agents.get(ref, {}).items()}
            for item in rm:
                found = rows.get(item["kind"], [])
                hit = [r for r in found if r["id"] == item["id"]]
                if any(r.get("primary") for r in hit):
                    raise ValueError("the task the agent was started for stays linked")
                rows[item["kind"]] = [r for r in found if r not in hit]
            for item in add:
                self._add(rows, item, sources[item["kind"]], by)
            if primary is not None:
                self._make_primary(rows, primary, sources[primary["kind"]], on_end)
            rows = {kind: found for kind, found in rows.items() if found}
            if rows == agents.get(ref, {}):
                return None
            if rows and ref not in agents:
                self._make_room(data)
            if rows:
                agents[ref] = rows
            else:
                _forget(data, ref)
            changed = True
            return data

        data = self._store.update(edit, expect_rev=expect_rev)
        if changed:
            self.rt.changed("links", rev=data["rev"])
        links = data.get("agents", {}).get(ref, {})
        return {"rev": data["rev"], "links": {k: [r["id"] for r in v] for k, v in links.items()}}

    def _add(self, rows: dict, item: dict, src: str, by: str) -> None:
        found = rows.setdefault(item["kind"], [])
        if any(r["id"] == item["id"] and r["src"] == src for r in found):
            return
        if len(found) >= CAP_PER_KIND:
            raise ValueError(f"an agent holds at most {CAP_PER_KIND} {item['kind']}s")
        row = {"src": src, "id": item["id"], "at": iso(clock=self.rt.clock), "by": by}
        if item.get("series"):
            row["series"] = True
        found.append(row)

    @staticmethod
    def _make_primary(rows: dict, item: dict, src: str, on_end: str | None) -> None:
        for kind, found in rows.items():
            for index, row in enumerate(found):
                wanted = kind == item["kind"] and row["id"] == item["id"] and row["src"] == src
                if wanted:
                    new = {**row, "primary": True}
                    if on_end is not None:
                        new["on_end"] = on_end
                else:
                    new = {k: v for k, v in row.items() if k not in ("primary", "on_end")}
                found[index] = new

    @staticmethod
    def _make_room(data: dict) -> None:
        while len(_agents(data)) >= CAP_AGENTS:
            oldest = _oldest_gone(data)
            if oldest is None:
                raise ValueError(f"at most {CAP_AGENTS} agents can have links")
            _forget(data, oldest)

    def agents_of(self, kind: str, id: str) -> list[str]:
        """Agent refs linked to the item, those it is primary for first."""
        primary, other = [], []
        for ref, rows in self._store.read().get("agents", {}).items():
            for row in rows.get(kind, []):
                if row["id"] == id:
                    (primary if row.get("primary") else other).append(ref)
                    break
        return primary + other

    def inherit(self, src_ref: str, new_ref: str) -> bool:
        """A successor gets the links of its source, once; the end comment moves with them."""
        _check_agent(new_ref)
        changed = False

        def edit(data: dict) -> dict | None:
            nonlocal changed
            agents = _agents(data)
            done = data.setdefault("inherited", {})
            source = agents.get(src_ref)
            if not source or new_ref == src_ref or done.get(new_ref) == src_ref:
                return None
            rows = {kind: list(found) for kind, found in agents.get(new_ref, {}).items()}
            has_primary = any(r.get("primary") for found in rows.values() for r in found)
            for kind, found in source.items():
                mine = rows.setdefault(kind, [])
                for row in found:
                    if any(r["id"] == row["id"] and r["src"] == row["src"] for r in mine):
                        continue
                    if len(mine) >= CAP_PER_KIND:
                        break
                    new = {**row, "by": "handoff"}
                    if has_primary:
                        new.pop("primary", None)
                        new.pop("on_end", None)
                    mine.append(new)
            if new_ref not in agents:
                self._make_room(data)
            agents[new_ref] = {kind: found for kind, found in rows.items() if found}
            done[new_ref] = src_ref
            if not has_primary and src_ref in agents:
                for found in agents[src_ref].values():
                    for index, row in enumerate(found):
                        if row.get("primary"):
                            found[index] = {**row, "on_end": "none"}
            changed = True
            return data

        data = self._store.update(edit)
        if changed:
            self.rt.changed("links", rev=data["rev"])
        return changed

    def gc(self, live_refs: Collection[str], now: float) -> int:
        """Forget agents that have been absent for 30 days. Returns how many were dropped."""
        live = set(live_refs)
        dropped = 0

        def edit(data: dict) -> dict | None:
            nonlocal dropped
            agents = _agents(data)
            gone = data.setdefault("gone_at", {})
            before = dict(gone)
            for ref in list(agents):
                if ref in live:
                    gone.pop(ref, None)
                    continue
                since = gone.setdefault(ref, iso(now))
                if now - parse(since) > _GONE_DAYS * 86400:
                    _forget(data, ref)
                    dropped += 1
            while len(agents) > CAP_AGENTS and (oldest := _oldest_gone(data)):
                _forget(data, oldest)
                dropped += 1
            return data if dropped or gone != before else None

        self._store.update(edit)
        return dropped
