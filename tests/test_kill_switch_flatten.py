"""LEVEL_2 promised a flat book and never closed a position.

`KillSwitchLevel.LEVEL_2` is documented as "All positions closed at market, no
new trades", and it auto-activates on a weekly-loss breach, on a drawdown
breach, and on stale market data. The close, though, lived only in
`on_activate()` — a callback registry that nothing in the package ever
subscribed to, so the dispatch loop in `activate()` iterated an always-empty
list.

The result: the switch persisted a safety level whose entire purpose is to
close the open book, and no order was ever sent. An operator reading
`current_level == "level_2"` in /health had every reason to believe the account
was flat. It was not, and nothing said so. That is the worst class of bug in a
risk system: a protection that reads as present but cannot fire.

These tests pin the contract that replaces it:

* a LEVEL_2 activation actually attempts a close for every open position;
* every close is risk-reducing (`reduce_only=True`), which is the flag that
  lets it past a shut permission gate at all;
* a broker that cannot be reached reports a FAILED flatten with an UNKNOWN
  position count — never a successful one, and never `positions_open == 0`.

No MT5 session is ever opened: the ExecutionManager is injected as a fake.
"""

from __future__ import annotations

import types

import pytest


@pytest.fixture(autouse=True)
def isolated_kill_switch_file(tmp_path, monkeypatch):
    """Keep every KillSwitch in this module off the repo's shared state file.

    `KillSwitch._ks_file` comes from the `QNA_KILL_SWITCH_STATE_FILE` env var,
    and `configure_kill_switch_file()` sets that var process-wide when called
    with no argument — so any earlier test in the suite that calls it makes
    every later `KillSwitch()` reconcile the repo's live
    `data/kill_switch_state.json`. That file currently holds an ACTIVE LEVEL_3
    halt, which `activate()`'s escalation guard then refuses to downgrade, so
    these tests would see zero close orders and `not_attempted` while
    asserting the opposite. The failure is a leaked halt, not a broken
    flatten; pointing the state file at a per-test temp path makes the module
    hermetic.

    The repo's real state file is deliberately NOT deleted or reset — a live
    halt on a money path is not a test fixture to clean up.
    """
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json"))


# ── fakes ─────────────────────────────────────────────────────────────


def _mt5_position(ticket, symbol, volume, ptype):
    """A position shaped like MetaTrader5's positions_get() payload."""
    return types.SimpleNamespace(
        ticket=ticket, symbol=symbol, volume=volume, type=ptype
    )


class _FakeMT5:
    """Raw MT5 connector stand-in. Records nothing, opens no terminal."""

    def __init__(self, positions):
        self._positions = positions

    def positions_get(self):
        return list(self._positions)


