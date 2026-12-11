"""Negative controls for the quick-veto open-position guard.

The check counts concurrent positions; it does not count trades for the day.
These cases pin the threshold and the honest reason string.
"""

from __future__ import annotations

from quant_nanggroe.engine.risk.quick_veto import quick_veto, quick_veto_dict

SAFE = {
    "symbol": "EURUSD",
    "direction": "BUY",
    "volume": 1.0,
    "price": 100.0,
    "account_equity": 100_000.0,
    "daily_pnl_pct": 0.0,
    "weekly_pnl_pct": 0.0,
    "current_drawdown_pct": 0.0,
}


def test_below_the_position_limit_is_allowed() -> None:
    vetoed, reason = quick_veto(**SAFE, open_positions_count=4, max_open_positions=5)
    assert vetoed is False
    assert reason == "OK"


def test_reaching_the_position_limit_is_vetoed() -> None:
    vetoed, reason = quick_veto(**SAFE, open_positions_count=5, max_open_positions=5)
    assert vetoed is True
    assert "Max open positions: 5 >= 5" in reason


def test_exceeding_the_position_limit_is_vetoed() -> None:
    vetoed, reason = quick_veto(**SAFE, open_positions_count=6, max_open_positions=5)
    assert vetoed is True
    assert "Max open positions: 6 >= 5" in reason


def test_zero_limit_vetoes_even_with_no_positions() -> None:
    vetoed, reason = quick_veto(**SAFE, open_positions_count=0, max_open_positions=0)
    assert vetoed is True
    assert "Max open positions: 0 >= 0" in reason


def test_dict_interface_uses_the_open_position_limit() -> None:
    payload = {**SAFE, "open_positions_count": 5, "max_open_positions": 5}
    vetoed, reason = quick_veto_dict(payload)
    assert vetoed is True
    assert "Max open positions" in reason
