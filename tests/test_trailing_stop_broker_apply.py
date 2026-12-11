"""Observable behaviour of the trailing-stop → broker bridge.

These assert what a broker would see: whether ``modify_position`` was called,
with which ticket and value, or not called at all. Nothing here asserts on
internal helper names, so the guards can be restructured as long as the
broker-visible behaviour holds.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from quant_nanggroe.engine.risk.trailing_stop import TrailingStopManager
from quant_nanggroe.engine.risk.trailing_stop_broker import (
    TrailingStopApplier,
    normalize_stop,
)


class FakeBroker:
    """Records modify calls; optionally rejects or raises."""

    def __init__(self, *, reject: bool = False, boom: bool = False) -> None:
        self.calls: List[Dict[str, Any]] = []
        self._reject = reject
        self._boom = boom

    async def modify_position(
        self, ticket: int, stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        self.calls.append({"ticket": ticket, "sl": stop_loss, "tp": take_profit})
        if self._boom:
            raise RuntimeError("terminal offline")
        if self._reject:
            return {"success": False, "error": "invalid stops"}
        return {"success": True, "comment": "Done"}


class FakeKillSwitch:
    """Mimics KillSwitch: `is_active` + `can_hold_positions` semantics."""

    def __init__(self, *, active: bool = False, can_hold: bool = True) -> None:
        self.is_active = active
        self._can_hold = can_hold

    def can_hold_positions(self) -> bool:
        return self._can_hold


def permission_file(tmp_path: Path, *, allowed: bool) -> Path:
    """Evidence file the trading-permission gate will accept or reject."""
    if allowed:
        payload = {
            "version": 1,
            "strategies": {
                "rsi_macd": {
                    "oos_profit_factor": 1.85,
                    "oos_trades": 320,
                    "oos_profit_factor_basis": "net",
                    "oos_profit_factor_gross": 2.0,
                    "evidence_schema": "v2",
                    "wf_refit_per_fold": True,
                    "wf_warmup_bars": 50,
                    "wf_purge_bars": 50,
                    "wf_embargo_bars": 50,
                    "deflated_sharpe_ratio": 0.83,
                    "pbo": 0.22,
                    "trade_list_sha256": "a" * 64,
                    "measured_at": datetime.now(timezone.utc).isoformat(),
                }
            },
        }
    else:
        payload = {"version": 1, "strategies": {}}
    path = tmp_path / "trading_permission.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def pos(**kw: Any) -> Dict[str, Any]:
    base = {
        "ticket": 42,
        "symbol": "XAUUSD",
        "side": "long",
        "stop_loss": None,
        "current_price": 2100.0,
    }
    base.update(kw)
    return base


def manager(
    tmp_path: Path, symbol: str = "XAUUSD", entry: float = 2000.0, side: str = "BUY",
) -> TrailingStopManager:
    """A real on-disk state file under tmp_path — never the repo's data dir."""
    mgr = TrailingStopManager(state_file=tmp_path / "trailing_state.json")
    mgr._positions.clear()
    mgr.add_position(symbol, entry, side=side)
    return mgr


VALIDATED = "rsi_macd"


# ── kill switch ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_kill_switch_forbidding_holding_blocks_the_modify(tmp_path):
    """A LEVEL_3 halt must stop the stop from being sent — the critical guard."""
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker,
        kill_switch=FakeKillSwitch(active=True, can_hold=False),
        permission_path=permission_file(tmp_path, allowed=True),
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "KILL_SWITCH_FORBIDS_HOLDING"
    assert broker.calls == [], "broker must not be touched while holding is forbidden"


