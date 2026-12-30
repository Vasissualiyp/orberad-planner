"""The command `actl planner`."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.contrib import CliCommand


def contribute(api: Any, rt: Any) -> None:
    api.points.contribute(
        "core.cli",
        CliCommand(
            name="planner",
            help="Agenda, calendar and tasks",
            target="actl_planner.cli.main:COMMAND",
            # an agent reads through the fleet tools, which give it only what it was given
            inside_agent="refuse",
        ),
    )
