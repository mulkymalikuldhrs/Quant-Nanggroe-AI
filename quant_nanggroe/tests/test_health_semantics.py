"""`/health` must not report `healthy` when trading is not permitted.

Two defects are covered here:

1. `status = "degraded" if kill_active else "healthy"` conflates "no loss
   breach right now" with "the system is fine". An ARMED system with no
   validated edge reports `healthy`, which is exactly backwards.

2. The `AUTO_EXPIRED` branch was a display-only mutation of a local variable.
   It never touched `KillSwitch.is_active()`, so `/health` and the enforcement
   path could disagree. It also read `ks` outside the branch that binds it, and
   a bare `except Exception: pass` hid the resulting `NameError` when
   `QNA_KILL_SWITCH_STATE_FILE` was unset.

These tests CALL the endpoint. An earlier version of this module asserted on
source text -- `assert 'kill_reason = "AUTO_EXPIRED"' not in src` -- which
cannot distinguish a removed guard from a renamed one, a relocated one, or one
moved into a helper. A test that reads the file proves something about the
file, not about the answer an operator gets. The observable contract is the
JSON payload, so that is what is asserted.

`/health` is invoked through its route endpoint rather than a TestClient
round-trip, following the precedent in tests/test_prop_rules.py: the app wires
execution backends at startup, so a full request would construct brokers. This
repo will not execute an order path to prove a point, and broker construction
sits too close to that line.
"""
import json
import pathlib

import pytest
from fastapi.responses import JSONResponse


class _HealthResult(dict):
    """The `/health` payload with its HTTP status code attached.

    The endpoint now answers 503 on any non-healthy status, so the tests need
    the status code alongside the body. A dict subclass keeps every existing
    `payload["key"]` assertion working unchanged while exposing `.status_code`.
    """

    status_code: int
REPO = pathlib.Path(__file__).resolve().parents[2]


def _health_payload() -> _HealthResult:
    """Invoke the real `/health` endpoint and return its JSON payload.

    The execution-backend status is a MODULE GLOBAL
    (`builder._execution_backend_status`) that `build_execution_manager()`
    overwrites on every call. Any earlier test that builds an execution manager
    in this process therefore decides what `/health` reports -- the first
    version of this module read that leaked value and failed only in
    full-suite order, with `backend='unavailable'` silently downgrading the
    status for a reason that had nothing to do with what it was testing.

    Pinned to "unknown" here: `unknown` is the honest reading of "no backend
    was built", and unlike `unavailable` it does not force `status` to
    `degraded`, so the permission branch stays measurable.
    """
    import asyncio

    from quant_nanggroe.api.app import create_app
    from quant_nanggroe.engine.execution import builder

    previous = builder._execution_backend_status
    builder._execution_backend_status = "unknown"
    try:
        app = create_app()
        for route in app.routes:
            if (
                getattr(route, "path", None) == "/health"
                and "GET" in (getattr(route, "methods", None) or set())
            ):
                result = asyncio.run(route.endpoint())
                if isinstance(result, JSONResponse):
                    payload = _HealthResult(json.loads(result.body))
                    payload.status_code = result.status_code
                    return payload
                # A healthy fund returns the payload dict directly (200 OK).
                payload = _HealthResult(result)
                payload.status_code = 200
                return payload
    finally:
        builder._execution_backend_status = previous
    raise AssertionError("/health route not found")


def test_committed_evidence_is_loaded_and_one_validated_name_is_admitted():
    """CORRECTION 2026-11-24 — G-101 withdrew momentum/momentum_breakout_strategy; see docs/GAPS.md.

    The evidence file now has an empty `strategies` map and a `withdrawn` block
    naming both strategies with reason `G-101: evidence file absent on C:; ids share
    one evidence blob; 'momentum' not registered; fresh WF produced 0 trades`.
    `load_permission()` returns `NO_STRATEGY_VALIDATED` with `allowed=False`,
    and every strategy is denied with `NO_STRATEGY_VALIDATED` (file-level reason
    preserved for empty map).

    The 2026-10-26 state this test asserted (admitting `momentum` with
    `OOS_VALIDATED`, PF 1.530 over 453 trades, v2 schema) is struck; it was
    correct then and is not correct now. The gate itself is unchanged: an
    unvalidated name is still denied, and the file-level reason is still never
    rewritten into a per-strategy one.
    """
    from quant_nanggroe.engine.risk.trading_permission import (
        load_permission,
        trading_permission,
    )

    perm = load_permission()
    assert perm.reason == "NO_STRATEGY_VALIDATED", (
        "the committed map must load; if this reports "
        f"{perm.reason!r} the evidence file changed and this test must be "
        "updated with a dated correction and its evidence"
    )
    assert perm.allowed is False
    denied = trading_permission("momentum")
    assert denied.allowed is False
    assert denied.reason == "NO_STRATEGY_VALIDATED"
    denied = trading_permission("ensemble")
    assert denied.allowed is False
    assert denied.reason == "NO_STRATEGY_VALIDATED"