@pytest.mark.asyncio
async def test_active_kill_switch_without_justification_skips_the_modify(tmp_path):
    """An active switch blocks unless the caller explicitly justifies it."""
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker,
        kill_switch=FakeKillSwitch(active=True, can_hold=True),
        permission_path=permission_file(tmp_path, allowed=True),
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "KILL_SWITCH_PERMIT_NOT_JUSTIFIED"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_justified_risk_reducing_tighten_survives_a_holding_permitted_halt(tmp_path):
    """Refusing to protect an open position is how a bad day gets worse."""
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker,
        kill_switch=FakeKillSwitch(active=True, can_hold=True),
        permission_path=permission_file(tmp_path, allowed=True),
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
        risk_reducing_kill_switch_permitted=True,
    )
    assert decision.sent is True
    assert broker.calls == [{"ticket": 42, "sl": 2080.0, "tp": None}]


@pytest.mark.asyncio
async def test_inactive_kill_switch_does_not_block(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker, kill_switch=FakeKillSwitch(active=False),
        permission_path=permission_file(tmp_path, allowed=True),
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert decision.sent is True


@pytest.mark.asyncio
async def test_kill_switch_is_read_at_call_time_not_construction(tmp_path):
    """A switch that trips after the applier exists must still block."""
    broker = FakeBroker()
    ks = FakeKillSwitch(active=False, can_hold=True)
    applier = TrailingStopApplier(
        broker, kill_switch=ks, permission_path=permission_file(tmp_path, allowed=True),
    )
    first = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert first.sent is True

    ks.is_active = True
    ks._can_hold = False
    second = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2090.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert second.sent is False
    assert second.reason == "KILL_SWITCH_FORBIDS_HOLDING"
    assert len(broker.calls) == 1, "only the pre-trip modify should have been sent"


# ── trading permission ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_denied_trading_permission_blocks_the_modify(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker, permission_path=permission_file(tmp_path, allowed=False),
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "NO_STRATEGY_VALIDATED"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_risk_reducing_justification_does_not_bypass_permission(tmp_path):
    """Tightening a stop must NOT take trading_permission's risk_reducing bypass."""
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker,
        kill_switch=FakeKillSwitch(active=True, can_hold=True),
        permission_path=permission_file(tmp_path, allowed=False),
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
        risk_reducing_kill_switch_permitted=True,
    )
    assert decision.sent is False
    assert decision.reason == "NO_STRATEGY_VALIDATED"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_permission_is_read_at_call_time(tmp_path):
    """Revoking the evidence file stops subsequent modifies."""
    path = permission_file(tmp_path, allowed=True)
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=path)

    first = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert first.sent is True

    path.write_text(json.dumps({"version": 1, "strategies": {}}), encoding="utf-8")
    second = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2090.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert second.sent is False
    assert len(broker.calls) == 1


# ── monotonicity ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_long_stop_that_moves_away_from_the_existing_stop_is_not_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2050.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "STOP_WOULD_LOOSEN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_short_stop_that_moves_away_from_the_existing_stop_is_not_sent(tmp_path):
    """For a short, loosening means the stop RISES."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="SELL", current_price=2000.0,
        new_stop=2050.0, broker_stop=2030.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "STOP_WOULD_LOOSEN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_identical_stop_is_not_resent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "STOP_WOULD_LOOSEN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_tightening_long_stop_is_sent_with_correct_symbol_ticket_and_value(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=987654, side="BUY", current_price=2100.0,
        new_stop=2085.0, broker_stop=2070.0, strategy=VALIDATED,
    )
    assert decision.sent is True
    assert decision.reason == "APPLIED"
    assert decision.new_stop == 2085.0
    assert decision.previous_stop == 2070.0
    assert broker.calls == [{"ticket": 987654, "sl": 2085.0, "tp": None}]


@pytest.mark.asyncio
async def test_tightening_short_stop_is_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=7, side="SELL", current_price=2000.0,
        new_stop=2030.0, broker_stop=2050.0, strategy=VALIDATED,
    )
    assert decision.sent is True
    assert broker.calls == [{"ticket": 7, "sl": 2030.0, "tp": None}]


# ── broker constraints ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_stop_on_the_wrong_side_of_price_is_not_sent(tmp_path):
    """A long's stop above market would be rejected by the venue."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2150.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason in ("STOP_WRONG_SIDE_LONG", "STOP_TOO_CLOSE_LONG")
    assert broker.calls == []


