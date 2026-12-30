"""A person hands an agent's work to a successor: the successor gets the source's links.

Core's `agent.handoff` event names who acted. An agent may hand off any agent through its fleet
tools and then talks to the successor, so the links pass on only when the handoff came from a
person's web session. The successor's record (`handoff_from`) is never proof by itself."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.errors import ActlError

from .store import Links


def by_a_person(data: dict) -> bool:
    return data.get("surface") == "web" and bool(data.get("device")) and not data.get("from")


def inherit_on_handoff(rt: Any, event: Any) -> bool:
    """Handle `agent.handoff`; True when links were passed on."""
    data = event.data
    source, successor = event.scope, data.get("to")
    if not by_a_person(data) or not isinstance(source, str) or not isinstance(successor, str):
        return False
    try:
        return Links(rt).inherit(source, successor)
    except (ActlError, ValueError) as error:
        rt.log.warning("could not pass the links of %s on to %s: %s", source, successor, error)
        return False