def test_health_reports_permission_alongside_kill_switch(monkeypatch, tmp_path):
    """An armed-but-unvalidated system needs its own status, not `healthy`.

    The kill-switch state is pinned to an INACTIVE file for this call. The
    assertion is about the permission branch of the status ladder, so the
    kill-switch branch must not be able to produce the answer -- otherwise
    this test silently changes meaning depending on which tests ran first.
    An earlier version read the ambient state and failed only in full-suite
    order, where a prior test had left a halt on disk.

    CORRECTION 2026-11-24 — G-101 withdrew momentum/momentum_breakout_strategy; see docs/GAPS.md.
    The evidence file now has no admitted strategies. /health must report
    `trading_permitted: false`, `trading_permission_reason: "NO_STRATEGY_VALIDATED"`,
    and status `halted_no_validated_edge` with 503.
    """
    ks_file = tmp_path / "ks_state.json"
    ks_file.write_text(

        json.dumps({"status": "inactive", "current_level": "none", "reason": ""}),
        encoding="utf-8",
    )
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(ks_file))

    payload = _health_payload()

    assert "trading_permitted" in payload, (
        f"/health does not expose trading_permitted; keys were {sorted(payload)}"
    )
    assert "trading_permission_reason" in payload
    assert payload["trading_permitted"] is False, (
        "no strategy is admitted (G-101 withdrew all), so /health "
        f"must report trading_permitted=False (got {payload['trading_permitted']!r})"
    )
    assert payload["trading_permission_reason"] == "NO_STRATEGY_VALIDATED", (
        f"expected NO_STRATEGY_VALIDATED, got {payload['trading_permission_reason']!r}"
    )
    assert payload["kill_switch_active"] is False, (
        "this test isolates the permission branch; if the switch reads active "
        "the assertion below would be measuring the wrong rung of the ladder"
    )
    assert payload["status"] == "halted_no_validated_edge", (
        "with the switch inactive and no validated strategy admitted, the fund "
        f"is halted_no_validated_edge; got {payload['status']!r} "
        f"(backend={payload['execution_backend']!r})."
    )
    assert payload.status_code == 503, (
        "a halted fund answers 503, not 200 OK; got "
        f"{payload.status_code!r}"
    )


def test_health_does_not_report_an_expiry_it_invented(monkeypatch, tmp_path):
    """Expiry belongs to KillSwitch.reconcile(), not to the health reporter.

    Before the fix, `/health` computed `kill_reason = "AUTO_EXPIRED"` from a
    local variable and reported a switch as expired while
    `KillSwitch.is_active()` still returned True. The reporter disagreed with
    the enforcement path, and the disagreement was invisible.

    Driven through a real state file so the assertion is on the reported
    reason, not on the presence or absence of a string in the source.
    """
    state = {
        "status": "active",
        "current_level": "level_2",
        "reason": "AUTO_DAILY_LIMIT",
        "activated_at": "2026-10-01T00:00:00+00:00",
    }
    ks_file = tmp_path / "ks_state.json"
    ks_file.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(ks_file))

    payload = _health_payload()

    assert payload["kill_switch_active"] is True, (
        "a state file saying status=active must report the switch active; "
        f"got kill_switch_active={payload['kill_switch_active']!r}"
    )
    assert payload["kill_switch_reason"] == "AUTO_DAILY_LIMIT", (
        "/health reported a reason it did not read from the state file "
        f"({payload['kill_switch_reason']!r}). A reporter that re-derives "
        "expiry can disagree with KillSwitch.is_active(), which is the "
        "defect this test exists for."
    )
    assert payload["status"] == "degraded", (
        "an active switch must degrade the status regardless of anything "
        f"else; got {payload['status']!r}"
    )
    assert payload.status_code == 503, (
        "a degraded fund must answer 503, not 200 OK; got "
        f"{payload.status_code!r}"
    )


def test_health_fails_closed_on_an_unreadable_state_file(monkeypatch, tmp_path):
    """Unverifiable is not the same as safe.

    A malformed state file means the switch cannot be checked. Reporting
    `healthy` in that case would be the fail-open reading, and it is exactly
    the class of defect this module was written for.
    """
    ks_file = tmp_path / "ks_state.json"
    ks_file.write_text("{ this is not json", encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(ks_file))

    payload = _health_payload()

    assert payload["kill_switch_active"] is True, (
        "an unreadable state file must fail CLOSED. Reporting inactive would "
        "mean a corrupt file silently disables every kill-switch check."
    )
    assert payload["kill_switch_reason"] == "STATE_FILE_UNREADABLE", (
        "the refusal must say WHY it refused, or an operator cannot "
        f"distinguish a corrupt file from a clean one; got "
        f"{payload['kill_switch_reason']!r}"
    )
    assert payload["status"] == "degraded"
    assert payload.status_code == 503, (
        "a degraded fund must answer 503, not 200 OK; got "
        f"{payload.status_code!r}"
    )


