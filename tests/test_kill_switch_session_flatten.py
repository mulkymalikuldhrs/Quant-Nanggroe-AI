"""Nothing flattens the book on a SCHEDULE.

`flatten_open_positions()` is real and it is wired: `activate()` calls it inline
for LEVEL_2/LEVEL_3, so a risk breach does close the book. What did not exist
anywhere in the repository was the OTHER half of end-of-day discipline — a
flatten driven by the trading session boundary, on a timer, without any risk
breach. `KillSwitchTrigger` had no SESSION/EOD/CLOSE_OF_BUSINESS member,
`check_auto_activate()` fired only on loss/drawdown/volatility, and there were
zero `flatten` references in `candle_scheduler.py`, `scheduler.py`,
`autonomous.py` or `qna.py`. A book therefore carried across the session
boundary indefinitely, and `retry_flatten()` — documented as callable "by an
operator (or a scheduler)" — had no production caller at all: its only call
site in the repo was a test.

WHERE THE BOUNDARY COMES FROM, AND WHY IT IS NOT A CLOCK

There is no session-end time to read anywhere. MetaTrader5's
`SYMBOL_SESSION_OPEN` and `SYMBOL_SESSION_CLOSE` are the open/close PRICE of
the current session (0.0 on FX, which is all this account trades), not a time,
and `ENUM_SYMBOL_INFO_INTEGER` exposes no session-hours field at all. The
repository holds no trading calendar, no session config and no timezone
handling. A "close at 17:00 America/New_York" literal would be fabricated
domain data that misfires on every non-NY symbol and every DST transition.

What the broker does tell us — and what MT5 itself acts on — is the trade day:
`SYMBOL_ORDERS_DAILY` drops every SL/TP and pending order "at the end of the
day", and a broker's end of day IS the instant its D1 bar rolls over. So the
boundary is the D1 bar's open time, read through the broker's OWN session. When
that read fails the boundary is UNKNOWN: reported, logged, counted — never
skipped silently, and never replaced by a local-time guess.

These tests pin the contract:

* a genuine boundary crossing closes the book, on a sync path;
* a repeated run within one boundary does NOT re-close or re-report;
* an unreadable boundary reports UNKNOWN and does not flatten;
* a broker that cannot be reached leaves `positions_open` None — never 0;
* `retry_flatten_if_needed()` re-attempts an unestablished flatten and does
  nothing to a completed one;
* a scheduled flatten never sets a kill-switch level and never writes the
  shared state file that carries a halt.

No MT5 session is ever opened: the ExecutionManager is injected as a fake.
"""

from __future__ import annotations

import json
import types

import pytest


@pytest.fixture(autouse=True)
def isolated_kill_switch_file(tmp_path, monkeypatch):
    """Keep every KillSwitch in this module off the repo's shared state file.

    `configure_kill_switch_file()` sets `QNA_KILL_SWITCH_STATE_FILE`
    process-wide, so an earlier test that calls it makes every later
    `KillSwitch()` reconcile the repo's live `data/kill_switch_state.json` —
    an ACTIVE LEVEL_3 halt. The repo's real state file is deliberately NOT
    deleted or reset: a live halt on a money path is not a test fixture.
    """
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json"))


# ── fakes ─────────────────────────────────────────────────────────────
#
# The broker fake exposes BOTH MT5 surfaces this code uses: positions_get()
# (the flatten's close source) and get_rates() (the boundary source). They are
# separate facts about the same terminal and must be faked separately — a fake
# that returns D1 bars but no positions would claim a boundary it cannot act
# on, which is precisely the unverified-measurement shape these tests exist to
# forbid.

#: Two D1 bars in the shape MT5Broker.get_rates() returns: a numpy structured
#: array that is indexable by field name, newest last.
def _d1_bars(previous_time, current_time):
    return [
        {"time": previous_time, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
         "tick_volume": 1, "spread": 0, "real_volume": 1},
        {"time": current_time, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
         "tick_volume": 1, "spread": 0, "real_volume": 1},
    ]


def _mt5_position(ticket, symbol, volume, ptype):
    """A position shaped like MetaTrader5's positions_get() payload."""
    return types.SimpleNamespace(ticket=ticket, symbol=symbol, volume=volume, type=ptype)


class _FakeBroker:
    """Raw MT5 connector stand-in. Opens no terminal, authenticates nothing."""

    def __init__(self, positions=(), bars=None, connected=True, symbols=None):
        self._positions = list(positions)
        self._bars = bars
        self.connected = connected
        self._available_symbols = symbols or {"eurusd": ("EURUSD.vx", 4)}
        self.rates_calls = []

    def positions_get(self):
        return list(self._positions)

    def get_rates(self, symbol, timeframe, count):
        self.rates_calls.append((symbol, timeframe, count))
        return self._bars