class _FakeExecutionManager:
    """ExecutionManager stand-in that records the orders it is handed.

    `execute_order` mirrors the real contract that matters to the flatten: it
    returns None for a refusal and a Fill for a success, and it reads
    `reduce_only` out of order metadata exactly as the real manager does
    (manager.py:361-362).
    """

    def __init__(self, positions, accept=True, fail_reason="RISK_VETOED"):
        self._mt5 = _FakeMT5(positions)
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
        reduce_only = bool((order.metadata or {}).get("reduce_only"))
        record = {
            "order_id": order.id,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "reduce_only": reduce_only,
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
        self.calls = []

    def set_kill_switch_active(self, active):
        self.calls.append(active)
        self.kill_switch_active = active


def _kill_switch_with_module_singleton(monkeypatch, em):
    """Build a KillSwitch whose flatten resolves `em` as the module singleton.

    This walks the DEFAULT resolver (`_resolve_flatten_execution_manager` ->
    `build_execution_manager`) rather than the test-only injection seam, so it
    proves the flatten is reachable the way production reaches it.
    """
    import quant_nanggroe.engine.execution.builder as builder_mod
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    monkeypatch.setattr(builder_mod, "build_execution_manager", lambda *a, **k: em)
    return KillSwitch()


def _kill_switch(em):
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(lambda: em)
    return ks


# ── (a) LEVEL_2 actually closes every open position ───────────────────


def test_default_resolver_reaches_the_broker_and_flattens(monkeypatch):
    """End-to-end through the DEFAULT resolution path — no injection seam.

    Pre-fix this is the shape of the real bug: the switch reports
    `current_level == "level_2"` (the documented "all positions closed"
    state) while the account still holds every position and no order was
    ever sent.
    """
    em = _FakeExecutionManager([
        _mt5_position(11, "EURUSD", 0.10, 0),
        _mt5_position(12, "XAUUSD", 0.05, 1),
    ])
    ks = _kill_switch_with_module_singleton(monkeypatch, em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="weekly loss breach")

    status = ks.status()
    assert status["current_level"] == "level_2"
    assert len(em.submitted) == 2, (
        "level_2 activation sent no close orders through the default "
        "execution-manager resolver; the account is still fully exposed "
        "while the switch claims level_2"
    )
    assert all(r["reduce_only"] for r in em.submitted)
    assert status["flatten"]["status"] == "flattened"
    assert status["flatten"]["positions_open"] == 0


def test_weekly_loss_auto_activation_also_flattens(monkeypatch):
    """The weekly-loss breach is the real-world trip, not a manual one.

    `check_auto_activate` reaches LEVEL_2 without anyone calling
    `activate()` by hand, so this is the path that actually fires in
    production — and it must discharge the same guarantee.
    """
    em = _FakeExecutionManager([_mt5_position(21, "EURUSD", 0.10, 0)])
    ks = _kill_switch_with_module_singleton(monkeypatch, em)

    event = ks.check_auto_activate(weekly_pnl_pct=-99.0)

    assert event is not None and event.level.value == "level_2"
    assert len(em.submitted) == 1, (
        "a weekly-loss breach tripped level_2 but closed nothing"
    )
    assert em.submitted[0]["reduce_only"] is True
    assert ks.status()["flatten"]["positions_open"] == 0


def test_stale_data_level_2_also_flattens(monkeypatch):
    """Stale market data is the third automatic route into LEVEL_2."""
    em = _FakeExecutionManager([_mt5_position(31, "EURUSD", 0.10, 0)])
    ks = _kill_switch_with_module_singleton(monkeypatch, em)

    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        KillSwitchTrigger,
    )

    ks.activate(
        level=KillSwitchLevel.LEVEL_2,
        reason="Data stale for 240m",
        trigger=KillSwitchTrigger.DATA_STALE,
        auto_activated=True,
    )

    assert len(em.submitted) == 1
    assert ks.status()["flatten"]["status"] == "flattened"



def test_flatten_does_not_touch_the_governance_veto():
    """The flatten must not toggle a global flag to let its own closes pass.

    The exemption belongs to the ORDER (`reduce_only`), not to a process-wide
    flag mutation: mutating the flag races concurrent orders and, before the
    guard was fixed, was the only thing making a flatten possible. The guard
    itself now exempts risk-reducing orders, so the flatten must leave the
    flag exactly as it found it.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    em = _FakeExecutionManager([_mt5_position(41, "EURUSD", 0.10, 0)])
    em._governance_veto.kill_switch_active = False  # healthy account
    ks = _kill_switch(em)

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    assert len(em.submitted) == 1, "the flatten must still have closed it"
    assert em._governance_veto.kill_switch_active is False
    assert em._governance_veto.calls == [], (
        "the flatten mutated the governance veto instead of relying on the "
        "order-level reduce_only exemption"
    )


def test_flatten_leaves_an_already_active_veto_active():
    """A veto already True must stay True; flatten is not the reset path."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    em = _FakeExecutionManager([_mt5_position(42, "EURUSD", 0.10, 0)])
    em._governance_veto.kill_switch_active = True
    ks = _kill_switch(em)

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    assert len(em.submitted) == 1, "the flatten must still have closed it"
    assert em._governance_veto.kill_switch_active is True
    assert em._governance_veto.calls == []