@pytest.mark.asyncio
async def test_short_stop_below_market_is_not_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="SELL", current_price=2000.0,
        new_stop=1950.0, broker_stop=2050.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "STOP_WRONG_SIDE_SHORT"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_stop_inside_the_brokers_minimum_distance_is_not_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker, permission_path=permission_file(tmp_path, allowed=True),
        min_stop_distance=5.0,
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2098.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "STOP_TOO_CLOSE_LONG"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_stop_outside_the_minimum_distance_is_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker, permission_path=permission_file(tmp_path, allowed=True),
        min_stop_distance=5.0,
    )
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=2060.0, strategy=VALIDATED,
    )
    assert decision.sent is True


@pytest.mark.asyncio
async def test_non_finite_stop_is_not_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=float("nan"), broker_stop=2080.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "NO_STOP_COMPUTED"
    assert broker.calls == []


# ── the sl=0.0 sentinel ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_zero_sl_is_not_treated_as_existing_protection(tmp_path):
    """sl=0.0 means NO stop — a computed stop must still be allowed through."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2080.0, broker_stop=0.0, strategy=VALIDATED,
    )
    assert decision.sent is True
    assert decision.previous_stop is None, "0.0 must normalise to 'no stop'"
    assert broker.calls == [{"ticket": 42, "sl": 2080.0, "tp": None}]


def test_normalize_stop_treats_zero_and_nonfinite_as_absent():
    assert normalize_stop(0.0) is None
    assert normalize_stop(-1.0) is None
    assert normalize_stop(None) is None
    assert normalize_stop(float("nan")) is None
    assert normalize_stop(float("inf")) is None
    assert normalize_stop("nonsense") is None
    assert normalize_stop(2080.0) == 2080.0


@pytest.mark.asyncio
async def test_zero_computed_stop_is_never_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=0.0, broker_stop=2080.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "NO_STOP_COMPUTED"
    assert broker.calls == []


# ── broker failure handling ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_broker_rejection_leaves_the_previous_stop_unchanged(tmp_path):
    broker = FakeBroker(reject=True)
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2085.0, broker_stop=2070.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason.startswith("BROKER_REJECTED")
    assert decision.previous_stop == 2070.0
    assert decision.new_stop == 2085.0


@pytest.mark.asyncio
async def test_modify_exception_is_reported_not_swallowed_into_success(tmp_path):
    broker = FakeBroker(boom=True)
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=2100.0,
        new_stop=2085.0, broker_stop=2070.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason.startswith("MODIFY_ERROR")
    assert decision.previous_stop == 2070.0


# ── end-to-end over the real manager + apply_stops ────────────────────

@pytest.mark.asyncio
async def test_manager_computed_stop_reaches_the_broker(tmp_path):
    """A long in profit: the manager's ratchet becomes a real broker SL."""
    mgr = manager(tmp_path, "XAUUSD", entry=2000.0, side="BUY")
    mgr.config.activation_pct = 0.01
    mgr.config.trail_pct = 0.01

    assert mgr.update("XAUUSD", 2100.0) is None, "must not fire while in profit"
    computed = mgr.get_stop_price("XAUUSD")
    assert computed is not None and computed > 2000.0

    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        mgr, [pos(stop_loss=0.0)], strategy=VALIDATED, prices={"XAUUSD": 2100.0},
    )
    assert len(decisions) == 1
    assert decisions[0].sent is True
    assert broker.calls[0]["sl"] == computed
    assert broker.calls[0]["ticket"] == 42


