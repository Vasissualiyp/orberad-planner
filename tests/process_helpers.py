"""A person's command line, an agent's `orberad mcp` and waiting, for the tests with a real
server."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from typing import Any

from orberad.testing import web


def orberad(env: Mapping[str, str], *args: str) -> subprocess.CompletedProcess:
    """`orberad ...` as the person runs it, also when the tests themselves run inside an agent."""
    return subprocess.run(
        [sys.executable, "-P", "-c", web.PERSON, *args],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


class Mcp:
    """`orberad mcp` of one agent, talked to over its standard streams."""

    def __init__(self, env: Mapping[str, str], agent_key: str) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "-P", "-m", "orberad", "mcp"],
            env={**os.environ, **env, "ORBERAD_AGENT": agent_key},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.last = 0
        self.ask(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )

    def ask(self, method: str, params: dict | None = None) -> dict:
        self.last += 1
        line = {"jsonrpc": "2.0", "id": self.last, "method": method, "params": params or {}}
        self.process.stdin.write(json.dumps(line) + "\n")
        self.process.stdin.flush()
        answer = json.loads(self.process.stdout.readline())
        assert "result" in answer, answer
        return answer["result"]

    def call(self, tool: str, **arguments: Any) -> tuple[bool, dict]:
        """(is an error, the tool's answer)"""
        result = self.ask("tools/call", {"name": tool, "arguments": arguments})
        return result["isError"], json.loads(result["content"][0]["text"])

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(10)


def wait_for(check: Callable[[], Any], timeout: float = 40.0) -> Any:
    deadline = time.monotonic() + timeout
    while True:
        found = check()
        if found:
            return found
        assert time.monotonic() < deadline, "waited in vain"
        time.sleep(0.2)
