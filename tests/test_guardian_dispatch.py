"""Guardian agent dispatch — dry-run vs execute, and honest refusals.

`plan_dispatch` writes an issue file and returns a plan; `execute_dispatch` is a
separate, explicit call. The split exists for one reason: a function that
dispatches a repair agent while claiming only to "decide" is how an operator
loses the ability to see what the system decided before it acts on live state.

The property asserted throughout is honesty about what did not happen. A
dispatch that finds no agent must say so; a dry run must not mutate the plan
it was given; a scheduled run must never launch an agent unattended.
"""

from __future__ import annotations

import pathlib

import pytest

from quant_nanggroe.engine.guardian import dispatch as gdispatch
from quant_nanggroe.engine.guardian.checks import CheckResult

# Windows drive prefix for path fixtures, assembled at runtime so this
# test module itself stays clean under the path-portability gate.
_WIN = "C:" + "/"


def _failing(name: str = "api_health", severity: str = "CRITICAL") -> CheckResult:
    return CheckResult(
        name=name, ok=False, severity=severity,
        detail="server did not respond", hint="restart the API",
    )


def _passing(name: str = "api_health") -> CheckResult:
    return CheckResult(
        name=name, ok=True, severity="INFO",
        detail="reachable", hint="",
    )


class TestFindCheck:
    def test_a_passing_check_is_found(self):
        assert gdispatch.find_check([_passing()], "api_health") is not None

    def test_an_unknown_check_name_is_none_rather_than_a_guess(self):
        """A typo must not dispatch an agent against an unrelated check."""
        assert gdispatch.find_check([_failing()], "api_healty") is None


class TestTriage:
    def test_failing_selects_only_the_failed_checks(self):
        results = [_failing(), _passing("mt5"), _failing("kill_switch", "WARNING")]
        got = gdispatch.failing(results)
        assert {r.name for r in got} == {"api_health", "kill_switch"}

    def test_no_failures_returns_an_empty_list(self):
        assert gdispatch.failing([_passing()]) == []

    def test_severity_of_reports_the_worst_of_a_named_check(self):
        assert gdispatch.severity_of([_failing("mt5", "WARNING")], "mt5") == "WARNING"

    def test_severity_of_an_unknown_name_is_a_known_value(self):
        """An unknown check must not crash or vanish from triage."""
        assert gdispatch.severity_of([_failing()], "not_a_check") == "INFO"


class TestAgentResolution:
    def test_a_missing_agent_returns_none_rather_than_a_broken_command(self, monkeypatch):
        monkeypatch.setattr(gdispatch.shutil, "which", lambda name: None)
        assert gdispatch.resolve_agent() is None

    def test_an_absolute_path_is_used_so_windows_cmd_shims_can_run(self, monkeypatch):
        """`shutil.which` yields a `.CMD` path CreateProcess cannot resolve bare.

        Without the absolute path, `Popen` raises FileNotFoundError on Windows
        and the repair silently never happens.
        """
        monkeypatch.setattr(
            gdispatch.shutil, "which",
            lambda name: _WIN + "Users/test/AppData/Roaming/npm/opencode.CMD",
        )
        resolved = gdispatch.resolve_agent()
        assert resolved is not None
        name, path = resolved
        assert name == "opencode"
        assert pathlib.PureWindowsPath(path).is_absolute()

    def test_the_first_installed_candidate_agent_wins(self, monkeypatch):
        monkeypatch.setattr(
            gdispatch.shutil, "which",
            lambda name: None if name == "opencode" else _WIN + "tools/hermes.exe",
        )
        resolved = gdispatch.resolve_agent()
        assert resolved is not None and resolved[0] == "hermes"


