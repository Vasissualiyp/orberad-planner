"""The bridge source, over the stand-in and, where installed, the real bridge."""

import time

import pytest

from orberad_planner.sources.base import SourceError
from orberad_planner.sources.bridge import BridgeSource
from orberad_planner.testing.standin import Error, StandinClient


class Rt:
    def __init__(self, client):
        self.client = client

    def service(self, name, spec=""):
        assert (name, spec) == ("command-bridge.client", ">=1,<2")
        return self.client


class Recorder:
    """Keeps the options of every call."""

    Error = Error

    def __init__(self, error=None):
        self.error, self.seen = error, []

    def call(self, verb, params, **options):
        self.seen.append((verb, params, options))
        if self.error:
            raise self.error
        return {"ok": True}


def test_reads_are_cached_per_verb_and_fresh_bypasses():
    client = Recorder()
    source = BridgeSource(Rt(client))
    for kind, verb in (("tasks", "list"), ("tasks", "show"), ("calendar", "list")):
        source.call(kind, verb, {})
    source.call("calendar", "show", {})
    source.call("tasks", "list", {}, fresh=True)
    assert [(v, o["ttl"]) for v, _, o in client.seen] == [
        ("tasks.list", 60),
        ("tasks.show", 30),
        ("cal.list", 120),
        ("cal.show", 60),
        ("tasks.list", None),
    ]
    assert all(o["context_source"] == "planner" and "write" not in o for _, _, o in client.seen)
    assert client.seen[0][2]["stale_max"] == 86400


def test_writes_carry_the_flags():
    client = Recorder()
    BridgeSource(Rt(client)).call(
        "calendar", "edit", {"id": "e02"}, write=True, if_rev="r1", dry_run=True
    )
    assert client.seen == [
        (
            "cal.edit",
            {"id": "e02"},
            {"context_source": "planner", "write": True, "dry_run": True, "if_rev": "r1"},
        )
    ]


def test_errors_keep_their_kind_and_details():
    error = Error("lock", "changed elsewhere", current_rev="r4", retry_after=5)
    with pytest.raises(SourceError) as found:
        BridgeSource(Rt(Recorder(error))).call("tasks", "done", {}, write=True)
    assert (found.value.kind, found.value.message) == ("lock", "changed elsewhere")
    assert (found.value.current_rev, found.value.retry_after) == ("r4", 5)


def test_without_a_client_nothing_is_offered():
    source = BridgeSource(Rt(None))
    assert not source.available("tasks") and not source.supports("tasks", "list")
    assert source.cached("tasks", "list") == []
    source.invalidate()
    with pytest.raises(SourceError) as found:
        source.call("tasks", "list", {})
    assert found.value.kind == "not_configured"


def test_an_unconfigured_bridge_is_not_available():
    client = StandinClient(configured=False)
    assert not BridgeSource(Rt(client)).available("tasks")
    assert client.calls == []


def test_a_set_program_that_does_not_answer_still_counts():
    class Down(Recorder):
        def available(self, area=None):
            return False

        def status(self):
            return {"configured": True, "ok": False}

    source = BridgeSource(Rt(Down()))
    assert source.available("tasks") and not source.healthy("tasks")


def test_an_area_the_program_lacks_is_not_available():
    source = BridgeSource(Rt(StandinClient(areas=("tasks",))))
    assert source.available("tasks") and not source.available("calendar")


def test_both_areas_answer_and_refuse(bridge_kind):
    source = BridgeSource(Rt(bridge_kind.client))
    assert source.available("tasks") and source.available("calendar")
    assert source.supports("calendar", "sync") and source.supports("tasks", "comment")
    assert len(source.call("tasks", "list", {})["tasks"]) == 39
    assert source.call("tasks", "show", {"id": "t101"})["task"]["rev"] == "r1"
    with pytest.raises(SourceError) as missing:
        source.call("tasks", "show", {"id": "t999"})
    assert missing.value.kind == "not_found"
    done = source.call("tasks", "done", {"id": "t104", "done": True}, write=True, if_rev="r1")
    assert done["task"]["done"]
    with pytest.raises(SourceError) as locked:
        source.call("tasks", "done", {"id": "t104", "done": False}, write=True, if_rev="r1")
    assert locked.value.kind == "lock"
    assert [len(a["tasks"]) for a in source.cached("tasks", "list")] in ([], [39])


def test_a_stale_answer_is_passed_through(bridge_kind, monkeypatch):
    source = BridgeSource(Rt(bridge_kind.client))
    params = {"from": "2030-03-18", "to": "2030-03-19"}
    source.call("calendar", "list", params)
    wall, monotonic = time.time() + 1000, time.monotonic() + 1000  # past the ttl of the answer
    monkeypatch.setattr(time, "time", lambda: wall)
    monkeypatch.setattr(time, "monotonic", lambda: monotonic)
    bridge_kind.mode("cal.list", "fail:upstream")
    assert source.call("calendar", "list", params)["stale"]["error"] == "upstream"
    with pytest.raises(SourceError) as failed:
        source.call("calendar", "list", params, fresh=True)
    assert failed.value.kind == "upstream"