@pytest.mark.asyncio
async def test_apply_stops_skips_positions_the_manager_does_not_track(tmp_path):
    mgr = manager(tmp_path, "XAUUSD", entry=2000.0)
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        mgr, [pos(symbol="EURUSD")], strategy=VALIDATED, prices={"EURUSD": 1.1},
    )
    assert decisions == []
    assert broker.calls == []


@pytest.mark.asyncio
async def test_apply_stops_respects_a_breached_holding_halt(tmp_path):
    """The whole gate chain, exercised through the real manager."""
    mgr = manager(tmp_path, "XAUUSD", entry=2000.0)
    mgr.config.activation_pct = 0.01
    mgr.config.trail_pct = 0.01
    mgr.update("XAUUSD", 2100.0)

    broker = FakeBroker()
    applier = TrailingStopApplier(
        broker,
        kill_switch=FakeKillSwitch(active=True, can_hold=False),
        permission_path=permission_file(tmp_path, allowed=True),
    )
    decisions = await applier.apply_stops(
        mgr, [pos(stop_loss=0.0)], strategy=VALIDATED, prices={"XAUUSD": 2100.0},
    )
    assert [d.sent for d in decisions] == [False]
    assert decisions[0].reason == "KILL_SWITCH_FORBIDS_HOLDING"
    assert broker.calls == []


# ── unknown side must fail closed, never default to BUY ──────────────

def side_less_pos(**kw: Any) -> Dict[str, Any]:
    """A live position carrying NEITHER `side` NOR `type` — direction unknown."""
    base = {"ticket": 42, "symbol": "XAUUSD", "stop_loss": 2030.0}
    base.update(kw)
    return base


class StubManager:
    """Stands in for TrailingStopManager with one fixed computed stop."""

    def __init__(self, stop: float, symbol: str = "XAUUSD") -> None:
        state = type("S", (), {"current_stop": stop})()
        self._positions = {symbol: state}


@pytest.mark.asyncio
async def test_position_with_no_side_and_no_type_sends_nothing_even_with_known_price(tmp_path):
    """An unmeasurable direction is a refusal to act, not a long."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2050.0), [side_less_pos()],
        strategy=VALIDATED, prices={"XAUUSD": 2000.0},
    )
    assert [d.sent for d in decisions] == [False]
    assert decisions[0].reason == "SIDE_UNKNOWN"
    assert broker.calls == [], "unknown side must never reach the broker"


@pytest.mark.asyncio
async def test_unknown_side_with_unknown_price_sends_nothing(tmp_path):
    """The exact fail-open: unknown side AND unknown price on a short."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2050.0), [side_less_pos(current_price=None)],
        strategy=VALIDATED,
    )
    assert [d.sent for d in decisions] == [False]
    assert decisions[0].reason == "SIDE_UNKNOWN"
    assert decisions[0].previous_stop == 2030.0, "previous stop must be reported intact"
    assert broker.calls == [], "stop must not be walked further into loss"


@pytest.mark.asyncio
async def test_apply_stop_rejects_explicitly_unknown_side(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side=None, current_price=2000.0,
        new_stop=2050.0, broker_stop=2030.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "SIDE_UNKNOWN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_flat_side_is_unknown_not_a_long(tmp_path):
    """PositionSide.FLAT is not a position with a stop."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="flat", current_price=2000.0,
        new_stop=2050.0, broker_stop=2030.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "SIDE_UNKNOWN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_raw_mt5_type_zero_is_a_long(tmp_path):
    """POSITION_TYPE_BUY is 0 — an earlier test mapped '1' to BUY and inverted it."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(1950.0), [{"ticket": 42, "symbol": "XAUUSD", "type": 0,
                               "stop_loss": 1900.0, "current_price": 2000.0}],
        strategy=VALIDATED,
    )
    # Long: 1950 < 1900? No — 1950 > 1900, so this is a tightening.
    assert decisions[0].sent is True
    assert broker.calls == [{"ticket": 42, "sl": 1950.0, "tp": None}]