class _FakeExecutionManager:
    """ExecutionManager stand-in that records the orders it is handed.

    `execute_order` mirrors the real contract that matters: None for a refusal,
    a Fill for a success, reading `reduce_only` out of order metadata exactly
    as the real manager does.
    """

    def __init__(self, broker, accept=True, fail_reason="RISK_VETOED"):
        self._mt5 = broker
        self.submitted = []
        self._accept = accept
        self._fail_reason = fail_reason
        self._governance_veto = _FakeVeto()

    def get_mt5_connector(self):
        return self._mt5

    def get_audit_log(self):
        return [{"order_id": o["order_id"], "reason": self._fail_reason}
                for o in self.submitted if not o["accepted"]]

    async def execute_order(self, order):
        record = {
            "order_id": order.id,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "reduce_only": bool((order.metadata or {}).get("reduce_only")),
            "accepted": self._accept,
        }
        self.submitted.append(record)
        if not self._accept:
            return None
        return types.SimpleNamespace(
            order_id=order.id, symbol=order.symbol, quantity=order.quantity
        )


class _FakeVeto:
    """GovernanceVetoGuard stand-in that records what it was told."""

    def __init__(self):
        self.kill_switch_active = None

    def set_kill_switch_active(self, active):
        self.kill_switch_active = active


def _kill_switch(em):
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(lambda: em)
    return ks


#: Epoch for "broker trade day one" and "broker trade day two". Arbitrary but
#: realistic: 22:00 UTC, which is what a 17:00 New York close looks like.
DAY1 = 1_780_000_000
DAY2 = DAY1 + 86_400


# ── (a) the boundary fires the flatten ────────────────────────────────


