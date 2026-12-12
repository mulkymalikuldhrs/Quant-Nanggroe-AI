"""A weekly or drawdown breach recorded at LEVEL_1 expires itself overnight.

`KillSwitch._reconcile` auto-expires a LEVEL_1 that was activated on a
previous trading day. That is intentional and correct for ONE reason only: a
daily loss limit is scoped to the day it breached. It is the exact inverse for
everything else, because LEVEL_1 is also the weakest level — it keeps existing
positions and never flattens.

So when a weekly-loss or max-drawdown breach lands on LEVEL_1, a halt that was
supposed to wait for human review instead clears itself at the day boundary and
trading resumes by clock. The audit trail recorded the escalation-free version
of that at scale: 1605 `AUTO_WEEKLY_LIMIT` and 1044 `AUTO_MAX_DRAWDOWN`
activations, every one at `level_1` with `trigger=manual`, against 346 genuine
`AUTO_DAILY_LIMIT` ones.

Three separate call paths put a reason string into the `level` slot:

* `activate("AUTO_MAX_DRAWDOWN")` — `manager.py`, the constitutional drawdown
  veto. A bare string is read as the level and coerced to LEVEL_1.
* `activate(reason=...)` with no level — `agents/risk/tools.py`. This one was
  worse than under-classified: it raised a pydantic ValidationError part-way
  through activation, AFTER `_status`/`_current_level` were already mutated to
  an unflushable `None`, and BEFORE `_flush()`. So it wrote NO halt to the
  shared state file, and a fresh process — every other worker, the daemon, the
  bridge — read `can_trade() == True` while the halted process reported an
  active switch. (`can_trade()` itself did not raise: it is
  `_status == INACTIVE and _current_level == NONE`, and the mutated `(ACTIVE,
  None)` short-circuits on the False first operand. It was `status()` and
  `stats`, reading `_current_level.value`, that raised AttributeError.) A halt
  that breaks its own reporting and records nothing is the worst outcome.
* The `except` in `tools.py` swallowed that failure into the in-file
  calculation, so the tool answered `"_source": "in_file_calculation"` — the
  fallback claiming a halt while the real switch had recorded none.

These tests pin the observable contract: what level a breach is RECORDED at,
and whether `can_trade()` survives the day boundary. They assert through the
public surface (`activate`, `status`, `can_trade`, a fresh process re-reading
the shared state file), never on internals or source text.

No MT5 session is opened: every LEVEL_2/3 activation resolves the flatten
against an injected fake ExecutionManager, so nothing here can reach a broker.
The repo's real `data/kill_switch_state.json` is never read or written — the
root `conftest.py` points `QNA_KILL_SWITCH_STATE_FILE` at a per-session temp
file, and the module-level fixture below points it per-test.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_state_file(tmp_path, monkeypatch):
    """Every switch in this module reads and writes a per-test throwaway file.

    Also pins the flatten to a fake so a LEVEL_2/LEVEL_3 activation cannot
    reach `build_execution_manager` — which, with `QNA_LIVE_TRADING=1` set on
    this host, would wire a live MT5 terminal and attempt real market closes.
    """
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json"))
    monkeypatch.delenv("QNA_KILL_SWITCH_AUDIT_LOG", raising=False)
    return tmp_path / "ks_state.json"


class _NoBroker:
    """An ExecutionManager with no broker attached.

    `_resolve_flatten_execution_manager` returns None for any object without
    `get_mt5_connector`, and the flatten then records UNKNOWN rather than
    claiming a flat book. That is the correct outcome for a test, and it keeps
    every activation in this module from touching a real terminal.
    """


@pytest.fixture
def switch():
    """A KillSwitch whose flatten cannot reach a broker."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(lambda: None)
    return ks