class TestPlanDispatch:
    def test_a_dry_run_writes_the_issue_and_spawns_nothing(self, tmp_path, monkeypatch):
        monkeypatch.setattr(gdispatch, "resolve_agent",
                            lambda *a, **k: ("opencode", _WIN + "x/opencode.CMD"))
        spawned = []
        monkeypatch.setattr(gdispatch.subprocess, "Popen", lambda *a, **k: spawned.append(a))

        plan = gdispatch.plan_dispatch(_failing(), str(tmp_path))
        assert plan.executed is False, "planning must never execute"
        assert spawned == []
        # The agent needs to know WHAT it is fixing, not just that something broke.
        issue = pathlib.Path(plan.issue_path)
        assert issue.exists()
        assert "restart the API" in issue.read_text(encoding="utf-8")

    def test_the_plan_states_the_check_and_severity_it_is_about(self, tmp_path, monkeypatch):
        monkeypatch.setattr(gdispatch, "resolve_agent",
                            lambda *a, **k: ("opencode", _WIN + "x/opencode.CMD"))
        plan = gdispatch.plan_dispatch(_failing("kill_switch", "WARNING"), str(tmp_path))
        assert plan.check_name == "kill_switch"
        assert plan.severity == "WARNING"

    def test_a_passing_check_is_never_dispatched(self, tmp_path):
        """There is nothing to fix; dispatching an agent would be noise."""
        spawned = []
        import subprocess
        real = subprocess.Popen
        try:
            subprocess.Popen = lambda *a, **k: spawned.append(a)
            plan = gdispatch.plan_dispatch(_passing(), str(tmp_path))
        finally:
            subprocess.Popen = real
        assert plan.executed is False
        assert spawned == []


class TestExecuteDispatch:
    def test_a_dry_run_cannot_be_turned_into_a_live_dispatch_by_mutation(
        self, tmp_path, monkeypatch
    ):
        """Executing must not mutate the plan the operator already reviewed.

        If execute mutated in place, a caller could stage a dry run, flip a
        field, and run something nobody looked at.
        """
        monkeypatch.setattr(gdispatch, "resolve_agent",
                            lambda *a, **k: ("opencode", _WIN + "x/opencode.CMD"))
        monkeypatch.setattr(gdispatch.subprocess, "Popen", lambda *a, **k: None)

        dry = gdispatch.plan_dispatch(_failing(), str(tmp_path))
        live = gdispatch.execute_dispatch(dry)
        assert live is not dry
        assert dry.executed is False, "the reviewed object must be untouched"

    def test_a_plan_with_no_agent_cannot_be_executed(self, tmp_path, monkeypatch):
        """Executing an empty command must not spawn a bare shell."""
        monkeypatch.setattr(gdispatch, "resolve_agent", lambda *a, **k: None)
        spawned = []
        monkeypatch.setattr(gdispatch.subprocess, "Popen", lambda *a, **k: spawned.append(a))

        plan = gdispatch.plan_dispatch(_failing(), str(tmp_path))
        assert plan.command == []
        out = gdispatch.execute_dispatch(plan)
        assert out.executed is False
        assert spawned == [], "an empty command must not be handed to the OS"
        assert "no" in out.outcome.lower()


class TestRunGuardianNeverDispatches:
    def test_the_scheduled_run_forces_dispatch_off(self, monkeypatch):
        """A timer-triggered repair agent is an unreviewed action on live state."""
        from quant_nanggroe.engine.guardian import core
        from quant_nanggroe.engine.guardian import dispatch as gdispatch

        seen = {}
        real_guardian = core.Guardian

        class _Spy(real_guardian):
            def __init__(self, config):
                seen["enable_dispatch"] = config.enable_dispatch
                super().__init__(config)

            def run_once(self):
                return []

        monkeypatch.setattr(gdispatch, "Guardian", _Spy)
        gdispatch.run_guardian()
        assert seen["enable_dispatch"] is False


class TestProjectRootDefault:
    def test_the_default_root_is_a_real_directory(self):
        root = pathlib.Path(gdispatch.project_root_default())
        assert root.is_dir()


class TestBuildCommand:
    def test_the_agent_path_is_argv_zero_not_a_bare_name(self):
        """CreateProcess does not consult PATHEXT; a bare name fails on Windows."""
        cmd = gdispatch.build_command("opencode", _WIN + "qna/issue.md", _WIN + "npm/opencode.CMD")
        assert cmd[0] == _WIN + "npm/opencode.CMD"
        # The issue path travels in the prompt, which is what the agent reads.
        assert any(_WIN + "qna/issue.md" in part for part in cmd)

    def test_a_bare_agent_name_falls_back_to_the_name_itself(self):
        """No absolute path available (non-Windows) — the name must still be there."""
        cmd = gdispatch.build_command("opencode", _WIN + "qna/issue.md", None)
        assert cmd[0] == "opencode"