def test_a_new_trade_day_flattens_the_book():
    """The whole point: crossing the broker's trade-day boundary closes it.

    Pre-fix this test has no subject to call — no scheduled flatten existed.
    The two-step (baseline, then new boundary) is deliberate: the FIRST read is
    a baseline, not a trigger, because a process that starts mid-session has no
    evidence a boundary was crossed and must not close a book it never opened.
    """
    broker = _FakeBroker(
        positions=[_mt5_position(31, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    ks.run_session_flatten()  # baseline
    assert em.submitted == [], (
        "the first read only establishes the baseline boundary; it must not "
        "close anything"
    )

    broker._bars = _d1_bars(DAY1, DAY2)  # broker rolled over to a new trade day
    state = ks.run_session_flatten()

    assert len(em.submitted) == 1, (
        "the broker's trade day rolled over and no close was sent — the daily "
        "flatten did not fire"
    )
    assert em.submitted[0]["symbol"] == "EURUSD.vx"
    assert em.submitted[0]["side"] == "SELL", "a BUY position must be closed with a SELL"
    assert em.submitted[0]["reduce_only"] is True, (
        "without reduce_only the close hits the shut permission gate and never "
        "reaches the broker"
    )
    assert state["boundary"] == DAY2
    assert state["flatten_attempted_for_boundary"] is True
    assert ks.flatten_state()["status"] == "flattened"
    assert ks.flatten_state()["positions_open"] == 0


def test_the_boundary_comes_from_the_broker_not_a_clock():
    """The D1 bar's open time IS the boundary — read through the broker.

    If the boundary were a local-clock constant these calls would be absent and
    the assertion below could not hold: the flatten would key off wall time.
    """
    broker = _FakeBroker(positions=[], bars=_d1_bars(DAY1 - 86_400, DAY1))
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    ks.run_session_flatten()

    assert broker.rates_calls, (
        "the session boundary was decided without asking the broker — it is "
        "being derived from a local clock or a constant"
    )
    symbol, timeframe, count = broker.rates_calls[0]
    assert timeframe == 16408, "the boundary must come from D1 bars (MT5 TIMEFRAME_D1)"
    assert count >= 2, (
        "one D1 bar cannot distinguish the current trade day from the previous "
        "one; count<2 would let a stale bar read as a boundary"
    )
    assert ks.session_flatten_state()["boundary"] == DAY1


# ── (b) idempotence ───────────────────────────────────────────────────


def test_repeated_runs_in_one_session_do_not_reclose_or_re_report():
    """Idempotent across invocations within a single boundary.

    Re-closing on every poll would be the mirror-image defect: a scheduled
    protection that fires forever, burning broker calls and inflating
    `attempts` so an operator reads a stream of failures that never happened.
    """
    broker = _FakeBroker(
        positions=[_mt5_position(41, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY1, DAY2)
    ks.run_session_flatten()
    after_first = len(em.submitted)

    for _ in range(5):
        state = ks.run_session_flatten()

    assert len(em.submitted) == after_first, (
        "the same trade day produced more close orders on repeated runs; the "
        "flatten is not idempotent"
    )
    assert ks.flatten_state()["attempts"] == 1, (
        "repeated no-op runs must not increment the attempt count — an inflated "
        "attempts implies a close failed when none did"
    )


def test_a_second_trade_day_flattens_again():
    """Idempotence is per boundary, not forever: the next day must fire too."""
    broker = _FakeBroker(
        positions=[_mt5_position(51, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY1, DAY2)
    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY2, DAY2 + 86_400)
    ks.run_session_flatten()

    assert len(em.submitted) == 2, (
        "a second trade day rolled over and the flatten did not fire again; "
        "idempotence has become a permanent disable"
    )
    assert ks.flatten_state()["attempts"] == 2


# ── (c) unreadable boundary is UNKNOWN, not silent, not zero ──────────


def test_an_unreadable_boundary_is_reported_unknown_and_does_not_flatten():
    """Broker has no D1 bars => the boundary is UNKNOWN.

    The two wrong answers are "skip quietly" (a scheduled protection that does
    nothing on the days it cannot see) and "flatten anyway" (acting on a
    boundary nobody measured). UNKNOWN, loudly, is the only honest one.
    """
    broker = _FakeBroker(positions=[_mt5_position(61, "EURUSD.vx", 0.10, 0)], bars=None)
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    state = ks.run_session_flatten()

    assert state["boundary"] is None, (
        "no D1 bar was read, so the boundary is UNKNOWN; reporting anything "
        "else — especially 0 — is an unmeasured value presented as a measurement"
    )
    assert state["boundary"] != 0
    assert state["boundary_error"], "UNKNOWN must say WHY it is unknown"
    assert state["boundary_failures"] == 1
    assert em.submitted == [], (
        "no boundary was measured, so nothing may be closed on its authority"
    )
    assert ks.flatten_state()["status"] != "flattened"


def test_a_single_d1_bar_is_not_enough_to_measure_a_boundary():
    """One bar cannot distinguish today from yesterday. UNKNOWN, not a guess."""
    broker = _FakeBroker(
        positions=[], bars=[{"time": DAY1, "open": 1.0, "high": 1.0, "low": 1.0,
                             "close": 1.0, "tick_volume": 1, "spread": 0,
                             "real_volume": 1}],
    )
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    state = ks.run_session_flatten()

    assert state["boundary"] is None, (
        "a single D1 bar was accepted as a measured boundary; the previous "
        "trade day is unknowable from it"
    )
    assert state["baseline_taken"] is False


def test_an_unreachable_broker_reports_unknown_and_never_zero():
    """Dead broker => positions_open is UNKNOWN, never 0, and no close fires.

    This is the money-line assertion of the whole audit: `positions_open == 0`
    is how an unreachable broker renders as a clean account.
    """
    def _dead():
        raise RuntimeError("REAL-ONLY mode: no MT5 account connected.")

    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(_dead)

    state = ks.run_session_flatten()

    assert state["boundary"] is None
    assert state["boundary_error"], "UNKNOWN must say WHY it is unknown"
    assert ks.flatten_state()["attempts"] == 0, (
        "no flatten was attempted — an unreachable broker cannot enumerate "
        "positions, so the flatten must not have run at all"
    )
    assert ks.flatten_state()["positions_open"] is None, (
        f"an unreachable broker must leave positions_open UNKNOWN, got "
        f"{ks.flatten_state()['positions_open']!r}"
    )
    assert ks.flatten_state()["positions_open"] != 0


def test_retry_re_attempts_an_unverifiable_flatten():
    """The documented instruction — "call retry_flatten() once the broker is
    reachable" — now has automation behind it.

    `retry_flatten_if_needed()` is that automation: it re-attempts ONLY when
    the last attempt left the book unestablished. Here the broker REFUSES the
    close, so the scheduled flatten reached a real boundary and still did not
    establish a flat book — exactly the state a retry exists for.
    """
    broker = _FakeBroker(
        positions=[_mt5_position(71, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker, accept=False)
    ks = _kill_switch(em)

    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY1, DAY2)
    ks.run_session_flatten()

    assert ks.flatten_state()["status"] == "failed"
    assert len(em.submitted) == 1, "the refused close must have been attempted"

    # The refusal clears (broker recovers / veto lifted).
    em._accept = True
    result = ks.retry_flatten_if_needed()

    assert result["status"] == "retried"
    assert result["flatten"]["status"] == "flattened"
    assert result["flatten"]["positions_open"] == 0
    assert len(result["flatten"]["closed"]) == 1, (
        "the retry must actually close the position it reports as closed"
    )


def test_retry_does_nothing_to_a_completed_flatten():
    """A measured flat book is not re-closed.

    Re-attempting a completed flatten burns broker calls and produces a second
    `attempts` count, which reads as "the first close failed" when it did not.
    """
    broker = _FakeBroker(positions=[], bars=_d1_bars(DAY1 - 86_400, DAY1))
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY1, DAY2)
    ks.run_session_flatten()
    assert ks.flatten_state()["status"] == "flattened"
    attempts_before = ks.flatten_state()["attempts"]

    result = ks.retry_flatten_if_needed()

    assert result["status"] == "skipped", (
        "a completed flatten was re-attempted; the gate on retry is not gating"
    )
    assert "flatten" not in result, (
        "a skipped retry must not report a flatten outcome — nothing ran"
    )
    assert ks.flatten_state()["attempts"] == attempts_before


def test_retry_does_nothing_when_no_flatten_was_ever_attempted():
    """A healthy switch that never tripped has nothing to re-attempt."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    ks = KillSwitch()
    result = ks.retry_flatten_if_needed()

    assert result["status"] == "skipped"
    assert ks.flatten_state()["attempts"] == 0


# ── (e) a scheduled flatten is not a risk breach ──────────────────────


def test_a_session_flatten_never_sets_a_level_or_writes_the_state_file():
    """The day ending is not a limit being hit.

    `activate()` is the only writer of level/status and it calls `_flush()`,
    which writes the shared state file carrying a halt. Routing a routine daily
    close through it would persist "risk breach" on every session close and
    make a scheduled flat indistinguishable from a tripped one to any reader of
    that file. This test fails loudly if that wiring ever changes.
    """
    broker = _FakeBroker(
        positions=[_mt5_position(81, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)
    state_file = ks._ks_file
    assert state_file is not None, "this module is pointless without a shared state file"

    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY1, DAY2)
    ks.run_session_flatten()

    status = ks.status()
    assert status["is_active"] is False, (
        "the end of the trading day activated the kill switch"
    )
    assert status["current_level"] == "none"
    assert status["activation_reason"] == ""
    assert len(em.submitted) == 1, "the flatten must still have actually run"
    assert not state_file.exists(), (
        f"the scheduled flatten wrote the shared kill-switch state file "
        f"({state_file}); it must touch only risk activations"
    )


def test_the_session_flatten_is_audited_as_a_session_close():
    """Attributable: the audit trail must say this was a scheduled close."""
    audit = tmp_audit = None
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as td:
        tmp_audit = Path(td) / "ks_audit.jsonl"
        import os
        os.environ["QNA_KILL_SWITCH_AUDIT_LOG"] = str(tmp_audit)
        try:
            from quant_nanggroe.engine.risk.kill_switch import KillSwitch

            broker = _FakeBroker(
                positions=[_mt5_position(91, "EURUSD.vx", 0.10, 0)],
                bars=_d1_bars(DAY1 - 86_400, DAY1),
            )
            em = _FakeExecutionManager(broker)
            ks = KillSwitch()
            ks.set_flatten_execution_manager_factory(lambda: em)

            ks.run_session_flatten()
            broker._bars = _d1_bars(DAY1, DAY2)
            ks.run_session_flatten()

            audit = [json.loads(line) for line in tmp_audit.read_text(encoding="utf-8").splitlines() if line.strip()]
        finally:
            del os.environ["QNA_KILL_SWITCH_AUDIT_LOG"]

    session_events = [e for e in audit if e["trigger"] == "session_close"]
    assert len(session_events) == 1, (
        "the scheduled flatten must appear exactly once in the audit trail, "
        f"named session_close; got triggers={[e['trigger'] for e in audit]}"
    )
    assert session_events[0]["level"] == "none", (
        "a scheduled flatten must not be recorded as a kill-switch activation"
    )
    assert "flattened" in session_events[0]["reason"]


# ── (f) it is visible in the existing switch state ────────────────────


def test_status_and_stats_expose_the_session_flatten():
    """If it is not in status()/stats it is not reported anywhere an operator
    looks, which is how a scheduled protection becomes invisible."""
    broker = _FakeBroker(positions=[], bars=_d1_bars(DAY1 - 86_400, DAY1))
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    fresh = ks.status()["session_flatten"]
    assert fresh["boundary"] is None, (
        "a boundary before any broker read must be UNKNOWN, not a default"
    )
    assert fresh["last_run_established_flat_book"] is None, (
        "nothing has run yet, so whether the last run established a flat book "
        "is UNKNOWN — reporting 'flattened' or 'not_attempted' here would be a "
        "claim about work that never happened"
    )

    ks.run_session_flatten()
    stats = ks.stats["session_flatten"]
    assert stats["boundary"] == DAY1
    assert stats["flatten_attempted_for_boundary"] is False, (
        "the baseline read flattened nothing; reporting True would claim this "
        "trade day's close is done when it was never attempted"
    )


# ── (g) the scheduled flatten has production callers ──────────────────


def test_the_candle_scheduler_actually_calls_the_session_flatten():
    """Guard against the exact shape of G-11: the code exists and nothing runs it.

    `candle_scheduler.py` owns the default daemon's thread, so if the call is
    removed the daily flatten silently stops happening while every test that
    exercises `run_session_flatten()` directly keeps passing.
    """
    import inspect

    from quant_nanggroe.engine import candle_scheduler

    source = inspect.getsource(candle_scheduler)
    assert "run_session_flatten" in source, (
        "the candle scheduler no longer calls run_session_flatten(); the default "
        "daemon path (qna.py starts CandleScheduler first) would stop "
        "flattening at the session boundary entirely"
    )
    assert "retry_flatten_if_needed" in source, (
        "no caller re-attempts a failed flatten in the default daemon path"
    )


def test_the_pipeline_scheduler_fallback_still_calls_the_session_flatten():
    """The fallback scheduler must be self-sufficient.

    qna.py only reaches PipelineScheduler when CandleScheduler fails to start,
    so if the flatten lived solely in the candle scheduler the fallback daemon
    would have no end-of-session protection at all.
    """
    import inspect

    from quant_nanggroe.engine import scheduler

    source = inspect.getsource(scheduler)
    assert "run_session_flatten" in source
    assert "retry_flatten_if_needed" in source


def test_the_scheduled_flatten_refuses_to_run_under_a_live_event_loop():
    """It must not fire and forget.

    `flatten_open_positions` bridges to `execute_order` with `asyncio.run` and
    raises under a running loop precisely so the close can never become "a task
    nobody awaits" — a close nobody can report on is the exact shape this
    audit exists to remove. This pins that the scheduling does not defeat it.
    """
    import asyncio

    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    broker = _FakeBroker(
        positions=[_mt5_position(101, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker)
    ks = _kill_switch(em)

    async def _drive():
        ks.run_session_flatten()  # baseline
        broker._bars = _d1_bars(DAY1, DAY2)
        return ks.run_session_flatten()

    state = asyncio.run(_drive())

    assert em.submitted == [], (
        "a close was filled from inside a running event loop — it cannot be "
        "reported on and cannot be waited for"
    )
    assert state["boundary"] == DAY2
    flatten = ks.flatten_state()
    assert flatten["status"] == "failed", (
        "the refusal must be recorded as a FAILED flatten, never as a clean book"
    )
    assert flatten["positions_open"] == 1, (
        "the broker WAS enumerated here, so the honest count is the 1 position "
        "still open — not None (nothing was unreadable) and not 0 (it is open)"
    )
    assert state["flatten_attempted_for_boundary"] is False, (
        "the boundary was reached but no flat book was established; reporting "
        "this trade day's close as done is the exact overclaim this audit "
        "exists to remove"
    )


def test_a_refused_session_flatten_does_not_report_the_day_as_closed():
    """The boundary was reached but the close was refused.

    `flatten_attempted_for_boundary` is the flag an operator reads to decide
    whether tonight's close is done. It must be driven by the OUTCOME, so a
    refused close cannot leave this trade day reporting as finished — the
    exact "reads as present but cannot fire" shape.
    """
    broker = _FakeBroker(
        positions=[_mt5_position(111, "EURUSD.vx", 0.10, 0)],
        bars=_d1_bars(DAY1 - 86_400, DAY1),
    )
    em = _FakeExecutionManager(broker, accept=False)
    ks = _kill_switch(em)

    ks.run_session_flatten()
    broker._bars = _d1_bars(DAY1, DAY2)
    state = ks.run_session_flatten()

    assert len(em.submitted) == 1, "the refused close must still have been attempted"
    assert state["flatten_attempted_for_boundary"] is False, (
        "the close was REFUSED but the state reports this trade day's flatten "
        "as done; an operator would read tonight as closed"
    )
    assert state["last_run_established_flat_book"] == "failed"