"""The one object every part of the plugin reaches the program through."""

from __future__ import annotations

import logging
from typing import Any

from agentctl_core.kernel.types import Event

from .settings import Settings

_current: Runtime | None = None


def current() -> Runtime:
    """The Runtime of this process."""
    if _current is None:
        raise RuntimeError("planner is not booted")
    return _current


class Runtime:
    """One per boot; creating it also makes it current()."""

    def __init__(self, api: Any) -> None:
        global _current  # noqa: PLW0603 - one plugin instance per process
        self._api = api
        self.owner: str = api.owner
        self.log: logging.Logger = api.log
        self.clock = api.clock
        self.paths = api.paths
        self.settings = Settings(api.settings, api.log, files=self._from_files)
        self.booted: Any | None = None
        self._stores: dict[str, Any] = {}
        self._data: Any | None = None
        api.on_ready(self._ready)
        _current = self

    def _ready(self, booted: Any) -> None:
        self.booted = booted

    def _from_files(self, key: str) -> Any:
        """A setting as the config FILES say it; None before boot is over."""
        if self.booted is None:
            return None
        return self.booted.config.get(f"plugins.planner.{key}")

    @property
    def agent_tools(self) -> bool:
        """True only when the config file says `[plugins.planner] agent_tools = true`."""
        return self.settings.get("agent_tools") is True

    def store(self, name: str) -> Any:
        if name not in self._stores:
            self._stores[name] = self._api.store(name)
        return self._stores[name]

    def service(self, name: str, spec: str = "") -> Any | None:
        if self.booted is None:
            return None
        return self.booted.services.get(name, spec)

    def backend(self) -> Any | None:
        return self.service("core.backend", ">=1,<2")

    def items(self, point: str) -> tuple[Any, ...]:
        if self.booted is None or point not in self.booted.points.defined():
            return ()
        return self.booted.points.items(point)

    def changed(self, what: str, **data: Any) -> None:
        """Journal `planner.changed`; data holds ids and numbers only."""
        event = Event(
            name="planner.changed",
            scope="planner",
            origin="plugin:planner",
            data={"what": what, **data},
        )
        try:
            self._api.journal().append(event)
        except (OSError, ValueError) as error:
            # The change itself is done; losing the live update is not a failure of it.
            self.log.warning("could not record the change: %s", error)

    @property
    def data(self) -> Any:
        if self._data is None:
            from .data.facade import Data

            self._data = Data(self)
        return self._data
