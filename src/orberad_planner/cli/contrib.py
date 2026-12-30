"""The command `orberad planner`."""

from __future__ import annotations

from typing import Any

from orberad.kernel.contrib import CliCommand


def contribute(api: Any, rt: Any) -> None:
    api.points.contribute(
        "core.cli",
        CliCommand(
            name="planner",
            help="Agenda, calendar and tasks",
            target="orberad_planner.cli.main:COMMAND",
            # an agent reads through the fleet tools, which give it only what it was given
            inside_agent="refuse",
        ),
    )
