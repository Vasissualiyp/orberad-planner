"""The Planner plugin of orberad."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

__version__ = "0.1.0"

PARTS = (
    "orberad_planner.sources.contrib",
    "orberad_planner.links.contrib",
    "orberad_planner.web.contrib",
    "orberad_planner.tools.contrib",
    "orberad_planner.cli.contrib",
)


def _part(name: str) -> Any | None:
    """The module, or None while that part (and nothing it imports) does not exist."""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name and (name == exc.name or name.startswith(exc.name + ".")):
            return None
        raise


class Contributor:
    id = "planner"
    owner = "planner"
    requires: tuple[str, ...] = ()
    optional = ("command-bridge",)

    def register(self, api: Any) -> None:
        from orberad.kernel.contrib import AssetBundle

        found = [module for module in map(_part, PARTS) if module is not None]
        if found:
            from .runtime import Runtime

            runtime = Runtime(api)
            for module in found:
                module.contribute(api, runtime)
        static = Path(__file__).parent / "static"
        css = tuple(
            n
            for n in ("css/planner.css", "css/calendar.css", "css/graph.css")
            if (static / n).is_file()
        )
        api.points.contribute(
            "core.assets",
            AssetBundle(owner="planner", directory=str(static), entries=("index.js",), css=css),
        )


contributor = Contributor()
