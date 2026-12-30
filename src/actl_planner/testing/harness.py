"""Boot the planner in this process, for tests."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from agentctl_core.kernel.boot import Booted, boot
from agentctl_core.kernel.config import Config
from agentctl_core.kernel.corepoints import CorePoints
from agentctl_core.kernel.paths import Paths
from agentctl_core.testing import require_home

from .. import contributor
from .standin import StandinBridge


class _Backend:
    id = "planner.test-backend"
    owner = "planner-test"
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()

    def __init__(self, backend: Any) -> None:
        self.backend = backend

    def register(self, api: Any) -> None:
        api.services.provide("core.backend", self.backend, version="1.0")


def boot_planner(
    *, config: Mapping | None = None, backend: Any = None, standin: bool = True
) -> Booted:
    """Needs ACTL_HOME set to a temporary directory."""
    require_home()
    paths = Paths.from_env()
    paths.ensure()
    if backend is None:
        from agentctl_core.web.fixture import FixtureBackend

        backend = FixtureBackend(seed=0)
    found: list[Any] = [CorePoints()]
    if standin:
        found.append(StandinBridge())
    found += [contributor, _Backend(backend)]
    return boot(found, paths=paths, config=Config(dict(config or {})), surface="cli")