def test_health_does_not_invent_an_expiry(monkeypatch, tmp_path):
    """`/health` must report what the state file says, not a local verdict.

    The original code computed `kill_reason = "AUTO_EXPIRED"` from a local
    variable inside `/health`, announcing an expiry the switch had never
    agreed to, while `KillSwitch.is_active()` kept its own answer. The
    reporter disagreed with enforcement and nothing detected it.

    Driven through a real state file, so the assertion is on what an operator
    is shown rather than on a string's presence in the source. A reporter that
    reads the file cannot announce an expiry the file does not contain.

    CORRECTION 2026-11-24 — G-101 withdrew momentum/momentum_breakout_strategy; see docs/GAPS.md.
    With no admitted strategies, the status is `halted_no_validated_edge` (503)
    regardless of kill switch state.
    """
    state = {
        "status": "expired",
        "current_level": "level_1",
        "reason": "AUTO_DAILY_LIMIT",
    }
    ks_file = tmp_path / "ks_state.json"
    ks_file.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(ks_file))

    payload = _health_payload()

    assert payload["kill_switch_reason"] != "AUTO_EXPIRED", (
        "/health computed AUTO_EXPIRED locally. Expiry is "
        "KillSwitch.reconcile()'s job; a reporter that re-derives it can "
        "disagree with is_active() and report trading as permitted while the "
        "switch still vetoes."
    )
    # `status="expired"` is not `status="active"`, and the endpoint reads the
    # file rather than re-deriving anything, so a non-active status is
    # correctly reported inactive. That is the right reading of the file and
    # is not the defect. The defect was announcing an expiry the file never
    # contained, which the assertion above covers and which is the half that
    # actually mattered: a reporter that disagrees with the enforcement path
    # is the risk, not the boolean itself.
    assert payload["kill_switch_active"] is False, (
        "the file does not say active, so the switch must not be reported "
        f"active; got {payload['kill_switch_active']!r}"
    )
    # With no admitted strategies (G-101), the fund is halted_no_validated_edge
    # even with an inactive kill switch, so status_code is 503, not 200.
    assert payload["status"] == "halted_no_validated_edge"
    assert payload.status_code == 503, (
        "the fund has no validated strategy (G-101 withdrew all), so it is "
        f"halted_no_validated_edge and answers 503; got {payload.status_code!r}"
    )


def test_health_reads_the_configured_state_file(monkeypatch, tmp_path):
    """`ks` must be read from the file the env var names, not a stale global.

    The original code read `ks` outside the branch that binds it, and a bare
    `except Exception: pass` swallowed the resulting `NameError` whenever
    `QNA_KILL_SWITCH_STATE_FILE` pointed somewhere the branch never entered --
    the endpoint answered from an exception handler and the failure was
    invisible.

    Note `create_app()` repopulates `QNA_KILL_SWITCH_STATE_FILE` with the
    repo's real path if it is unset, so "unset" is not a state this endpoint
    can be driven into -- the env var is set before the request is handled.
    What CAN be varied is which file it names, which is what this asserts: the
    reported state must come from the file, not from a stale reading of the
    repo's live halt.

    CORRECTION 2026-11-24 — G-101 withdrew momentum/momentum_breakout_strategy; see docs/GAPS.md.
    With no admitted strategies, the status is `halted_no_validated_edge` (503)
    regardless of kill switch state.
    """
    state = {
        "status": "inactive",
        "current_level": "level_0",
        "reason": "",
    }
    ks_file = tmp_path / "ks_state.json"
    ks_file.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(ks_file))

    payload = _health_payload()

    assert payload["kill_switch_active"] is False, (
        "the state file names an inactive switch, so /health must report it "
        f"inactive. It reported {payload['kill_switch_active']!r} -- the "
        "reporter is reading something other than the file the env var names."
    )
    assert "kill_switch_reason" in payload
    # With no admitted strategies (G-101), the fund is halted_no_validated_edge
    # even with an inactive kill switch, so status_code is 503, not 200.
    assert payload["status"] == "halted_no_validated_edge"
    assert payload.status_code == 503, (
        "the fund has no validated strategy (G-101 withdrew all), so it is "
        f"halted_no_validated_edge and answers 503; got {payload.status_code!r}"
    )