def test_level_2_activation_closes_every_open_position():
    """The bug: activating level_2 sent zero orders.

    Three positions across two symbols must produce three close attempts, and
    the switch must report a flat book only after all three come back filled.
    """
    positions = [
        _mt5_position(101, "EURUSD", 0.10, 0),   # BUY
        _mt5_position(102, "XAUUSD", 0.05, 1),   # SELL
        _mt5_position(103, "GBPUSD", 0.02, 0),   # BUY
    ]
    em = _FakeExecutionManager(positions)
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="weekly loss breach")

    assert len(em.submitted) == len(positions), (
        f"level_2 activation closed {len(em.submitted)} of {len(positions)} "
        "positions. The kill switch persisted 'all positions closed' while "
        "leaving them open."
    )
    assert {s["symbol"] for s in em.submitted} == {"EURUSD", "XAUUSD", "GBPUSD"}
    assert {s["quantity"] for s in em.submitted} == {0.10, 0.05, 0.02}, (
        "close volume must come from broker truth per position, not a "
        "recalculation"
    )
    assert ks.status()["flatten"]["status"] == "flattened"
    assert ks.status()["flatten"]["positions_open"] == 0


def test_level_2_closes_a_long_by_selling_it():
    """A wrong-direction 'close' is a new short (hedging) or a flip (netting).

    The duplicate-position gate is skipped for reduce_only, so nothing
    downstream would catch it.
    """
    em = _FakeExecutionManager([_mt5_position(201, "EURUSD", 0.10, 0)])
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    assert em.submitted[0]["side"] == "SELL", "a long must be closed with a SELL"
    assert em.submitted[0]["quantity"] == 0.10


def test_level_3_activation_also_flattens():
    """Level 3 is a superset of level 2's guarantee."""
    em = _FakeExecutionManager([_mt5_position(301, "EURUSD", 0.10, 0)])
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_3, reason="systemic")

    assert len(em.submitted) == 1


def test_level_1_does_not_flatten():
    """Level 1 blocks new entries but maintains existing ones.

    Flattening here would silently change level semantics.
    """
    em = _FakeExecutionManager([_mt5_position(401, "EURUSD", 0.10, 0)])
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_1, reason="daily loss")

    assert em.submitted == []


# ── (b) every close is risk-reducing ─────────────────────────────────


def test_every_flatten_order_carries_reduce_only():
    """`reduce_only=True` is what lets a close through a shut permission gate.

    `connectors/mt5_broker.place_order` calls
    `enforce_trading_permission(..., risk_reducing=bool(meta["reduce_only"]))`,
    and `data/trading_permission.json` currently denies. Without the flag the
    flatten raises TradingPermissionDenied — the recurrence of the 04e6ddcf
    real-money defect: the kill switch unable to close the positions it exists
    to close.
    """
    positions = [
        _mt5_position(501, "EURUSD", 0.10, 0),
        _mt5_position(502, "XAUUSD", 0.05, 1),
    ]
    em = _FakeExecutionManager(positions)
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="weekly loss")

    assert em.submitted, "no orders were submitted at all"
    for record in em.submitted:
        assert record["reduce_only"] is True, (
            f"flatten order for {record['symbol']} was not marked reduce_only; "
            "the permission gate will reject it as a new position"
        )


def test_reduce_only_orders_pass_the_real_permission_gate():
    """The flag must be the one the real gate reads, not a private copy."""
    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
    from quant_nanggroe.engine.risk.kill_switch import _flatten_order_for
    from quant_nanggroe.engine.risk.trading_permission import (
        enforce_trading_permission,
    )

    pos = {"ticket": 601, "symbol": "EURUSD", "volume": 0.10, "close_side": "SELL"}
    order = _flatten_order_for(pos)

    assert isinstance(order, Order)
    assert order.side is OrderSide.SELL
    assert order.order_type is OrderType.MARKET
    assert order.stop_loss is None and order.take_profit is None, (
        "a market close carrying stops is rejected by MT5 as 'invalid stops'"
    )

    meta = order.metadata
    assert meta["reduce_only"] is True
    # The gate's own terms: a risk-reducing action is reported, never blocked.
    gate = enforce_trading_permission(meta.get("strategy"), risk_reducing=True)
    assert gate.allowed is True
    assert gate.reason == "RISK_REDUCING_PERMITTED"


# ── (c) an unreachable broker is a failure, not a success ────────────


