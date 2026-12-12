"""QNA had a configured time exit and no time exit.

`PROFILES` in engine/risk/trading_profile.py has carried `max_hold_hours` for
every profile since the table was written, `compute_sl_tp()` returned it, and
the caller at autonomous.py unpacked only `(sl, tp)` and dropped the rest of
the dict. Nothing consumed the value: the only live exits were the broker's own
SL/TP and the software trailing stop.

Holding time is not tracked in-process — `TrailingStopState`, the connector
`Position` dataclass and `_position_tracker` all lack a timestamp — so the
budget has to be measured against broker truth (MT5 position `time`).

These tests pin the wiring and, more importantly, the refusal to guess: a
fabricated hold time would close a position that was opened a minute ago.
"""

from __future__ import annotations

import time
import types

import pytest

from quant_nanggroe.engine.risk.trading_profile import (
    detect_profile,
    max_hold_hours_for,
)

# ── the config that was already there ───────────────────────────────


@pytest.mark.parametrize("tf", ["M15", "M5", "H1", "H4", "D1", "W1"])
def test_every_timeframe_resolves_a_positive_budget(tf):
    hours = max_hold_hours_for(tf)
    assert hours > 0, f"{tf} has a non-positive time budget ({hours})"


def test_budget_comes_from_the_profile_table():
    for tf in ("M15", "H1", "D1"):
        assert max_hold_hours_for(tf) == detect_profile(tf).max_hold_hours


def test_compute_sl_tp_still_reports_the_budget():
    """It always did; the point is that a consumer now exists."""
    from quant_nanggroe.engine.risk.trading_profile import compute_sl_tp

    out = compute_sl_tp("buy", 1.0870, atr_value=0.0010)
    assert "max_hold_hours" in out
    assert out["max_hold_hours"] > 0


# ── the check itself ────────────────────────────────────────────────


class _Pos:
    def __init__(self, symbol, hours_ago, volume=0.10, ticket=1):
        self.symbol = symbol
        self.volume = volume
        self.ticket = ticket
        self.type = 0  # POSITION_TYPE_BUY
        self.time = time.time() - hours_ago * 3600


class _MT5:
    def __init__(self, positions):
        self._p = list(positions)

    def positions_get(self):
        return list(self._p)


def _agent(mt5=None, budget=24.0):
    """A minimal stand-in exposing what _positions_past_max_hold touches."""
    agent = types.SimpleNamespace()
    agent._em = types.SimpleNamespace(
        get_mt5_connector=lambda: mt5
    ) if mt5 is not None else types.SimpleNamespace(get_mt5_connector=lambda: None)
    agent._max_hold_enabled = budget
    agent._positions_past_max_hold = (
        __import__(
            "quant_nanggroe.engine.agentic.autonomous", fromlist=["x"]
        ).AutonomousPipeline._positions_past_max_hold.__get__(agent)
    )
    return agent


def test_a_position_past_its_budget_is_reported():
    mt5 = _MT5([_Pos("EURUSD.vx", hours_ago=30)])
    agent = _agent(mt5, budget=24.0)
    found = agent._positions_past_max_hold("EURUSD.vx", "H1")
    assert found is not None, "a 30h position under a 24h budget was not detected"
    held_h, ticket, volume = found
    assert 29 < held_h < 31
    assert ticket == 1
    assert volume == 0.10


def test_a_fresh_position_is_left_alone():
    mt5 = _MT5([_Pos("EURUSD.vx", hours_ago=0.5)])
    agent = _agent(mt5, budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_a_position_exactly_at_the_boundary_fires():
    mt5 = _MT5([_Pos("EURUSD.vx", hours_ago=24.5)])
    agent = _agent(mt5, budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is not None


def test_no_open_position_means_no_exit():
    agent = _agent(_MT5([]), budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_unreachable_broker_means_no_exit_not_a_guess():
    """A fabricated hold time would close a position opened a minute ago."""
    agent = _agent(None, budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_a_disabled_budget_means_no_exit():
    mt5 = _MT5([_Pos("EURUSD.vx", hours_ago=9999)])
    agent = _agent(mt5, budget=0.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_a_position_without_a_timestamp_is_skipped():
    """MT5 can report time=0. Guessing its age would close a live position."""
    p = _Pos("EURUSD.vx", hours_ago=1)
    p.time = 0
    agent = _agent(_MT5([p]), budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_a_broker_error_means_no_exit():
    class _Broken(_MT5):
        def positions_get(self):
            raise RuntimeError("terminal disconnected")

    agent = _agent(_Broken([]), budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_another_symbol_is_not_closed():
    mt5 = _MT5([_Pos("XAUUSD.vx", hours_ago=99)])
    agent = _agent(mt5, budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", "H1") is None


def test_the_timeframe_decides_the_budget():
    """A scalp budget is hours; a swing budget is days."""
    scalp_tf, swing_tf = "M15", "D1"
    assert max_hold_hours_for(scalp_tf) < max_hold_hours_for(swing_tf)

    # A 6h-old position: stale for scalp, fine for swing.
    mt5 = _MT5([_Pos("EURUSD.vx", hours_ago=6)])
    agent = _agent(mt5, budget=24.0)
    assert agent._positions_past_max_hold("EURUSD.vx", scalp_tf) is not None
    assert agent._positions_past_max_hold("EURUSD.vx", swing_tf) is None