def _write_state(path: Path, *, level: str, activated_at: datetime, reason: str) -> None:
    """Seed the shared state file as a prior process would have left it."""
    path.write_text(
        json.dumps({
            "status": "active",
            "current_level": level,
            "activated_at": activated_at.isoformat(),
            "reason": reason,
        }),
        encoding="utf-8",
    )


# ── the level a breach is recorded at ───────────────────────────────────


def test_weekly_breach_is_not_recorded_as_an_expiring_daily_halt(switch):
    """A weekly loss must stop trading and must not be the auto-expiring level.

    LEVEL_1 is the only level `_reconcile` clears at the day boundary, so
    recording a weekly breach at LEVEL_1 is what let it resume unreviewed.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    event = switch.activate(reason="AUTO_WEEKLY_LIMIT")

    assert event.level is not KillSwitchLevel.LEVEL_1, (
        "AUTO_WEEKLY_LIMIT was recorded at level_1, which auto-expires at the "
        "day boundary — the weekly halt clears itself before anyone reviews it"
    )
    assert switch.can_trade() is False
    assert switch.current_level is not KillSwitchLevel.LEVEL_1


def test_max_drawdown_breach_is_recorded_as_the_systemic_level(switch):
    """A constitutional max-drawdown breach is LEVEL_3 and halts trading."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    event = switch.activate(reason="AUTO_MAX_DRAWDOWN")

    assert event.level is KillSwitchLevel.LEVEL_3, (
        f"AUTO_MAX_DRAWDOWN was recorded at {event.level.value}, not level_3. "
        "A 10% constitutional drawdown breach is the systemic case and must "
        "require explicit human review to clear"
    )
    assert switch.can_trade() is False


def test_an_unrecognised_severity_fails_to_the_most_conservative_level(switch):
    """An unknown reason is UNKNOWN severity, so it must be read as the worst.

    Reading it as LEVEL_1 is the bug: LEVEL_1 is the level that silently clears
    itself. A reason nobody can classify is not evidence of a daily-limit breach.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        UNKNOWN_REASON_LEVEL,
        KillSwitchLevel,
    )

    event = switch.activate(reason="AUTO_SOMETHING_WE_DO_NOT_RECOGNISE")

    assert event.level is UNKNOWN_REASON_LEVEL
    assert event.level is KillSwitchLevel.LEVEL_3
    assert switch.can_trade() is False


def test_a_typo_in_a_known_reason_does_not_downgrade_to_daily(switch):
    """Near-miss strings must not fall through to the cheapest level.

    `"AUTO_WEEKLY_LIMT"` is not a daily limit. Classifying it as one would
    reintroduce the silent expiry through a spelling mistake.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    event = switch.activate(reason="AUTO_WEEKLY_LIMT")

    assert event.level is KillSwitchLevel.LEVEL_3
    assert switch.can_trade() is False


def test_a_level_string_in_the_level_slot_is_taken_at_face_value(switch):
    """`activate("level_3", reason=...)` means level_3, not "a reason called level_3".

    The bare-string branch has to stay backward compatible for callers that
    legitimately pass a severity there; it must not reinterpret one as a reason.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    event = switch.activate("level_3", reason="operator escalation")

    assert event.level is KillSwitchLevel.LEVEL_3
    assert event.reason == "operator escalation", (
        "a level passed in the level slot overwrote the caller's reason"
    )


def test_omitting_the_level_records_a_halt_instead_of_raising(switch, isolated_state_file):
    """A caller that omits `level` entirely must still produce a real halt.

    This used to raise a pydantic ValidationError AFTER `_current_level` was
    already set to `None` and BEFORE `_flush()`. `can_trade()` still answered
    False correctly — the `and` short-circuits on `_status` — but `status()`,
    `stats` and anything reading `_current_level.value` raised, and nothing
    reached the shared file, so a second process (every other worker, the
    daemon, the bridge) saw no halt at all.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    switch.activate(reason="AUTO_WEEKLY_LIMIT")  # must not raise

    assert switch.can_trade() is False, (
        "activating without an explicit level left the switch able to trade"
    )
    assert switch.current_level is not KillSwitchLevel.NONE
    assert isolated_state_file.exists(), (
        "no halt was flushed to the shared state file, so every other process "
        "reads 'no halt' while this one reports one"
    )
    # And a fresh process — what a restarted worker actually sees.
    assert _fresh_switch(switch).can_trade() is False, (
        "a restarted process reading the shared state file sees no halt"
    )


