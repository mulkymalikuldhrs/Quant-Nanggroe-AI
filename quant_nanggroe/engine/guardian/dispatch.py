"""Operator-triggered dispatch of a coding agent at a guardian finding.

## Why this exists

`/api/system/doctor` can diagnose and can apply one registered repair. Neither
answers "can the system fix the rest of itself?" — which is the question an
operator actually has at 03:00 when the health check says something is wrong and
nobody is awake.

`engine/guardian/` already answers it: every check carries a `hint` written as
an agent instruction, `run_once()` writes each failure to a structured issue
`.md`, and `_dispatch` spawns `opencode` (falling back to `hermes chat -q`) on
that file. What was missing is any way to *ask* for it. The guardian is
CLI-only and had zero callers, so a fully-built self-healing subsystem sat
unreachable from the API.

This module is the seam. It is deliberately NOT `Guardian.run_once()` with
`enable_dispatch=True`: that constructor flag governs an unattended loop, where
auto-dispatch is the entire point. Here the caller is an authenticated HTTP
request, so the decision to spawn a process is made per call, is recorded, and
is default-dry-run.

## Why dispatch is not a repair

Two different verbs, deliberately kept apart:

* a **repair** changes the running system's state through registered, audited,
  idempotent code paths (`SAFE_FIXES`);
* a **dispatch** starts an external process that reads a file and writes source.

Only the first is safe to expose as "apply this". The second can do anything the
agent can do, which includes everything. So this module will tell an operator
exactly what it would run, require an explicit `execute=true` to run it at all,
and refuse entirely when no coding agent is on PATH — rather than reporting a
success that dispatched nothing.

`subprocess.Popen` is used with no shell, and the arguments are a fixed list
built here. A caller cannot inject a command: the only caller-supplied value is
a check NAME, which is resolved against the results of an actual guardian run
and is never concatenated into anything executable.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .checks import CheckResult, Severity
from .core import Guardian, GuardianConfig, _write_issue, detect_os

logger = logging.getLogger(__name__)


#: Coding agents tried in order. `opencode` first because it is the tool this
#: repo is developed with; `hermes` is the fallback that was already wired.
CANDIDATE_AGENTS = ("opencode", "hermes")


def resolve_agent() -> Optional[tuple[str, str]]:
    """(agent name, ABSOLUTE path) of the coding agent on PATH, or None.

    The absolute path is load-bearing on Windows. npm installs shims as
    `opencode.CMD`, and `Popen(["opencode", ...])` raises FileNotFoundError on a
    `.CMD` because CreateProcess does not consult PATHEXT — the subprocess
    module only resolves the extension when you hand it a shell or a full path.
    The symptom is a dispatch that always reports `dispatch-failed` on a machine
    where the agent is plainly installed and working.

    Reporting None honestly matters more than reporting a dispatch: an operator
    told "dispatched: opencode" who finds no process and no fix has been sent
    somewhere worse than being told plainly that nothing can be dispatched.
    """
    for name in CANDIDATE_AGENTS:
        path = shutil.which(name)
        if path:
            return name, path
    return None


def available_agent() -> Optional[str]:
    """Name of the coding agent on PATH, or None."""
    found = resolve_agent()
    return found[0] if found else None


def build_command(agent: str, issue_path: str, agent_path: Optional[str] = None) -> list[str]:
    """The exact argv for an agent. A list — never a shell string.

    The issue path is interpolated into the prompt text, which is the last
    argv element and is passed as an argument rather than evaluated, so a path
    containing a space or a quote cannot change what gets executed.

    `agent_path` is the absolute shim from `resolve_agent`. Passing the bare
    name here is what makes Windows dispatch fail — see that function.
    """
    instruction = (
        f"Fix the issue described in {issue_path}. "
        "Read it, root-cause the defect in the QNA codebase, patch the source, "
        "verify with a syntax check, and report what you changed in under five "
        "lines. Do not weaken any fail-closed guard to make a test pass."
    )
    exe = agent_path or agent
    if agent == "hermes":
        return [exe, "chat", "-q", instruction]
    return [exe, "-q", instruction]


@dataclass(frozen=True)
class DispatchPlan:
    """What would happen, and whether it has happened yet."""

    agent: Optional[str]
    command: list[str]
    issue_path: str
    check_name: str
    severity: str
    detail: str
    hint: str
    executed: bool
    outcome: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent": self.agent,
            "command": self.command,
            "issue_path": self.issue_path,
            "check_name": self.check_name,
            "severity": self.severity,
            "detail": self.detail,
            "hint": self.hint,
            "executed": self.executed,
            "outcome": self.outcome,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


def run_guardian(project_root: Optional[str] = None) -> tuple[Guardian, list[CheckResult]]:
    """One guardian pass, dispatch DISABLED.

    `enable_dispatch=False` is not a precaution about the checks — it is the
    whole point. A read-only HTTP GET must not be able to start a coding agent
    by being called twice.
    """
    config = GuardianConfig(project_root=project_root or "", enable_dispatch=False)
    guardian = Guardian(config)
    results = guardian.run_once()
    return guardian, results


def plan_dispatch(
    check: CheckResult,
    project_root: str,
    *,
    agent: Optional[str] = None,
) -> DispatchPlan:
    """Describe the dispatch for one failing check. Runs nothing."""
    found = resolve_agent() if agent is None else (agent, shutil.which(agent) or agent)
    issue_path = _write_issue(project_root, check)

    if found is None or found[1] is None:
        return DispatchPlan(
            agent=None,
            command=[],
            issue_path=issue_path,
            check_name=check.name,
            severity=check.severity,
            detail=check.detail,
            hint=check.hint,
            executed=False,
            outcome=(
                f"no-coding-agent-found({'/'.join(CANDIDATE_AGENTS)}). "
                "The issue file was written and can be dispatched manually."
            ),
        )

    chosen, chosen_path = found
    command = build_command(chosen, issue_path, chosen_path)
    return DispatchPlan(
        agent=chosen,
        command=command,
        issue_path=issue_path,
        check_name=check.name,
        severity=check.severity,
        detail=check.detail,
        hint=check.hint,
        executed=False,
        outcome=(
            f"planned: {chosen} (not executed — pass execute=true)"
        ),
    )


def execute_dispatch(plan: DispatchPlan) -> DispatchPlan:
    """Run the planned command. Detached: this must not block the API.

    Returns a NEW plan with `executed` set. The input is not mutated, so a
    caller cannot mistake a dry-run for a completed one by holding a reference.
    """
    if plan.agent is None or not plan.command:
        return plan

    os_name = detect_os()
    try:
        kwargs: dict[str, Any] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os_name == "windows":
            # DETACHED_PROCESS — the agent outlives the API process that
            # spawned it. Without this the child dies with the server and a
            # long-running fix is killed mid-patch.
            kwargs["creationflags"] = 0x00000008
        else:
            kwargs["start_new_session"] = True

        proc = subprocess.Popen(plan.command, **kwargs)
        return DispatchPlan(
            agent=plan.agent,
            command=plan.command,
            issue_path=plan.issue_path,
            check_name=plan.check_name,
            severity=plan.severity,
            detail=plan.detail,
            hint=plan.hint,
            executed=True,
            outcome=f"dispatched: pid={proc.pid} via {plan.agent}",
        )
    except Exception as exc:  # noqa: BLE001 — a failed dispatch must be reported
        logger.warning("guardian dispatch failed: %s", exc)
        return DispatchPlan(
            agent=plan.agent,
            command=plan.command,
            issue_path=plan.issue_path,
            check_name=plan.check_name,
            severity=plan.severity,
            detail=plan.detail,
            hint=plan.hint,
            executed=False,
            outcome=f"dispatch-failed: {type(exc).__name__}: {exc}",
        )


def find_check(results: list[CheckResult], name: str) -> Optional[CheckResult]:
    """Resolve a caller-supplied NAME against a real guardian run.

    The name is never used to build a path or a command; it selects a row from
    results this process just measured. An unknown name resolves to None rather
    than to a default, so a typo cannot dispatch against an arbitrary check.
    """
    for result in results:
        if result.name == name:
            return result
    return None


def project_root_default() -> str:
    """The repo worktree, derived the same way the guardian itself derives it."""
    return str(Path(__file__).resolve().parents[3])


def failing(results: list[CheckResult]) -> list[CheckResult]:
    """Only failing checks are dispatchable. A passing check has nothing to fix."""
    return [r for r in results if not r.ok]


def severity_of(results: list[CheckResult], name: str) -> str:
    check = find_check(results, name)
    return check.severity if check else Severity.INFO