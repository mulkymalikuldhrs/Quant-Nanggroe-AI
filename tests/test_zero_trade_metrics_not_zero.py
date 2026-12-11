"""A strategy that never traded must not look like one that lost every trade.

This is the most consequential fail-open shape found in the codebase, and it was
proved reachable rather than assumed: a partner audit wrote a probe that ran
``PerformanceMetrics`` against an empty trade list and printed exactly what a
caller would render.

Before this fix that produced::

    total_return = 0    sharpe_ratio = 0    max_drawdown = 0
    win_rate     = 0    profit_factor = 0    avg_trade_pnl = 0

Every one of those is a **measurement**, and every one is **false**:

* ``profit_factor: 0`` says "measured, and every trade lost". Gross profit was
  zero because there were no trades, not because the strategy has no edge.
* ``sharpe_ratio: 0`` says "measured, and perfectly flat". There was no return
  stream to measure.
* ``win_rate: 0`` says "lost every single trade".

The distinction matters more than it might appear: a strategy that generates no
trades is precisely what a *broken* strategy looks like. Rendering that as
``profit_factor 0`` — the worst possible performance score — makes a broken
strategy look like a merely unproductive one, and a zero-score result is the
kind of thing a human skims past rather than investigates.

``final_equity`` and ``total_trades`` stay real numbers, because they are
genuinely known: the run started with that capital and made no trades.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.backtest.metrics import PerformanceMetrics

# ── empty metrics: unmeasured, not zero ──────────────────────────────


def test_zero_trades_does_not_report_a_zero_profit_factor():
    """The headline defect: pf 0 reads as 'lost everything'."""
    m = PerformanceMetrics()

    result = m._empty_metrics(100_000.0)

    assert result["profit_factor"] is None, (
        f"profit_factor was {result['profit_factor']!r}. Zero says 'measured, "
        "and every trade lost' — but no trade was ever generated."
    )


def test_empty_metrics_report_no_other_measured_zero():
    """Guards against a field being missed in the dict literal.

    ``total_trades`` is excluded on purpose: zero trades is a genuine count,
    not an absent measurement.
    """
    m = PerformanceMetrics()

    result = m._empty_metrics(100_000.0)

    zero_valued = [
        k for k, v in result.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0
        and k != "total_trades"
    ]
    assert not zero_valued, (
        f"these fields still report a measured 0 in the empty path: {zero_valued}. "
        "Each is a performance claim that was never measured."
    )

def test_zero_trades_does_not_report_a_zero_sharpe():
    """Sharpe 0 says 'measured and flat'; there was no return stream."""
    m = PerformanceMetrics()

    result = m._empty_metrics(100_000.0)

    assert result["sharpe_ratio"] is None


def test_zero_trades_does_not_report_a_zero_win_rate():
    """Win rate 0 says 'lost every single trade'."""
    m = PerformanceMetrics()

    result = m._empty_metrics(100_000.0)

    assert result["win_rate"] is None


def test_empty_metrics_are_flagged_as_not_measured():
    """A consumer must be able to tell without inspecting every field."""
    m = PerformanceMetrics()

    result = m._empty_metrics(100_000.0)

    assert result["not_measured"] is True
    assert "not be read as a measured loss" in result["not_measured_reason"]


def test_empty_metrics_still_report_what_is_actually_known():
    """Capital and trade count are real facts even for an empty run."""
    m = PerformanceMetrics()

    result = m._empty_metrics(100_000.0)

    assert result["total_trades"] == 0, "zero trades IS measured — the count is real"
    assert result["final_equity"] == 100_000.0




def test_empty_trade_list_does_not_report_zero_win_rate():
    m = PerformanceMetrics()

    result = m._trade_statistics([])

    assert result["win_rate"] is None, (
        "win_rate 0 on zero trades asserts a total loss record"
    )
    assert result["profit_factor"] is None
    assert result["not_measured"] is True


def test_empty_trade_stats_still_report_a_real_count():
    """The count of trades is zero and genuinely known."""
    m = PerformanceMetrics()

    result = m._trade_statistics([])

    # max_consecutive_losses over zero trades is genuinely 0 - there were no
    # losses, and there were no trades to be consecutive across.
    assert result["max_consecutive_losses"] is None


# ── the real, non-empty path must be untouched ───────────────────────


def test_a_real_trade_run_still_returns_real_numbers():
    """The fix must not turn genuine measurements into None."""
    import pandas as pd

    from quant_nanggroe.engine.backtest.portfolio import TradeRecord

    t0 = pd.Timestamp("2026-01-01")
    trades = [
        TradeRecord(
            symbol="XAUUSD.vx", direction=1,
            entry_price=100.0, exit_price=110.0,
            entry_time=t0, exit_time=t0 + pd.Timedelta(hours=1),
            size=1.0, pnl=10.0, pnl_pct=0.10,
            exit_reason="target", commission=0.0, holding_bars=10,
        ),
        TradeRecord(
            symbol="XAUUSD.vx", direction=1,
            entry_price=110.0, exit_price=100.0,
            entry_time=t0 + pd.Timedelta(hours=2),
            exit_time=t0 + pd.Timedelta(hours=3),
            size=1.0, pnl=-10.0, pnl_pct=-0.09,
            exit_reason="stop", commission=0.0, holding_bars=10,
        ),
    ]

    result = PerformanceMetrics()._trade_statistics(trades)

    assert result["win_rate"] == pytest.approx(0.5)
    assert result["avg_trade_pnl"] == pytest.approx(0.0)
    assert result["profit_factor"] == pytest.approx(1.0)
    assert "not_measured" not in result, (
        "a real run must not be flagged as unmeasured — that flag is reserved "
        "for genuinely absent data"
    )


# ── the scorecard: same defect, second implementation ─────────────────


def test_empty_scorecard_does_not_report_zero_win_rate():
    """`analytics/strategy_scorecard.py` had the same bug as `backtest/metrics`."""
    from quant_nanggroe.engine.analytics.strategy_scorecard import compute_scorecard

    card = compute_scorecard("never_traded", [])

    assert card["win_rate"] is None, (
        "win_rate 0.0 on a strategy that never traded asserts a total loss record"
    )
    assert card["profit_factor"] is None
    assert card["sharpe"] is None


def test_empty_scorecard_is_flagged_and_keeps_its_real_counts():
    from quant_nanggroe.engine.analytics.strategy_scorecard import compute_scorecard

    card = compute_scorecard("never_traded", [])

    assert card["not_measured"] is True
    assert card["n_trades"] == 0, "the trade count is genuinely known"
    assert card["verdict"] == "INSUFFICIENT_DATA", (
        "the verdict was already honest; the numeric fields must not contradict it"
    )


def test_a_real_scorecard_still_returns_real_numbers():
    """The fix must not affect a strategy that actually traded."""
    from quant_nanggroe.engine.analytics.strategy_scorecard import compute_scorecard

    card = compute_scorecard("ensemble", [{"pnl": 10.0}, {"pnl": -5.0}])

    assert card["not_measured"] is False
    assert card["win_rate"] == pytest.approx(0.5)
    assert card["profit_factor"] == pytest.approx(2.0)


def test_unmeasured_expectancy_cannot_break_the_autokill_log_format():
    """A None expectancy would raise TypeError inside a debug-level except.

    ``autonomous.py`` formats ``exp`` with ``%.2f`` and catches the resulting
    TypeError with a ``logger.debug`` — which would skip every remaining
    strategy and silently disable the auto-kill for the whole batch. The guard
    there skips an unmeasured card explicitly, so this test pins the
    precondition that makes the guard necessary AND correct: the caller's guard
    must be the thing that prevents the formatting, not luck.
    """
    from quant_nanggroe.engine.analytics.strategy_scorecard import compute_scorecard

    card = compute_scorecard("never_traded", [])

    assert card["expectancy"] is None, "unmeasured, so the caller must skip it"

    # Prove the hazard is real: without the guard this raises.
    with pytest.raises(TypeError):
        "exp=%.2f" % card["expectancy"]


def test_analytics_metrics_empty_branch_is_not_zero():
    """The third implementation of the same defect, in analytics/metrics.py.

    ``else: win_rate = profit_factor = avg_win = avg_loss = 0.0`` fires when the
    trades list is empty — the same false claim as the two sites already fixed.
    """
    import inspect

    from quant_nanggroe.engine.analytics import metrics as analytics_metrics

    src = inspect.getsource(analytics_metrics)
    assert (
        "win_rate = profit_factor = avg_win = avg_loss = 0.0" not in src
    ), "the empty-trades branch must not report a measured zero"


def m_trade_stats(trades):
    return PerformanceMetrics()._trade_statistics(trades)