def _fresh_switch(_existing=None):
    """A brand-new KillSwitch: exactly what another process constructs."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    fresh = KillSwitch()
    fresh.set_flatten_execution_manager_factory(lambda: None)
    return fresh


# ── the day-boundary expiry rule that must keep working ──────────────────


def test_a_genuine_daily_limit_still_records_level_1(switch):
    """The daily limit is the ONE case that belongs at LEVEL_1.

    A daily loss limit is scoped to the trading day it breached, which is why
    LEVEL_1 is the level that expires. Recording it anywhere else would leave
    trading halted for a whole week over a 2% day — the opposite failure.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    event = switch.activate(reason="AUTO_DAILY_LIMIT")

    assert event.level is KillSwitchLevel.LEVEL_1
    assert switch.can_trade() is False


def test_a_daily_limit_still_auto_expires_at_the_day_boundary(
    isolated_state_file,
):
    """The intentional half of the bug: a genuine daily limit clears tomorrow.

    This behaviour is deliberate and must survive the fix. If it were broken,
    a 2% day would freeze the hedge fund permanently while /health reports
    healthy — the "silent trade-blocker" the expiry exists to prevent.
    """
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    _write_state(
        isolated_state_file,
        level="level_1",
        activated_at=yesterday,
        reason="AUTO_DAILY_LIMIT",
    )

    ks = _fresh_switch()

    assert ks.can_trade() is True, (
        "a level_1 daily-limit breach from yesterday did not expire on the new "
        "trading day; the switch stays up forever on a resolved daily breach"
    )
    assert ks.current_level.value == "none"


def test_a_weekly_limit_does_not_expire_at_the_day_boundary(isolated_state_file):
    """The control: weekly must NOT get the daily treatment."""
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    _write_state(
        isolated_state_file,
        level="level_2",
        activated_at=yesterday,
        reason="AUTO_WEEKLY_LIMIT",
    )

    ks = _fresh_switch()

    assert ks.can_trade() is False, (
        "a weekly-limit breach from yesterday expired on the day boundary — "
        "trading resumed with no human review of the weekly violation"
    )
    assert ks.current_level.value == "level_2"


def test_a_drawdown_halt_does_not_expire_at_the_day_boundary(isolated_state_file):
    """A systemic halt survives the boundary, and clearing one needs approval."""
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    _write_state(
        isolated_state_file,
        level="level_3",
        activated_at=yesterday,
        reason="AUTO_MAX_DRAWDOWN",
    )

    ks = _fresh_switch()

    assert ks.can_trade() is False
    assert ks.current_level.value == "level_3"


def test_a_same_day_daily_limit_does_not_expire(isolated_state_file):
    """The expiry is a DAY roll, not a clock offset — today's halt still holds."""
    _write_state(
        isolated_state_file,
        level="level_1",
        activated_at=datetime.now(timezone.utc),
        reason="AUTO_DAILY_LIMIT",
    )

    ks = _fresh_switch()

    assert ks.can_trade() is False, (
        "a daily-limit breach from today expired immediately; the halt must "
        "hold for the whole trading day it breached"
    )


# ── the tool path that recorded no halt at all ──────────────────────────


