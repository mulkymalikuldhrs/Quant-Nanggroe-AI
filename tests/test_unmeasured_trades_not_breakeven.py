"""A trade whose P&L was never observed is not a trade that broke even.

Both analytics paths folded an absent P&L into `0.0` and then divided by the
resulting array. Since that array is the DENOMINATOR of the win rate, every
unobserved exit dragged the ratio down as if it had been measured and had
closed flat. Measured against the real journal's shape (358 measured rows, 364
unmeasured), the win rate read 0.177 instead of 0.500 -- understated by 32
points -- while `count_trades` claimed 364 exits that were never observed.

A closing bracket is not evidence. Only a real, finite number is.
"""

from __future__ import annotations

import numpy as np
import pytest

from quant_nanggroe.engine.analytics.metrics import compute_metrics

# A return series long enough to clear the `n < 2` guard. The trade stats
# under test are independent of its values.
RETURNS = np.array([0.001, 0.002] * 10)

MEASURED = [{"pnl": 10.0}] * 100 + [{"pnl": -10.0}] * 100   # wr 0.5, PF 1.0
UNMEASURED = [{"pnl": None}] * 364                          # never observed


def test_unobserved_exits_do_not_dilute_the_win_rate():
    """The load-bearing invariant: adding rows whose P&L was never observed
    must not change the win rate, because they are not evidence either way."""
    a = compute_metrics(RETURNS, trades=MEASURED)
    b = compute_metrics(RETURNS, trades=MEASURED + UNMEASURED)
    assert a.win_rate == 0.5
    assert b.win_rate == a.win_rate, (
        "unobserved exits moved the win rate -- they are being counted as "
        "trades that broke even"
    )
    assert b.profit_factor == a.profit_factor


def test_absent_pnl_key_is_also_unmeasured():
    """A missing key is not a measured zero. Before the fix `t.get("pnl", 0)`
    supplied the zero itself, so an absent key produced a fabricated flat."""
    trades = MEASURED + [{"entry": 1.0, "exit_price": 1.0} for _ in range(364)]
    assert compute_metrics(RETURNS, trades=trades).win_rate == 0.5


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), "0", None, True])
def test_non_measured_pnl_values_are_excluded(bad):
    """NaN and inf are not measurements either, and `True` is an int in
    Python -- without the bool guard a `pnl: True` would count as +1.0."""
    m = compute_metrics(RETURNS, trades=[{"pnl": 10.0}, {"pnl": -10.0}, {"pnl": bad}])
    assert m.win_rate == 0.5, f"{bad!r} was treated as a real P&L"
    # Two, not three. `count_trades` was `len(trades)`, so it counted a row
    # the win rate on the very same object excludes -- two denominators for
    # one population. A caller dividing a reported ratio by this count would
    # be right about the ratio and wrong about its share. The count is now
    # the population the ratio was actually computed over.
    assert m.count_trades == 2, (
        f"count_trades reported {m.count_trades}: the excluded row is not a "
        "measurement, so it is not a trade in the denominator either"
    )


def test_every_trade_unmeasured_renders_as_absent_not_zero():
    """0.0 is the WORST possible score -- 'measured, and lost every trade'.
    An absent measurement is not that, and must not wear that value."""
    m = compute_metrics(RETURNS, trades=UNMEASURED)
    assert m.win_rate is None
    assert m.profit_factor is None


def test_no_trades_renders_as_absent():
    """The pre-existing zero-trades guard must survive the change. This
    exists because the fix's own edit dropped the `else:` header and left its
    body running unconditionally -- which silently forced every result to
    None, including the correctly-computed ones. Only this test would have
    caught a regression there; the unmeasured tests all passed while broken."""
    assert compute_metrics(RETURNS, trades=None).win_rate is None
    assert compute_metrics(RETURNS, trades=[]).win_rate is None
    # A single measured trade must still be scored, not nulled.
    assert compute_metrics(RETURNS, trades=[{"pnl": 5.0}]).win_rate == 1.0


# --- the second analytics path ---------------------------------------------
#
# `risk/enhanced_analytics.py:performance_metrics` carried the identical
# defect AND a worse default: it initialised `win_rate = 0`, so an empty or
# entirely unmeasured trade list reported 0.0 -- the worst possible score
# rather than an absent measurement. Fixed together with the first path so the
# two cannot drift apart again.

from quant_nanggroe.engine.risk.enhanced_analytics import (
    EnhancedRiskAnalytics,
)

EQUITY = [1000.0 + 10.0 * i for i in range(40)]


def _enhanced(trades):
    return EnhancedRiskAnalytics().performance_metrics(EQUITY, trades)


def test_enhanced_analytics_ignores_unobserved_exits():
    a = _enhanced(MEASURED)
    b = _enhanced(MEASURED + UNMEASURED)
    assert a.win_rate == 0.5
    assert b.win_rate == a.win_rate, (
        "unobserved exits moved the win rate on the second analytics path too"
    )
    assert b.profit_factor == a.profit_factor


def test_enhanced_analytics_reports_absent_not_zero_with_no_trades():
    """The pre-fix default was `win_rate = 0`, which reads as 'measured, and
    lost every trade' -- the worst score, not an absent measurement."""
    m = _enhanced(None)
    assert m.win_rate is None, "a missing trade list must not score 0.0"
    assert m.profit_factor is None


def test_enhanced_analytics_reports_absent_when_every_trade_is_unmeasured():
    m = _enhanced(UNMEASURED)
    assert m.win_rate is None
    assert m.profit_factor is None


def test_enhanced_analytics_still_scores_a_real_trade():
    assert _enhanced([{"pnl": 5.0}]).win_rate == 1.0


def test_enhanced_analytics_treats_an_absent_pnl_key_as_unmeasured():
    """Mutation-proven gap, found by restoring the `.get("pnl", 0)` bug on
    this path and watching it survive.

    The other enhanced tests all pass `{"pnl": None}` -- a key that is PRESENT
    with a null value. A present null is caught by the isinstance check. An
    ABSENT key is a different path: pre-fix, `.get("pnl", 0)` supplied the zero
    itself, fabricating a flat close out of a trade that was never observed.
    Only the metrics.py tests covered that case, so the enhanced path had no
    test distinguishing it and the bug slipped through untouched.
    """
    trades = MEASURED + [{"entry": 1.0, "exit_price": 1.0} for _ in range(364)]
    assert _enhanced(trades).win_rate == 0.5, (
        "an absent pnl key was treated as a measured zero on the enhanced path"
    )