def test_unreachable_broker_reports_failure_not_success():
    """The core honesty test.

    `build_execution_manager()` raises RuntimeError in REAL-ONLY mode when no
    MT5 account is connected. That is the shape a dead terminal has in
    production, and the account is still fully exposed. The flatten must
    report failure and an UNKNOWN position count — never "flattened", and
    never positions_open == 0, which is the unmeasured value wearing the
    clothes of a measured one.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch, KillSwitchLevel

    def _no_broker():
        raise RuntimeError(
            "REAL-ONLY mode: no MT5 account connected. "
            "PaperBroker removed — cannot trade on simulation."
        )

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(_no_broker)
    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    flatten = ks.status()["flatten"]
    assert flatten["status"] == "failed", (
        "an unreachable broker must not be recorded as a successful flatten"
    )
    assert flatten["status"] != "flattened"
    assert flatten["positions_open"] is None, (
        "positions_open must be UNKNOWN (None) when the broker could not be "
        f"read, not {flatten['positions_open']!r}. Reporting a number here is "
        "presenting an unmeasured value as a measured one."
    )
    assert flatten["errors"], "a failed flatten must carry a reason"
    assert ks.status()["current_level"] == "level_2"


def test_a_rejected_close_leaves_positions_open_and_reports_failure():
    """A refused close is not a close.

    `execute_order` returns None for every refusal shape (guard veto, risk
    veto, broker rejection, exception), so a None must count as failure and
    the remaining count must be reported.
    """
    positions = [
        _mt5_position(701, "EURUSD", 0.10, 0),
        _mt5_position(702, "XAUUSD", 0.05, 1),
    ]
    em = _FakeExecutionManager(positions, accept=False, fail_reason="RISK_VETOED")
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="weekly loss")

    flatten = ks.status()["flatten"]
    assert len(em.submitted) == 2, "the flatten must still ATTEMPT every position"
    assert flatten["status"] == "failed"
    assert flatten["status"] != "flattened"
    assert flatten["positions_open"] == 2, (
        "both closes were refused; reporting 0 open positions would be the lie"
    )
    assert flatten["closed"] == []
    assert len(flatten["errors"]) == 2
    assert all("701" in e or "702" in e for e in flatten["errors"])


def test_partial_close_reports_only_the_survivors():
    """One good close, one refused: the survivor must still be reported open."""

    class _OneShotFail(_FakeExecutionManager):
        async def execute_order(self, order):
            fill = await super().execute_order(order)
            if self.submitted[-1]["symbol"] == "XAUUSD":
                return None
            return fill

    em = _OneShotFail(
        [_mt5_position(801, "EURUSD", 0.10, 0), _mt5_position(802, "XAUUSD", 0.05, 1)]
    )
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    flatten = ks.status()["flatten"]
    assert flatten["status"] == "failed"
    assert flatten["positions_open"] == 1
    assert len(flatten["closed"]) == 1
    assert flatten["closed"][0]["ticket"] == 801


def test_a_position_we_cannot_read_is_reported_not_skipped():
    """A position with no usable direction must not be silently dropped.

    Skipping it would let the flatten report "flattened" with a live position
    on the book — the exact original defect, one level down.
    """
    em = _FakeExecutionManager([_mt5_position(901, "EURUSD", 0.10, None)])
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    flatten = ks.status()["flatten"]
    assert flatten["status"] == "failed"
    assert flatten["status"] != "flattened"
    assert em.submitted == [], "no close may be attempted without a direction"
    assert flatten["errors"]


def test_retry_flatten_remeasures_and_can_succeed():
    """A broker that was down at trip time gets a second chance — and the
    outcome is re-measured, never assumed from the first attempt."""
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    down = True

    def _factory():
        if down:
            raise RuntimeError("REAL-ONLY mode: no MT5 account connected.")
        return _FakeExecutionManager([_mt5_position(1001, "EURUSD", 0.10, 0)])

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(_factory)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")
    assert ks.status()["flatten"]["status"] == "failed"
    assert ks.status()["flatten"]["attempts"] == 1

    down = False
    state = ks.retry_flatten()

    assert state["status"] == "flattened"
    assert state["positions_open"] == 0
    assert state["attempts"] == 2
    assert len(state["closed"]) == 1


# ── the guarantee is visible where it is claimed ─────────────────────


def test_status_reports_an_unknown_position_count_before_any_activation():
    """Before a level-2 event there is nothing to measure.

    The initial value must be UNKNOWN, not 0: an account that has never been
    read is not a flat account.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    flatten = KillSwitch().status()["flatten"]
    assert flatten["positions_open"] is None
    assert flatten["status"] == "not_attempted"
    assert flatten["status"] != "flattened"