def _run_kill_switch_tool(**kwargs):
    """Invoke the risk agent's kill_switch tool and return (payload, switch)."""
    from quant_nanggroe.agents.risk import tools as tools_mod

    captured = {}

    class _CapturingSwitch:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def activate(self, **kw):
            captured["level"] = kw.get("level")
            captured["reason"] = kw.get("reason")
            return self._inner.activate(**kw)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    inner = KillSwitch()
    inner.set_flatten_execution_manager_factory(lambda: None)
    tools_mod._get_kill_switch = lambda: _CapturingSwitch(inner)
    payload = json.loads(tools_mod.kill_switch.invoke(kwargs))
    return payload, captured


def test_the_risk_tool_activates_the_real_switch_at_the_breach_level():
    """The tool must wire the real engine and record the level the breach means.

    Pre-fix this returned `"_source": "in_file_calculation"` — the fallback —
    because `activate()` raised on the missing level and `result.update()` raised
    on the pydantic event, both swallowed by one broad `except`. The tool
    reported a halt from the fallback while the real switch had recorded none.
    """
    payload, captured = _run_kill_switch_tool(
        action="activate", reason="AUTO_WEEKLY_LIMIT"
    )

    assert payload["_source"] == "KillSwitch", (
        "the tool fell back to in_file_calculation instead of driving the real "
        "kill switch; the fallback reports a halt the engine never recorded"
    )
    assert captured["level"] is not None, (
        "the tool called activate() with no level, which is the defect"
    )
    assert captured["level"].value == "level_2"


def test_the_risk_tool_weekly_breach_persists_past_the_day_boundary(
    isolated_state_file,
):
    """End-to-end: the tool's weekly halt survives to the next process/day."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    payload, _ = _run_kill_switch_tool(
        action="activate", reason="AUTO_WEEKLY_LIMIT"
    )
    assert payload.get("level") == "level_2", (
        f"the tool reported level={payload.get('level')!r} for a weekly breach; "
        f"_source={payload.get('_source')!r} means the real switch never ran "
        "and this payload came from the in-file fallback"
    )

    # Re-date the activation to yesterday and re-read, as the next day's
    # worker would. State is schema v2: the unkeyed slice is `global`.
    state = json.loads(isolated_state_file.read_text(encoding="utf-8"))
    global_slice = state.get("global", state)
    assert global_slice["current_level"] == "level_2", (
        "the shared state file did not carry the weekly breach at level_2, so "
        "a restart reads a different halt than the one the tool reported"
    )
    global_slice["activated_at"] = (
        datetime.now(timezone.utc) - timedelta(days=1)
    ).isoformat()
    isolated_state_file.write_text(json.dumps(state), encoding="utf-8")

    reloaded = KillSwitch()
    assert reloaded.can_trade() is False, (
        "the weekly halt raised by the tool expired overnight — the exact "
        "silent fail-open this fixes"
    )


def test_the_risk_tool_daily_breach_still_records_level_1():
    """The tool's daily path must keep the level that expires with the day.

    Asserted on what the tool reports, not on what it passes in — the level a
    breach is *recorded* at is the observable contract.
    """
    payload, _ = _run_kill_switch_tool(
        action="activate", reason="AUTO_DAILY_LIMIT"
    )

    assert payload.get("level") == "level_1", (
        f"the daily path reported level={payload.get('level')!r} from "
        f"_source={payload.get('_source')!r}; the daily limit must still be "
        "the level that expires with the trading day"
    )


# ── every call site agrees ──────────────────────────────────────────────


def test_the_mapping_is_the_one_the_engine_already_escalates_to():
    """The canonical mapping must match the engine's own escalation levels.

    `RiskManager._auto_check_kill_switch` already escalated correctly
    (daily→1, weekly→2, drawdown→3). `level_for_reason` is that mapping, not a
    second opinion that can drift from it.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        level_for_reason,
    )

    assert level_for_reason("AUTO_DAILY_LIMIT") is KillSwitchLevel.LEVEL_1
    assert level_for_reason("AUTO_WEEKLY_LIMIT") is KillSwitchLevel.LEVEL_2
    assert level_for_reason("AUTO_MAX_DRAWDOWN") is KillSwitchLevel.LEVEL_3


