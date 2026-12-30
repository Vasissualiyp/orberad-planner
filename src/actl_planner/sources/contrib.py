"""The point `planner.sources`, the built-in source and the settings."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.contrib import SettingsSchema

from ..settings import SCHEMA
from .base import check_source
from .bridge import BridgeSource


def contribute(api: Any, rt: Any) -> None:
    api.points.define(
        "planner.sources",
        None,
        key="id",
        validate=check_source,
        doc="Where tasks and calendar events come from (actl_planner.sources.base.Source).",
    )
    api.points.contribute("planner.sources", BridgeSource(rt))
    api.points.contribute(
        "core.settings", SettingsSchema(owner="planner", scope="server", schema=SCHEMA)
    )