def test_an_empty_book_is_reported_as_flattened():
    """Zero positions, successfully enumerated, IS good news — and says so."""
    em = _FakeExecutionManager([])
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    flatten = ks.status()["flatten"]
    assert flatten["status"] == "flattened"
    assert flatten["positions_open"] == 0
    assert em.submitted == []


def test_stats_and_status_agree_on_the_flatten_outcome():
    """Two surfaces, one truth — a divergence here is a lie in one of them."""
    em = _FakeExecutionManager([_mt5_position(1101, "EURUSD", 0.10, 0)])
    ks = _kill_switch(em)

    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel

    ks.activate(level=KillSwitchLevel.LEVEL_2, reason="drawdown")

    assert ks.stats["flatten"] == ks.status()["flatten"]


def test_adopting_level_2_from_disk_does_not_read_as_flattened():
    """A worker that inherits a LEVEL_2 halt inherits no proof the book is flat.

    The process that tripped the switch may have died before closing anything.
    A fresh instance reconciling that state must report the position count as
    UNKNOWN, never as `not_attempted` (which reads as "nothing to do here") and
    never as a count.
    """
    import os
    from pathlib import Path

    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    state_file = Path(os.environ["QNA_KILL_SWITCH_STATE_FILE"])
    state_file.write_text(
        '{"status": "active", "current_level": "level_2", '
        '"activated_at": "2026-09-30T22:29:34+00:00", "reason": "systemic"}',
        encoding="utf-8",
    )

    ks = KillSwitch()

    assert ks.current_level.value == "level_2"
    flatten = ks.status()["flatten"]
    assert flatten["status"] == "failed"
    assert flatten["status"] != "flattened"
    assert flatten["positions_open"] is None, (
        "an inherited level_2 has no measurement behind it; reporting a count "
        "here presents an unmeasured value as a measured one"
    )
    assert flatten["errors"]


def test_unreadable_state_file_marks_the_flatten_unverified():
    """A corrupt shared state file halts the switch without ever calling
    `activate()`. It must NOT read as a discharged level-2 guarantee: the
    positions are unknown, and the operator has to be told so.
    """
    import os
    from pathlib import Path

    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    # The autouse fixture already points the state file at tmp_path; overwrite
    # it with bytes that are not valid JSON => _fail_closed on read.
    state_file = Path(os.environ["QNA_KILL_SWITCH_STATE_FILE"])
    state_file.write_text("{ not json", encoding="utf-8")

    ks = KillSwitch()
    ks.set_flatten_execution_manager_factory(lambda: _FakeExecutionManager([]))

    assert ks.current_level.value == "level_2"
    flatten = ks.status()["flatten"]
    assert flatten["status"] == "failed", (
        "an unreadable state file leaves the position count UNKNOWN; "
        "it must never report the level-2 guarantee as satisfied"
    )
    assert flatten["positions_open"] is None


def test_the_flatten_is_not_left_to_a_dead_callback_registry():
    """`on_activate` had zero subscribers package-wide.

    If the flatten ever moves back into the callback path, this fails: the
    guarantee must be discharged inside `activate()` itself, which is the one
    function every activation path funnels through.
    """
    import inspect

    from quant_nanggroe.engine.risk.kill_switch import KillSwitch

    src = inspect.getsource(KillSwitch.activate)
    assert "flatten_open_positions" in src, (
        "activate() no longer flattens. The level-2 guarantee must be "
        "discharged inline, not left to the on_activate() callback registry "
        "that had no subscribers."
    )


def test_execution_manager_guard_pipeline_passes_a_reduce_only_close():
    """Composition proof: the real guard pipeline, not a fake, lets the close through.

    The flatten path submits `reduce_only=True` orders. With the kill switch
    recorded as active, `_run_guards` must still pass that close; the same order
    without the marker must be vetoed. This is the evidence that removing the
    flag-mutation workaround did not reopen the trap.
    """
    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em._max_position_guard.update_portfolio_value(10_000.0)
    em._governance_veto.set_kill_switch_active(True)

    close = Order(
        id="flatten-close-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.1000,
        metadata={"reduce_only": True},
    )
    assert em._run_guards(close).allowed is True

    entry = Order(
        id="new-entry-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.1000,
        metadata={},
    )
    result = em._run_guards(entry)
    assert result.allowed is False
    assert result.guard_name == "governance_veto"
