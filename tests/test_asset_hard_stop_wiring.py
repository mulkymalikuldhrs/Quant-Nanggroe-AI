"""The declared per-asset ATR hard stop must actually be able to close.

`RiskManager.check_asset_risk` carried the 3x-ATR hard stop from entry (and a
tightening-only trailing stop) with zero callers. The pipeline now observes it
every cycle from broker truth. These controls pin both directions.

Negative controls:
  * a position inside its stop is left alone;
  * a trailing update can only tighten — a later, less advanced price cannot
    restore a wider stop.
"""
from __future__ import annotations

import types

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
from quant_nanggroe.engine.persistence import MemoryBackend
from quant_nanggroe.engine.risk.manager import RiskManager


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks.json"))
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")


def _pipeline(rm, positions):
    pipe = object.__new__(AutonomousPipeline)
    pipe._em = types.SimpleNamespace(_risk_manager=rm)
    pipe._open_positions_broker_truth = lambda symbol: list(positions)
    return pipe


def _pos(side, entry, current, symbol="XAUUSD"):
    return {
        "ticket": 1, "symbol": symbol, "side": side,
        "entry_price": entry, "current_price": current,
        "stop_price": 0.0, "volume": 0.1,
    }


def test_a_long_beyond_three_atr_is_closed_with_a_sell():
    rm = RiskManager(initial_equity=10_000.0, persistence=MemoryBackend())
    pipe = _pipeline(rm, [_pos("buy", entry=100.0, current=96.0)])

    hit = pipe._asset_hard_stop_violation("XAUUSD", atr=1.0, current_price=96.0)

    assert hit is not None
    side, why = hit
    assert side == "sell"
    assert why.startswith("HARD_STOP")


def test_a_short_beyond_three_atr_is_closed_with_a_buy():
    rm = RiskManager(initial_equity=10_000.0, persistence=MemoryBackend())
    pipe = _pipeline(rm, [_pos("sell", entry=100.0, current=104.0)])

    hit = pipe._asset_hard_stop_violation("XAUUSD", atr=1.0, current_price=104.0)

    assert hit is not None and hit[0] == "buy"


def test_a_position_inside_its_stop_is_left_alone():
    rm = RiskManager(initial_equity=10_000.0, persistence=MemoryBackend())
    pipe = _pipeline(rm, [_pos("buy", entry=100.0, current=99.0)])

    assert pipe._asset_hard_stop_violation("XAUUSD", atr=1.0, current_price=99.0) is None

    # Unmeasurable inputs must not fabricate a close either.
    assert pipe._asset_hard_stop_violation("XAUUSD", atr=0.0, current_price=99.0) is None
    assert pipe._asset_hard_stop_violation("XAUUSD", atr=1.0, current_price=0.0) is None


def test_the_hard_stop_can_tighten_but_never_widen():
    rm = RiskManager(initial_equity=10_000.0, persistence=MemoryBackend())
    pipe = _pipeline(rm, [_pos("buy", entry=100.0, current=105.0)])
    pipe._asset_hard_stop_violation("XAUUSD", atr=1.0, current_price=105.0)
    assert rm._hard_stops["XAUUSD"]["stop_price"] == pytest.approx(102.0)

    # A stale lower print must not widen 102 back to 101.
    pipe._asset_hard_stop_violation("XAUUSD", atr=1.0, current_price=104.0)
    assert rm._hard_stops["XAUUSD"]["stop_price"] == pytest.approx(102.0)
