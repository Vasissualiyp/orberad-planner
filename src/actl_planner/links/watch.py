"""The end-comment watcher: when a linked agent finishes, say so on its task.

It also forgets long-gone agents and sets aside the pins of vanished groups. Links pass on to a
successor only through a person's handoff (`handoff.py`), never because a record says so.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Any

from agentctl_core.kernel.contrib import Worker

from .pins import Pins
from .store import Links

_ANSWER_MAX = 1500
_ATTEMPTS = 3  # the first one and two retries
_RECONCILE_S = 3600
_EVERY_S = 20.0


def sendable(text: str) -> str:
    """Text written by an agent, after redaction, in a form the facade writes: it refuses the
    marker of a hidden secret, which there means "a person is about to overwrite one"."""
    return text.replace("\u2039redacted:", "(redacted:").replace("\u203a", ")")


def _baseline(card: Any) -> dict:
    """An agent seen for the first time: what it finished before now is not commented."""
    seen = card.state_since if card.state in ("done", "dead") else ""
    return {"state": card.state, "since": card.state_since, "commented": seen, "pending": 0}


def _primary_task(rows: dict) -> dict | None:
    for row in rows.get("task", []):
        if row.get("primary") and row.get("on_end") == "comment":
            return row
    return None


class EndWatcher:
    def __init__(self, rt: Any) -> None:
        self.rt = rt
        self._store = rt.store("watch")

    def _put(self, ref: str, entry: dict) -> None:
        def edit(data: dict) -> dict | None:
            agents = data.setdefault("agents", {})
            if agents.get(ref) == entry:
                return None
            agents[ref] = entry
            return data

        self._store.update(edit)

    def baseline(self, card: Any) -> None:
        self._put(card.ref, _baseline(card))

    def pass_once(self) -> dict:
        report: dict[str, list[str]] = {"commented": [], "skipped": [], "errors": []}
        backend = self.rt.backend()
        if backend is None:
            return report
        links = Links(self.rt)
        if links.view()["agents"]:
            self._agents(backend, links, report)
        self._reconcile(backend)
        return report

    def _agents(self, backend: Any, links: Links, report: dict) -> None:
        cards = backend.fleet(all=True).cards
        linked = links.view()["agents"]
        for card in cards:
            row = _primary_task(linked.get(card.ref, {}))
            if row is None:
                continue
            try:
                self._agent(backend, card, row, report)
            except Exception:
                self.rt.log.exception("could not follow agent %s", card.ref)
                report["errors"].append(card.ref)
        links.gc([card.ref for card in cards], self.rt.clock.now())
        self._prune(links.view()["agents"])

    def _prune(self, linked: dict) -> None:
        def edit(data: dict) -> dict | None:
            agents = data.get("agents", {})
            stale = [ref for ref in agents if ref not in linked]
            for ref in stale:
                del agents[ref]
            return data if stale else None

        self._store.update(edit)

    def _agent(self, backend: Any, card: Any, row: dict, report: dict) -> None:
        entry = self._store.read().get("agents", {}).get(card.ref)
        if entry is None:
            self._put(card.ref, _baseline(card))
            return
        entry = {**entry, "state": card.state, "since": card.state_since}
        if card.state == "working":
            entry.update(commented="", pending=0)
        finished = card.state == "done" and entry.get("commented") != card.state_since
        ended = card.state == "dead" and not entry.get("commented")
        if not (finished or ended) or row["src"] != self.rt.data.source_id("tasks"):
            self._put(card.ref, entry)
            return
        self._comment(backend, card, row["id"], entry, ended=ended, report=report)

    def _comment(
        self, backend: Any, card: Any, task: str, entry: dict, *, ended: bool, report: dict
    ) -> None:
        day = datetime.fromtimestamp(self.rt.clock.now(), UTC).date().isoformat()
        used = entry.get("n", 0) if entry.get("day") == day else 0
        before = entry.get("commented", "")
        entry.update(commented=card.state_since, day=day, n=used)
        if used >= self.rt.settings.get("agent_comments_per_day"):
            entry["pending"] = 0
            self._put(card.ref, entry)
            report["skipped"].append(card.ref)
            return
        # Claimed before it is sent: a crash in between loses a comment, never doubles one.
        self._put(card.ref, {**entry, "n": used + 1})
        try:
            self.rt.data.task_comment(task, self._text(backend, card, ended))
        except Exception as exc:
            failures = entry.get("pending", 0) + 1
            if failures >= _ATTEMPTS:
                self.rt.log.error("gave up commenting for agent %s: %s", card.ref, exc)
                self._put(card.ref, {**entry, "pending": 0})
            else:
                self._put(card.ref, {**entry, "commented": before, "pending": failures})
            report["errors"].append(card.ref)
            return
        self._put(card.ref, {**entry, "n": used + 1, "pending": 0})
        report["commented"].append(card.ref)

    def _text(self, backend: Any, card: Any, ended: bool) -> str:
        from ..data.text import clean_block, clean_line

        name = clean_line(card.name or card.sid, 80)
        if ended:
            return f"Agent {name} ended without a final answer."
        head = f"Agent {name} ({card.kind} on {card.host}) finished"
        output = backend.agent(card.ref).record.get("last_output") or ""
        answer = sendable(clean_block(output, _ANSWER_MAX)).strip()
        return f"{head}:\n{answer}" if answer else f"{head}."

    def _reconcile(self, backend: Any) -> None:
        now = self.rt.clock.now()
        if now - self._store.read().get("reconciled_at", 0) < _RECONCILE_S:
            return
        try:
            Pins(self.rt).reconcile(backend.groups(), now)
        except Exception as exc:
            self.rt.log.warning("could not tidy the pins: %s", exc)

        def edit(data: dict) -> dict:
            data["reconciled_at"] = now
            return data

        self._store.update(edit)


def worker(rt: Any) -> Worker:
    watcher = EndWatcher(rt)

    def run(stop: threading.Event) -> None:
        try:
            watcher.pass_once()
        except Exception:
            rt.log.exception("the planner watch pass failed")

    return Worker(id="planner.watch", run=run, every=_EVERY_S, when="always")
