"""The arguments of `orberad planner`, its errors and exit codes. `actions` does the work."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, TextIO

from ..sources.base import SourceError
from . import actions

_EXIT = {"not_found": 4, "lock": 5, "usage": 2, "upstream": 1, "unavailable": 1}


def _options(parser: argparse.ArgumentParser, *names: str, **kwargs: Any) -> None:
    for name in names:
        parser.add_argument(name, **kwargs)


class Command:
    def configure(self, parser: argparse.ArgumentParser) -> None:
        subs = parser.add_subparsers(dest="action", required=True)

        def add(name: str, help: str) -> argparse.ArgumentParser:
            return subs.add_parser(name, help=help)

        add("status", "which sources are connected")
        found = add("agenda", "events and due tasks of the next days")
        _options(found, "--from", dest="start")
        found.add_argument("--days", type=int)
        found = add("cal", "events between two times")
        _options(found, "--from", dest="start")
        _options(found, "--to", dest="end")
        found.add_argument("--cal", action="append", dest="cals")
        self._event(add("event", "ID | add | edit ID | delete ID"))
        add("sync", "ask the source to refresh the calendar")
        found = add("tasks", "the task list")
        _options(found, "--q", "--project", "--label")
        found.add_argument("--due", default="any")
        _options(found, "--done", "--linked", action="store_true")
        found.add_argument("--limit", type=int, default=300)
        self._task(add("task", "ID | add TITLE... | edit ID | done ID | comment ID TEXT..."))
        self._start(add("start", "start an agent from an item"))
        found = add("link", "link items to an agent")
        found.add_argument("agent")
        found.add_argument("tokens", nargs="+")
        found.add_argument("--rm", action="store_true")
        found = add("items", "what is pinned to groups and projects")
        found.add_argument("target", nargs="?")
        for name in ("pin", "unpin"):
            found = add(name, f"{name} items")
            found.add_argument("target")
            found.add_argument("tokens", nargs="+")
            found.add_argument("--series", action="store_true")
        found = add("move-items", "move pins from one place to another")
        _options(found, "target", "to")
        found.add_argument("tokens", nargs="+")
        _options(found, "--copy", "--series", action="store_true")

    @staticmethod
    def _event(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("words", nargs="+")
        _options(parser, "--title", "--start", "--end", "--cal", "--location", "--scope")
        _options(parser, "--all-day", "--dry-run", "--yes", action="store_true")

    @staticmethod
    def _task(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("words", nargs="+")
        _options(parser, "--title", "--project", "--due")
        parser.add_argument("--priority", type=int)
        parser.add_argument("--label", action="append", dest="labels")
        parser.add_argument("--comments", type=int, default=5)
        _options(parser, "--no-due", "--magic", "--dry-run", "--undo", action="store_true")

    @staticmethod
    def _start(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("token")
        parser.add_argument("-k", "--kind")
        parser.add_argument("-C", "--cwd")
        _options(parser, "--host", "--model", "--name", "--group", "--note")
        _options(parser, "--no-comment", "--dry-run", action="store_true")

    def run(self, args: argparse.Namespace, out: TextIO) -> int:
        try:
            answer, text = actions.run(args)
        except (actions.Usage, ValueError) as error:
            return _fail(args, str(error), "bad_request", 2)
        except SourceError as error:
            code = "stale" if error.kind == "lock" else error.kind
            message = error.message or error.kind
            return _fail(args, message, code, _EXIT.get(error.kind, 3))
        # core's own errors pass through: core words them and picks the exit status
        if args.json:
            print(json.dumps(answer, ensure_ascii=False), file=out)
        else:
            print(text(answer), file=out)
        return 0


def _fail(args: argparse.Namespace, message: str, code: str, status: int) -> int:
    if args.json:
        print(json.dumps({"error": message, "code": code}), file=sys.stderr)
    else:
        print(f"orberad planner: {message}", file=sys.stderr)
    return status


COMMAND = Command()