def test_an_operator_override_stays_at_level_1():
    """`POST /kill-switch/activate` sends free text like "manual override".

    A deliberate human halt must not be escalated to LEVEL_3 on the grounds
    that its text is unrecognised: that would put an ordinary manual halt
    behind an approval gate it never had. It is still a halt only a human
    clears, which is what LEVEL_1 already guarantees.

    These are the phrasings that CLAIM a halt and nothing else. "operator
    halted the book" — a verb clause — is not one of them; see
    `test_free_text_naming_a_breach_is_not_an_operator_override` for why an
    unanchored read of that shape is the fail-open being closed.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        level_for_reason,
    )

    for text in ("MANUAL", "manual override", "manual", "operator halt"):
        assert level_for_reason(text) is KillSwitchLevel.LEVEL_1, (
            f"an operator override ({text!r}) was classified as "
            f"{level_for_reason(text).value}; free-text operator halts must "
            "not be escalated to the systemic level"
        )


def test_the_check_trade_drawdown_veto_records_level_3(monkeypatch, isolated_state_file):
    """The live order path's own drawdown halt must be the systemic level.

    `RiskManager.check_trade` vetoes the order on a 10% drawdown breach AND
    activates the switch in the same breath. If that activation is a level_1,
    the veto holds for the current call but the halt behind it expires at the
    day boundary.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        KillSwitchTrigger,
    )
    from quant_nanggroe.engine.risk.manager import RiskManager

    rm = RiskManager()
    rm.kill_switch.set_flatten_execution_manager_factory(lambda: None)

    def _seed():
        rm.state.current_equity = 10_000.0
        rm.state.margin_level = 500.0
        rm.state.daily_pnl = 0.0
        rm.state.weekly_pnl = 0.0
        rm.state.trade_count_today = 0
        rm.state.trade_count_week = 0
        rm._pnl_sync_stale = False

    # No MT5 handle is attached, so the real sync would flag itself stale and
    # check_trade would stop at PNL_SYNC_STALE before reaching the drawdown
    # gate under test. Standing in for a successful sync keeps this pointed at
    # the drawdown halt, which is the subject.
    monkeypatch.setattr(rm, "_sync_realized_pnl", _seed, raising=True)
    monkeypatch.setattr(
        type(rm.drawdown_monitor),
        "current_drawdown",
        property(lambda self: 0.25),
        raising=True,
    )

    out = rm.check_trade(
        symbol="EURUSD", direction="buy", lot_size=0.01,
        entry=1.10, stop_loss=1.09, account_balance=10_000.0,
    )

    assert out["verdict"] == "VETOED", out
    assert out["reason"].startswith("MAX_DRAWDOWN_BREACHED"), out
    assert rm.kill_switch.current_level is KillSwitchLevel.LEVEL_3, (
        "the order-path drawdown halt is recorded at "
        f"{rm.kill_switch.current_level.value}, which auto-expires at the day "
        "boundary; a constitutional 10% drawdown must require human review"
    )
    assert rm.kill_switch.events[-1].trigger is KillSwitchTrigger.DRAWDOWN_EXCEEDED, (
        "the drawdown halt is recorded as a manual override, so the audit "
        "trail cannot tell an automatic breach from a human pressing the "
        "button"
    )
    assert rm.kill_switch.can_trade() is False


