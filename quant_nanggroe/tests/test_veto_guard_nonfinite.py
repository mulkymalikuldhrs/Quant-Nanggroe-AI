"""The governance veto must refuse an order when its limits are unmeasurable.

`GovernanceVetoGuard.check` compared three limits directly:

    if self._daily_pnl_pct        <= -self._max_daily_loss:   ...
    if self._weekly_pnl_pct       <= -self._max_weekly_loss:  ...
    if self._current_drawdown_pct >=  self._max_drawdown:     ...

Every one of those comparisons returns False when the left side is NaN, so a
single non-finite reading silently disabled all three vetoes and the guard
answered `allowed=True` on a book it could not measure.

This is the SAME defect already found and fixed twice in this codebase:

  * `RiskManager.check_trade`          (manager.py:708-724)
  * `RiskManager.can_modify_position`  (manager.py:1049-1059)

Both carry comments saying exactly this. `veto_guard.py` was missed, and the
idiom that feeds it does not protect it either: `float(x or 0.0)` leaves NaN
untouched, because `float('nan')` is truthy.

`ExecutionManager.execute_order` had the matching bug on the producer side -- a
bare `except: pass` left every limit at its default 0.0, which is
indistinguishable from a clean book. That is fixed too, and covered in
tests/test_em_risk_reads_fail_closed.py.

In-process only. The guard reads its limits from `risk.constants` and its inputs
from `update_pnl` / `update_drawdown`; it touches no broker, no network, and no
order.
"""
import math

import pytest

from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.risk.veto_guard import GovernanceVetoGuard

NON_FINITE = [float("nan"), float("inf"), float("-inf")]


def _order() -> Order:
    return Order(
        id="t-nonfinite",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.1,
        price=1.10,
    )


def _clean_guard() -> GovernanceVetoGuard:
    """A guard on a genuinely healthy book, so each case below is isolated.

    Without this control, every veto could be firing for the wrong reason --
    a broken limit constant, a kill switch -- and the suite would still be
    green while proving nothing.
    """
    g = GovernanceVetoGuard()
    g.update_pnl(0.0, 0.0)
    g.update_drawdown(0.01)
    return g


def test_a_clean_book_is_allowed():
    assert _clean_guard().check(_order()).allowed is True


@pytest.mark.parametrize("bad", NON_FINITE)
def test_non_finite_daily_pnl_vetoes(bad):
    g = _clean_guard()
    g.update_pnl(bad, 0.0)
    out = g.check(_order())
    assert out.allowed is False
    assert "Non-finite" in out.reason


@pytest.mark.parametrize("bad", NON_FINITE)
def test_non_finite_weekly_pnl_vetoes(bad):
    g = _clean_guard()
    g.update_pnl(0.0, bad)
    out = g.check(_order())
    assert out.allowed is False
    assert "Non-finite" in out.reason


@pytest.mark.parametrize("bad", NON_FINITE)
def test_non_finite_drawdown_vetoes(bad):
    g = _clean_guard()
    g.update_drawdown(bad)
    out = g.check(_order())
    assert out.allowed is False
    assert "Non-finite" in out.reason


def test_a_genuinely_breached_book_still_vetoes_with_its_own_reason():
    """The new guard must precede the real limits, not replace them."""
    g = _clean_guard()
    g.update_drawdown(0.99)  # MAX_DRAWDOWN_PCT is 10%
    out = g.check(_order())
    assert out.allowed is False
    assert "drawdown breached" in out.reason.lower()


def test_the_comparison_being_protected_really_is_false_for_nan():
    """Pin the arithmetic itself, so the guard cannot be 'optimised' away on
    the belief that NaN behaves like a large number. It does not."""
    assert not (math.nan >= 0.10)
    assert not (math.nan <= -0.05)
    assert math.isnan(math.nan)

def test_a_reduce_only_order_passes_an_active_kill_switch():
    """The switch must halt NEW risk, not veto its own flatten.

    `flatten_open_positions` closes through this guard while the switch is
    active. Without the order-level exemption, the guard refuses every close
    and the account stays exposed behind a "flattened" label.
    """
    g = _clean_guard()
    g.set_kill_switch_active(True)
    order = _order()
    order.metadata = {"reduce_only": True}

    out = g.check(order)

    assert out.allowed is True, out


def test_the_same_order_without_reduce_only_is_still_vetoed():
    """Negative control: the exemption must key on `reduce_only`, not exist
    unconditionally."""
    g = _clean_guard()
    g.set_kill_switch_active(True)

    out = g.check(_order())

    assert out.allowed is False
    assert "Kill switch" in out.reason
