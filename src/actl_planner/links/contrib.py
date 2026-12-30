"""What this part adds to the program."""

from __future__ import annotations

from typing import Any

from .handoff import inherit_on_handoff
from .kinds import ItemKind, builtin_kinds, check_kind
from .pins import Pins
from .refs import resolvers
from .typed import Typed, link_message
from .watch import worker


def define_kinds(api: Any, rt: Any) -> None:
    """The point and the two built-in kinds; all that the fleet tools need."""
    api.points.define(
        "planner.item_kinds",
        ItemKind,
        key="kind",
        validate=check_kind,
        doc="kinds of item that can be linked, pinned and started from",
    )
    for kind in builtin_kinds(rt):
        api.points.contribute("planner.item_kinds", kind)


def _tidy_pins(rt: Any) -> None:
    """Right after a merge or removal of a group, so that pins follow at once."""
    backend = rt.backend()
    if backend is not None:
        Pins(rt).reconcile(backend.groups(), rt.clock.now())


def contribute(api: Any, rt: Any) -> None:
    define_kinds(api, rt)
    typed = Typed()
    for resolver in resolvers(rt, typed):
        api.points.contribute("core.refs", resolver)
    api.points.contribute("core.workers", worker(rt))
    api.bus.subscribe("agent.sent", lambda event: link_message(rt, typed, event))
    api.bus.subscribe("agent.handoff", lambda event: inherit_on_handoff(rt, event))
    api.bus.subscribe("group.changed", lambda event: _tidy_pins(rt))
