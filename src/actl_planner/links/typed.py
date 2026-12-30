"""A person typed an item's token into a message: that hands the item to the receiver.

`agent.sent` names the tokens of the message as it was sent, which includes the data that other
resolvers appended (titles and texts written by anybody). So a token links only when core also
asked our resolver about it just before, which core does for the person's own words alone.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

from agentctl_core.kernel.errors import ActlError

from .store import Links

_WINDOW_S = 30.0
_KINDS = ("task", "event")


class Typed:
    def __init__(self) -> None:
        self._seen: deque[tuple[float, str, str]] = deque(maxlen=100)
        self._lock = threading.Lock()

    def note(self, kind: str, id: str) -> None:
        with self._lock:
            self._seen.append((time.monotonic(), kind, id))

    def take(self, kind: str, id: str) -> bool:
        """True once for each noting that is still fresh."""
        with self._lock:
            for entry in self._seen:
                if entry[1:] == (kind, id) and time.monotonic() - entry[0] <= _WINDOW_S:
                    self._seen.remove(entry)
                    return True
        return False


def link_message(rt: Any, typed: Typed, event: Any) -> None:
    """Handle `agent.sent`: only a message from the person's web session links anything."""
    data = event.data
    if data.get("from") or data.get("surface") != "web" or not data.get("device"):
        return
    for ref in data.get("refs") or ():
        kind, _, ident = str(ref).partition(":")
        ident = ident.rstrip(".:/-")
        if kind not in _KINDS or not typed.take(kind, ident):
            continue
        try:
            Links(rt).apply(event.scope, add=[{"kind": kind, "id": ident}], by="message")
        except (ActlError, ValueError) as error:
            rt.log.warning("could not link %s to %s: %s", ref, event.scope, error)