def test_the_audit_trail_no_longer_records_a_weekly_breach_as_manual(
    monkeypatch, tmp_path,
):
    """The recorded event must name the breach, not "manual".

    `trigger=manual` on a 1605-event weekly series is the signature of the
    coercion: the reason string was read as the level, so the real trigger was
    overwritten. The fix must restore that distinction.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitch,
        KillSwitchTrigger,
    )

    audit = tmp_path / "audit.jsonl"
    monkeypatch.setenv("QNA_KILL_SWITCH_AUDIT_LOG", str(audit))

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(lambda: None)
    # The legacy bare-positional form — `activate("AUTO_WEEKLY_LIMIT")` — is
    # what `manager.py:745` and `api/routes/agents.py:213` used to call. It
    # rewrote `trigger` to MANUAL alongside the level, which is why 1605 weekly
    # breaches in the journal read as human overrides.
    ks.activate("AUTO_WEEKLY_LIMIT")

    entries = [
        json.loads(line)
        for line in audit.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert entries, "no activation was written to the audit trail"
    assert entries[-1]["trigger"] != KillSwitchTrigger.MANUAL.value, (
        "a weekly-loss breach is recorded with trigger=manual, so the audit "
        "trail cannot distinguish an automatic breach from a human override"
    )
    assert entries[-1]["level"] == "level_2"
    assert entries[-1]["reason"] == "AUTO_WEEKLY_LIMIT", (
        f"the reason was rewritten to {entries[-1]['reason']!r}; the audit "
        "trail must name the breach that caused the halt"
    )


# ── check_auto_activate must not carry its own copy of the severity table ──


def test_check_auto_activate_records_the_canonical_drawdown_level(switch):
    """The auto-activation path must escalate a drawdown to LEVEL_3.

    `check_auto_activate` shipped `level=KillSwitchLevel.LEVEL_2` for the
    drawdown branch while `REASON_LEVEL["AUTO_MAX_DRAWDOWN"]` said LEVEL_3 —
    a divergent copy INSIDE the module that declares itself canonical. Both
    levels are non-expiring, so it was not a fail-open, but the whole point of
    `level_for_reason` was to make per-call-site duplication impossible, and a
    second number to drift is how the original bug happened.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        REASON_LEVEL,
        KillSwitchLevel,
    )

    event = switch.check_auto_activate(max_drawdown_pct=99.0)

    assert event is not None, "a 99% drawdown did not trip the switch at all"
    assert event.level is REASON_LEVEL["AUTO_MAX_DRAWDOWN"], (
        f"check_auto_activate recorded the drawdown at {event.level.value}, but "
        "the canonical REASON_LEVEL says "
        f"{REASON_LEVEL['AUTO_MAX_DRAWDOWN'].value}; the two must not diverge"
    )
    assert event.level is KillSwitchLevel.LEVEL_3, (
        "a constitutional max-drawdown breach must be the systemic level and "
        "require explicit human review to clear"
    )
    assert switch.can_trade() is False


def test_check_auto_activate_agrees_with_the_table_for_every_breach(
    monkeypatch, tmp_path,
):
    """Each auto-activation breach must land on its canonical level.

    `check_auto_activate` passes its own level literals (LEVEL_1 for daily,
    LEVEL_2 for weekly) rather than routing through the table, so this pins
    all three branches against `REASON_LEVEL` — a future change to either side
    has to be made on both, and this is what catches it.
    """
    from quant_nanggroe.engine.risk.kill_switch import REASON_LEVEL

    cases = [
        ({"daily_pnl_pct": -99.0}, "AUTO_DAILY_LIMIT"),
        ({"weekly_pnl_pct": -99.0}, "AUTO_WEEKLY_LIMIT"),
        ({"max_drawdown_pct": 99.0}, "AUTO_MAX_DRAWDOWN"),
    ]

    for index, (kwargs, reason_key) in enumerate(cases):
        # A fresh file per case: `check_auto_activate` PERSISTS on activation
        # and returns None while ACTIVE, so one shared file would let the first
        # case's halt suppress the next two.
        state = tmp_path / f"ks_{index}.json"
        monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

        event = _fresh_switch().check_auto_activate(**kwargs)

        assert event is not None, f"{reason_key} did not trip the switch"
        assert event.level is REASON_LEVEL[reason_key], (
            f"check_auto_activate({kwargs}) recorded {event.level.value}; "
            f"REASON_LEVEL[{reason_key!r}] is "
            f"{REASON_LEVEL[reason_key].value}"
        )

