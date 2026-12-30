import time

import pytest

from orberad_planner.testing.standin import Error, StandinClient


def test_modes(standin):
    standin.mode("tasks.list", "fail:upstream")
    with pytest.raises(Error) as failed:
        standin.call("tasks.list")
    assert failed.value.kind == "upstream"
    standin.mode("*", "slow:0.05")
    standin.mode("tasks.list", "ok")
    standin.call("tasks.list")
    start = time.monotonic()
    standin.call("cal.sync", write=True)
    assert time.monotonic() - start >= 0.05


def test_cache_stale_and_call_log(standin):
    params = {"id": "t101"}
    first = standin.call("tasks.show", params, ttl=60)
    assert standin.call("tasks.show", params, ttl=60) == first and len(standin.calls) == 1
    assert standin.calls[0] == {
        "verb": "tasks.show",
        "params": params,
        "write": False,
        "if_rev": None,
        "dry_run": False,
    }
    standin.mode("tasks.show", "fail:upstream")
    assert standin.call("tasks.show", params, ttl=1e-9)["stale"]["error"] == "upstream"
    with pytest.raises(Error):
        standin.call("tasks.show", params)  # no ttl, no cache
    assert [k for k, _ in standin.cached("tasks.show ")] == ['tasks.show {"id":"t101"}']


def test_hard_errors_are_not_covered_by_stale(standin):
    standin.call("tasks.list", ttl=1e-9)
    standin.mode("tasks.list", "fail:forbidden")
    with pytest.raises(Error):
        standin.call("tasks.list", ttl=1e-9)


def test_a_write_drops_the_area_and_a_dry_run_does_not(standin):
    standin.call("tasks.list", ttl=60)
    standin.call("cal.show", {"id": "e02"}, ttl=60)
    done = {"id": "t104", "done": True}
    standin.call("tasks.done", done, write=True, dry_run=True)
    assert len(standin.cached("tasks.")) == 1
    standin.call("tasks.done", done, write=True)
    assert standin.cached("tasks.") == [] and len(standin.cached("cal.")) == 1
    standin.invalidate()
    assert standin.cached("") == []


def test_what_is_not_offered(standin):
    with pytest.raises(Error) as wrong:
        standin.call("tasks.done", {})
    assert wrong.value.kind == "usage"
    with pytest.raises(Error) as unknown:
        standin.call("docs.list")
    assert unknown.value.kind == "unsupported" and standin.calls == []
    assert standin.supports("cal.sync") and not standin.supports("docs.list")
    off = StandinClient(configured=False)
    assert not off.available() and not off.status()["configured"]
    with pytest.raises(Error) as found:
        off.call("tasks.list")
    assert found.value.kind == "not_configured"
