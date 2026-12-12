"""Guards for the strategy campaign evaluator.

The campaign's PF and Sharpe numbers are only comparable across strategies if
every run charges the same, declared cost. A loop-local commission constant
silently diverged from the module constant once; this test makes the divergence
a failure instead of a footnote.
"""

from __future__ import annotations

import pandas as pd
import pytest

from scripts import audit_all_strategies as audit


def _flat_market(bars: int = 8) -> tuple[pd.DataFrame, pd.DataFrame]:
    index = pd.date_range("2024-01-01", periods=bars, freq="D")
    prices = pd.DataFrame(
        {
            "open": [100.0] * bars,
            "high": [101.0] * bars,
            "low": [99.0] * bars,
            "close": [100.0] * bars,
            "volume": [1_000.0] * bars,
        },
        index=index,
    )
    # Signal at bar i is acted on at bar i+1. One entry, then flat.
    signals = pd.DataFrame({"btc": [0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, index=index)
    return prices, signals


def test_run_backtest_charges_the_declared_commission_rate(monkeypatch):
    prices, signals = _flat_market()

    monkeypatch.setattr(audit, "COMMISSION_RATE", 0.0)
    free = audit.run_backtest(prices, signals)

    monkeypatch.setattr(audit, "COMMISSION_RATE", 0.0002)
    charged = audit.run_backtest(prices, signals)

    assert free["total_trades"] == 1
    assert charged["total_trades"] == 1
    assert sum(t.commission for t in free["trades"]) == pytest.approx(0.0)
    assert sum(t.commission for t in charged["trades"]) > 0
    # Higher cost must reduce net PnL, never leave it unchanged.
    assert charged["metrics"]["net_pnl"] < free["metrics"]["net_pnl"]
    # AuditTrade.pnl is already net of commissions; metrics must not subtract again.
    assert charged["metrics"]["net_pnl"] == pytest.approx(
        sum(t.pnl for t in charged["trades"])
    )


def test_declared_commission_rate_is_the_crypto_taker_rate():
    assert audit.COMMISSION_RATE == 0.0002