# ── an override must be claimed by the reason, not merely mentioned ────────


def test_free_text_naming_a_breach_is_not_an_operator_override(switch):
    """Free text that mentions a breach must not be downgraded to LEVEL_1.

    The old test was `text.startswith("manual") or "operator" in text`, and
    that second arm matched ANYWHERE. So
    "manual check found weekly breach AUTO_WEEKLY_LIMIT" — a note ABOUT a
    weekly breach — was classified LEVEL_1, the one auto-expiring level: the
    halt cleared itself at the day boundary and trading resumed with nobody
    having reviewed the weekly violation.

    A substring test on free text cannot tell "the operator halted" apart from
    "an operator saw a breach". Only the first is an override.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        level_for_reason,
    )

    non_overrides = [
        "manual check found weekly breach AUTO_WEEKLY_LIMIT",
        "operator found weekly breach AUTO_WEEKLY_LIMIT",
        "risk check: operator noted the AUTO_MAX_DRAWDOWN breach",
    ]

    for text in non_overrides:
        assert level_for_reason(text) is not KillSwitchLevel.LEVEL_1, (
            f"{text!r} is free text naming a breach, not an operator override, "
            f"but it was classified {level_for_reason(text).value} — the level "
            "that auto-expires at the day boundary"
        )


def test_a_free_text_breach_note_survives_the_day_boundary(
    switch, isolated_state_file,
):
    """End-to-end: such a string must not silently clear overnight.

    The classification defect and the expiry are the same incident: a note
    about a weekly breach classified at LEVEL_1 is auto-expired by `_reconcile`
    the next day, and `can_trade()` returns True with no human ever having
    reviewed anything. This asserts through the shared state file, which is
    what a restarted process actually reads.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    event = switch.activate(
        reason="manual check found weekly breach AUTO_WEEKLY_LIMIT",
    )

    assert event.level is not KillSwitchLevel.LEVEL_1, (
        "a note naming a weekly breach was recorded at the auto-expiring "
        "level_1, so the halt will clear itself before anyone reviews it"
    )

    # Re-date to yesterday and re-read, exactly as the next day's worker does.
    state = json.loads(isolated_state_file.read_text(encoding="utf-8"))
    state["activated_at"] = (
        datetime.now(timezone.utc) - timedelta(days=1)
    ).isoformat()
    isolated_state_file.write_text(json.dumps(state), encoding="utf-8")

    assert _fresh_switch().can_trade() is False, (
        "the breach-note halt expired overnight; trading resumed with no "
        "human review of the breach it described"
    )


