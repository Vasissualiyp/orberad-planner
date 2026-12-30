import pytest
from agentctl_core.kernel import boot as kernel
from agentctl_core.kernel.config import Config
from agentctl_core.kernel.corepoints import CorePoints
from agentctl_core.kernel.errors import PointError
from agentctl_core.kernel.paths import Paths
from agentctl_core.kernel.store import JsonStore

from actl_planner import contributor, runtime
from actl_planner.sources import registry
from actl_planner.sources.base import SourceError, check_source
from actl_planner.testing.harness import boot_planner
from actl_planner.testing.standin import StandinBridge


class Fake:
    id = "direct"
    label = "Direct"
    kinds = ("tasks",)

    def available(self, kind):
        return True

    def supports(self, kind, verb):
        return verb in ("list", "show")

    def call(self, *args, **kwargs):
        raise SourceError("upstream")

    def cached(self, kind, verb):
        return []

    def invalidate(self, kind=None):
        pass


class Extender:
    id = "direct"
    owner = "direct"
    optional = ("planner",)

    def register(self, api):
        api.points.contribute("planner.sources", Fake())


def boot(config=None, standin=True):
    """The planner with one more source, "direct", for tasks."""
    stand_in = [StandinBridge()] if standin else []
    booted = kernel.boot(
        [CorePoints(), *stand_in, contributor, Extender()],
        paths=Paths.from_env(),
        config=Config(config or {}),
    )
    assert all(e.status == "ok" for e in booted.report), booted.report
    return runtime.current()


def named(**settings):
    return {"plugins": {"planner": settings}}


def test_the_first_available_source_of_a_kind_wins(fake_state):
    rt = boot()
    assert registry.active(rt, "tasks").id == "bridge"
    assert registry.active(rt, "calendar").id == "bridge"


def test_without_a_bridge_the_next_source_serves_its_kinds(fake_state):
    rt = boot(standin=False)
    assert registry.active(rt, "tasks").id == "direct"
    assert registry.active(rt, "calendar") is None
    status = registry.describe(rt)
    assert status["tasks"]["verbs"] == ["list", "show"] and status["tasks"]["ok"]
    assert status["calendar"] == {
        "id": None,
        "label": "",
        "configured": False,
        "ok": False,
        "verbs": [],
        "hint": "Connect your assistant to see your calendar (in config.toml, see the README).",
    }


def test_a_named_source_is_used_and_a_missing_one_is_none(fake_state):
    rt = boot(named(tasks_source="direct", calendar_source="nowhere"))
    assert registry.active(rt, "tasks").id == "direct"
    assert registry.active(rt, "calendar") is None
    assert registry.describe(rt)["calendar"]["configured"] is False


def test_status_of_the_bridge(booted, rt):
    status = registry.describe(rt)["calendar"]
    assert status["id"] == "bridge" and status["label"] == "Your assistant"
    assert status["verbs"] == ["list", "show", "add", "edit", "delete", "sync"]
    assert status["configured"] and status["ok"] and status["hint"] == ""


def test_not_configured(fake_state, monkeypatch):
    monkeypatch.setenv("ACTL_PLANNER_STANDIN", "off")
    boot_planner()
    status = registry.describe(runtime.current())["tasks"]
    assert not status["configured"] and status["verbs"] == []
    assert (
        status["hint"]
        == "Connect your assistant to see your tasks (in config.toml, see the README)."
    )


def test_the_point_refuses_a_broken_source():
    class Broken(Fake):
        kinds = ("mail",)

    check_source(Fake(), "x")
    with pytest.raises(PointError, match="valid kinds"):
        check_source(Broken(), "x")


def test_settings_fall_back_to_defaults_and_warn_once(fake_state, caplog):
    rt = boot(named(agenda_days=99, start_defaults={"kind": "fake"}, calendars={"a": {"x": 1}}))
    assert rt.settings.get("agenda_days") == 3 and rt.settings.get("agenda_days") == 3
    assert rt.settings.get("calendars") == {}
    assert rt.settings.get("start_defaults") == {"kind": "fake", "host": "", "cwd": "", "model": ""}
    assert rt.settings.get("week_start") == 1
    assert [r.message for r in caplog.records if "agenda_days" in r.getMessage()] != []
    assert sum("agenda_days" in r.getMessage() for r in caplog.records) <= 1


def test_agent_tools_come_from_the_config_file_only(booted, rt, fake_state):
    assert rt.agent_tools is False
    JsonStore(rt.paths.state_dir / "settings.json").write(
        {"items": {"planner": {"agent_tools": True}}}
    )
    boot_planner()
    assert runtime.current().agent_tools is False
    boot_planner(config=named(agent_tools=True))
    assert runtime.current().agent_tools is True
    boot_planner(config=named(agent_tools="yes"))
    assert runtime.current().agent_tools is False