@pytest.mark.asyncio
async def test_raw_mt5_type_one_is_a_short(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2015.0), [{"ticket": 42, "symbol": "XAUUSD", "type": 1,
                               "stop_loss": 2030.0, "current_price": 2000.0}],
        strategy=VALIDATED,
    )
    # A short's stop sits ABOVE market; 2015 < 2030 is a tightening.
    assert decisions[0].sent is True
    assert broker.calls == [{"ticket": 42, "sl": 2015.0, "tp": None}]


# ── unknown market price must fail closed ─────────────────────────────

@pytest.mark.asyncio
async def test_short_with_unknown_price_is_not_sent(tmp_path):
    """Without a price the side constraint cannot be checked, so we must not send."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="SELL", current_price=None,
        new_stop=1990.0, broker_stop=2030.0, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "MARKET_PRICE_UNKNOWN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_long_with_unknown_price_is_not_sent(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decision = await applier.apply_stop(
        symbol="XAUUSD", ticket=42, side="BUY", current_price=None,
        new_stop=2080.0, broker_stop=None, strategy=VALIDATED,
    )
    assert decision.sent is False
    assert decision.reason == "MARKET_PRICE_UNKNOWN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_position_without_current_price_attribute_is_not_sent(tmp_path):
    """apply_stops must not invent a price when the position has none."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2080.0), [{"ticket": 42, "symbol": "XAUUSD", "side": "long",
                               "stop_loss": 0.0}],
        strategy=VALIDATED,
    )
    assert [d.sent for d in decisions] == [False]
    assert decisions[0].reason == "MARKET_PRICE_UNKNOWN"
    assert broker.calls == []


# ── short monotonicity, preserved ────────────────────────────────────

@pytest.mark.asyncio
async def test_short_whose_stop_moves_up_is_not_sent(tmp_path):
    """For a short, up is away from profit — the move the guard exists to stop."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2050.0), [{"ticket": 42, "symbol": "XAUUSD", "side": "short",
                               "stop_loss": 2030.0, "current_price": 2000.0}],
        strategy=VALIDATED,
    )
    assert [d.sent for d in decisions] == [False]
    assert decisions[0].reason == "STOP_WOULD_LOOSEN"
    assert broker.calls == []


@pytest.mark.asyncio
async def test_known_short_tightening_is_sent_with_a_known_price(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2015.0), [{"ticket": 42, "symbol": "XAUUSD", "side": "short",
                               "stop_loss": 2030.0, "current_price": 2000.0}],
        strategy=VALIDATED,
    )
    assert decisions[0].sent is True
    assert broker.calls == [{"ticket": 42, "sl": 2015.0, "tp": None}]


@pytest.mark.asyncio
async def test_known_long_tightening_is_sent_with_a_known_price(tmp_path):
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2080.0), [{"ticket": 42, "symbol": "XAUUSD", "side": "long",
                               "stop_loss": 0.0, "current_price": 2100.0}],
        strategy=VALIDATED,
    )
    assert decisions[0].sent is True
    assert broker.calls == [{"ticket": 42, "sl": 2080.0, "tp": None}]


@pytest.mark.asyncio
async def test_zero_sl_sentinel_still_treated_as_no_protection(tmp_path):
    """Regression guard: the sentinel path must survive the side/price changes."""
    broker = FakeBroker()
    applier = TrailingStopApplier(broker, permission_path=permission_file(tmp_path, allowed=True))
    decisions = await applier.apply_stops(
        StubManager(2080.0), [{"ticket": 42, "symbol": "XAUUSD", "side": "long",
                               "sl": 0.0, "current_price": 2100.0}],
        strategy=VALIDATED,
    )
    assert decisions[0].sent is True
    assert decisions[0].previous_stop is None
    assert broker.calls == [{"ticket": 42, "sl": 2080.0, "tp": None}]