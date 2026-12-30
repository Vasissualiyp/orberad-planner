"""Agent chips: the short form of an agent shown beside an item."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .prompts import parse_ref_value
from .store import Links


def chip(card: Any, primary: bool) -> dict:
    return {
        "ref": card.ref,
        "sid": card.sid,
        "name": card.name or "",
        "state": card.state,
        "word": card.word,
        "primary": primary,
    }


def chips_for(rt: Any, fleet: Any, kind: str, ids: Sequence[str]) -> dict[str, list[dict]]:
    """id -> chips of the agents of the fleet on that item, primary ones first."""
    cards = {card.ref: card for card in fleet.cards}
    primary: dict[str, list[str]] = {}
    for card in fleet.cards:
        parsed = parse_ref_value(card.refs.get("planner", ""))
        if parsed and parsed[0] == kind:
            primary.setdefault(parsed[2], []).append(card.ref)
    linked: dict[str, list[tuple[str, bool]]] = {}
    for ref, rows in Links(rt).view()["agents"].items():
        for row in rows.get(kind, []):
            linked.setdefault(row["id"], []).append((ref, bool(row.get("primary"))))
    out = {}
    for item_id in ids:
        found = dict.fromkeys(primary.get(item_id, []), True)
        for ref, is_primary in linked.get(item_id, []):
            found[ref] = found.get(ref, False) or is_primary
        ordered = sorted(found.items(), key=lambda pair: not pair[1])
        out[item_id] = [chip(cards[ref], flag) for ref, flag in ordered if ref in cards]
    return out


def needs_you(fleet: Any, limit: int = 6) -> list[dict]:
    """Agents waiting for the person, in the fleet's order."""
    from agentctl_core.model.agent import ATTENTION_STATES

    waiting = [
        card
        for card in fleet.cards
        if card.main and not card.dismissed and card.state in ATTENTION_STATES
    ]
    return [chip(card, False) for card in waiting[:limit]]
