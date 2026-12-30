"""What `orberad mcp` and the node entry load: the source, the item kinds and the fleet tools."""

from __future__ import annotations

from typing import Any


class Node:
    id = "planner"
    owner = "planner"
    requires: tuple[str, ...] = ()
    optional = ("command-bridge",)

    def register(self, api: Any) -> None:
        from .links.contrib import define_kinds
        from .runtime import Runtime
        from .sources import contrib as sources
        from .tools import contrib as tools

        rt = Runtime(api)
        sources.contribute(api, rt)
        define_kinds(api, rt)
        tools.contribute(api, rt)


contributor = Node()