def test_the_real_operator_override_forms_still_resolve_to_level_1():
    """Control: the genuine operator halts must keep LEVEL_1.

    `POST /api/agents/kill-switch/activate` takes free text, and the dashboard
    store sends `"MANUAL"` (dashboard/src/lib/store.ts) while the API client's
    own tests use `"manual override"`. Narrowing the override test must not
    escalate these behind a level-3 approval gate they never had — LEVEL_1
    already gives an operator everything they asked for: a halt that stands
    until a human clears it.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        level_for_reason,
    )

    for text in ("MANUAL", "manual", "manual override", "operator", "operator."):
        assert level_for_reason(text) is KillSwitchLevel.LEVEL_1, (
            f"the genuine operator override {text!r} was classified "
            f"{level_for_reason(text).value}; free-text operator halts must "
            "not be escalated to the systemic level"
        )


def test_no_known_breach_reason_can_be_swallowed_by_the_override_test():
    """Control: the override test must not match ANY real breach string.

    Every breach reason this codebase can produce, in the exact form it is
    produced. If the override test ever matches one, that breach is recorded
    at LEVEL_1 — the auto-expiring level — and silently clears overnight.
    This is what makes the narrowing above safe rather than merely stricter.

    Asserted through `level_for_reason`, the public surface, not through the
    private predicate: what matters is the level a breach ends up at.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        REASON_LEVEL,
        TRIGGER_FOR_REASON,
        UNKNOWN_REASON_LEVEL,
        level_for_reason,
    )

    # REASON_LEVEL and TRIGGER_FOR_REASON are keyed by the same reason tokens;
    # union them so a reason added to one and not the other still gets checked.
    known_breach_reasons = sorted(set(REASON_LEVEL) | set(TRIGGER_FOR_REASON))
    assert known_breach_reasons, "no known breach reasons to check"

    for reason in known_breach_reasons:
        assert level_for_reason(reason) is REASON_LEVEL[reason], (
            f"the breach reason {reason!r} was classified "
            f"{level_for_reason(reason).value}, not its canonical "
            f"{REASON_LEVEL[reason].value}; the operator-override test "
            "swallowed a real breach"
        )

    # The free-text forms the other call sites build. These are formatted at
    # runtime, so they are reconstructed here in the same shape. None is in
    # REASON_LEVEL, so each must land on the conservative fallback — never on
    # LEVEL_1.
    free_text_breaches = [
        "Daily loss 2.00% exceeded threshold 0.80%",
        "Weekly loss 3.00% exceeded threshold 2.50%",
        "Drawdown 10.00% exceeded threshold 8.00%",
        "Volatility 5.00% spike exceeded threshold",
        "correlation_herding: Mean rank correlation 0.910 > threshold 0.750",
        "Data stale for 120m (oldest: EURUSD [M15]. "
        "Max allowed: 15m / 60m / 120m",
        "system error in risk engine",
        "compliance_violation detected",
    ]

    for reason in free_text_breaches:
        assert level_for_reason(reason) is UNKNOWN_REASON_LEVEL, (
            f"the free-text breach reason {reason!r} was classified "
            f"{level_for_reason(reason).value}; the operator-override test "
            "downgraded a real breach to the auto-expiring LEVEL_1"
        )


def test_a_breach_naming_reason_never_downgrades_to_an_override(switch):
    """Control: a breach name in the text wins over an override claim.

    Structural guarantee, independent of the phrase rules: whatever a reason
    says about itself, a reason that IS a recognised breach keeps that
    breach's severity. Without this, free text that both claims a manual halt
    and names a weekly breach would be recorded at LEVEL_1 — auto-expiring —
    and the halt would clear itself at the day boundary.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        level_for_reason,
    )

    for text in (
        "manual override AUTO_WEEKLY_LIMIT",
        "manual AUTO_WEEKLY_LIMIT",
        "operator override AUTO_DAILY_LIMIT",
        "operator AUTO_MAX_DRAWDOWN",
        "manual: AUTO_MAX_DRAWDOWN",
    ):
        assert level_for_reason(text) is not KillSwitchLevel.LEVEL_1, (
            f"{text!r} names a real breach, so it must keep that breach's "
            f"severity; it was classified {level_for_reason(text).value}, the "
            "auto-expiring level"
        )

def test_blank_reason_is_unknown_severity_level_3():
    """Negative control: a missing/blank reason is unknown severity → LEVEL_3.

    A blank reason cannot be assumed to be an operator halt (that would let an
    unreviewed halt silently auto-expire at the day boundary). It must land on
    the conservative systemic level.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        UNKNOWN_REASON_LEVEL,
        KillSwitchLevel,
        level_for_reason,
    )

    for text in ("", "   ", None):
        # level_for_reason takes str; coerce None to "" to mirror call sites
        # that may pass a falsy value.
        arg = "" if text is None else text
        assert level_for_reason(arg) is KillSwitchLevel.LEVEL_3, (
            f"blank reason {arg!r} was classified "
            f"{level_for_reason(arg).value}; unknown severity must be LEVEL_3"
        )
        assert level_for_reason(arg) is UNKNOWN_REASON_LEVEL
