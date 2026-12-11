"""`ExecutionManager.execute_order` must fail CLOSED on unreadable risk state.

Three defects, all on the risk-reading path in
`engine/execution/manager.py`.

1. `execute_order:236-252` — a bare `except: pass`. If reading
   `RiskManager.state` raised for any reason, every limit stayed at its default
   `0.0` — which is exactly what a clean book looks like. The veto downstream
   saw daily=0, weekly=0, drawdown=0 and allowed the order. The system could
   not tell "no losses" from "no measurement".

2. Same block — non-finite equity. `float(getattr(state, "current_equity", 0.0)
   or 0.0)` does not neutralise NaN, because `float('nan')` is truthy. NaN then
   failed the `if _cur_eq > 0` branch, so `ks_drawdown` silently stayed at 0.0,
   authoring a pristine book from a figure that did not exist.

3. `_run_guards:761` — the max-position guard read `current_equity` with no
   `try` at all. The exception escaped `execute_order` entirely, so a
   risk-state hiccup became an unhandled mid-order error instead of a clean
   refusal.

All three are the same defect already fixed in `RiskManager.check_trade`
(manager.py:708-724) and `can_modify_position` (manager.py:1049-1059), and in
`GovernanceVetoGuard.check`. These call sites were missed.

In-process only: stub RiskManager and stub broker. No network, no MT5. The
broker contract is `submit_order(order) -> Order` with `.status` set in place,
copied from `execution/brokers/paper.py`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pytest

from quant_nanggroe.engine.execution.base import (
    AccountInfo,
    Broker,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionInfo,
)
from quant_nanggroe.engine.execution.manager import ExecutionManager

NON_FINITE = [float("nan"), float("inf"), float("-inf")]


@pytest.fixture(autouse=True)
def _isolate_kill_switch_state(tmp_path, monkeypatch):
    """Keep every ExecutionManager in this module off the shared state file.

    `ExecutionManager.__init__` builds its own `KillSwitch()`, and
    `KillSwitch._ks_file` comes from `QNA_KILL_SWITCH_STATE_FILE`, which
    `configure_kill_switch_file()` sets process-wide. Any earlier test in the
    suite that calls it therefore points every LATER `KillSwitch()` at the
    repo's live `data/kill_switch_state.json` -- which holds an ACTIVE LEVEL_3
    halt, and whose escalation guard refuses to downgrade it.

    Measured: in a full deterministic run, `execute_order` recorded

        KILL_SWITCH_BLOCKED  level_3  daily=0.0 weekly=0.0 dd=0.0 vol=0.0

    -- every risk reading clean -- because a halt inherited from an unrelated
    earlier test leaked in. The control test
    `test_a_healthy_book_is_still_routed` ("a 1% drawdown against a 10% limit
    must route") then failed, in the full suite only, for a reason that has
    nothing to do with the fail-closed behaviour it exists to protect.

    This is the same isolation `tests/test_kill_switch_flatten.py` and
    `tests/test_kill_switch_session_flatten.py` already apply. A test about
    risk-READING must not also depend on the order of unrelated tests.

    The repo's real state file is deliberately NOT deleted or reset: a live halt
    on a money path is not a test fixture to clean up.
    """
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE",
                       str(tmp_path / "ks_state.json"))


@dataclass
class _State:
    peak_equity: float = 10_000.0
    current_equity: float = 10_000.0
    daily_pnl: float = 0.0
    weekly_pnl: float = 0.0


class _DrawdownMonitor:
    def __init__(self) -> None:
        self.updates: List[float] = []

    def update(self, equity: float) -> None:
        self.updates.append(equity)


class _RiskManager:
    """Minimal stand-in. `state` is public because the manager reads it."""

    def __init__(self, state: Any) -> None:
        self.state = state
        self.drawdown_monitor = _DrawdownMonitor()

    def check_trade(self, *a: Any, **kw: Any) -> Dict[str, Any]:
        """Downstream of the guards. These tests are about what the veto sees,
        so this only needs to say "approved" without touching state."""
        return {"verdict": "APPROVED", "approved": True}

    def check_total_concentration(self, book: Any, portfolio_value: float) -> Dict[str, Any]:
        return {"verdict": "APPROVED"}


class _ExplodingState:
    """The `current_equity` read raises; everything else is a plain record.

    Scoped deliberately. A `__getattr__` that raised for every attribute would
    also break `_run_guards`, which now handles the failure itself — so the
    order would be refused for the wrong reason and the test would pass while
    proving nothing about the fix under test.
    """

    peak_equity = 10_000.0
    daily_pnl = 0.0
    weekly_pnl = 0.0

    def __getattr__(self, name: str) -> float:
        if name == "current_equity":
            raise RuntimeError("risk state unavailable (current_equity)")
        raise AttributeError(name)


class _RecordingBroker(Broker):
    """Records submissions. If the veto fails open, this sees an order.

    Nothing reaches a network: every method is a stub, and the tests assert
    only on whether `submit_order` was reached at all.
    """

    def __init__(self) -> None:
        self.submitted: List[Order] = []

    @property
    def name(self) -> str:
        return "stub"

    async def connect(self) -> bool:
        return True

    async def disconnect(self) -> None:
        return None

    def is_connected(self) -> bool:
        return True

    async def submit_order(self, order: Order) -> Order:
        self.submitted.append(order)
        order.status = OrderStatus.FILLED
        return order

    async def cancel_order(self, order_id: str) -> bool:
        return True

    def get_price(self, symbol: str) -> float:
        return 1.10

    def get_account(self) -> AccountInfo:
        raise NotImplementedError("not used by these tests")

    def get_order(self, order_id: str) -> Optional[Order]:
        return None

    async def get_positions(self) -> List[PositionInfo]:
        # Must be a coroutine: `execute_order` awaits this. A plain list makes
        # the manager log "position query failed" and block the order, which
        # would make every test below pass for the wrong reason.
        return []


def _order() -> Order:
    return Order(
        id="t-em",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.1,
        price=1.10,
    )


def _wire(state: Any) -> tuple[ExecutionManager, _RecordingBroker]:
    broker = _RecordingBroker()
    mgr = ExecutionManager()
    mgr.add_broker(broker)
    mgr.set_risk_manager(_RiskManager(state))
    # The liquidity guard fails closed with no OHLCV provider registered,
    # blocking every order before the risk-read path under test is reached.
    # Stub it at the seam; liquidity admission has its own coverage.
    mgr._liquidity_guard.check = lambda order: {"allowed": True, "reason": "stubbed in test"}
    return mgr, broker


def _veto(mgr: ExecutionManager) -> Any:
    """The governance veto's view, which is what the fix actually moves."""
    return mgr._governance_veto  # noqa: SLF001


@pytest.mark.parametrize("bad", NON_FINITE)
async def test_non_finite_equity_fails_closed(bad):
    """The order must be refused, not routed on a fabricated 0.0 drawdown."""
    mgr, broker = _wire(_State(peak_equity=10_000.0, current_equity=bad))

    await mgr.execute_order(_order())

    assert broker.submitted == [], "an unmeasurable book authorised a real order"
    assert _veto(mgr)._current_drawdown_pct >= 0.10, (  # noqa: SLF001
        f"expected a breached drawdown reading, got "
        f"{_veto(mgr)._current_drawdown_pct!r} -- this is the fail-open"  # noqa: SLF001
    )


async def test_unreadable_risk_state_fails_closed():
    """The old `except: pass` left every limit at 0.0, which reads as clean."""
    mgr, broker = _wire(_ExplodingState())

    await mgr.execute_order(_order())

    assert broker.submitted == [], "an unreadable book authorised a real order"
    veto = _veto(mgr)
    # -inf must read as a total loss, not as "no loss recorded".
    assert veto._daily_pnl_pct <= -0.0  # noqa: SLF001
    assert veto._weekly_pnl_pct <= -0.0  # noqa: SLF001
    assert veto._current_drawdown_pct >= 0.10  # noqa: SLF001


async def test_an_unreadable_equity_does_not_raise_out_of_execute_order():
    """Defect 3: the max-position guard used to let the exception escape.

    The caller should get a clean refusal, not a mid-order AttributeError or
    RuntimeError from inside the manager.
    """
    mgr, broker = _wire(_ExplodingState())

    result = await mgr.execute_order(_order())  # must not raise

    assert result is None, "expected a refusal, got a fill"
    assert broker.submitted == []


async def test_a_healthy_book_is_still_routed():
    """Control: fail-closed must not have become fail-always."""
    mgr, broker = _wire(_State(peak_equity=10_000.0, current_equity=9_900.0))

    await mgr.execute_order(_order())

    assert len(broker.submitted) == 1, "a 1% drawdown against a 10% limit must route"


async def test_a_real_breach_is_still_refused():
    """A genuine 50% drawdown must be vetoed, and measured as 50%."""
    mgr, broker = _wire(_State(peak_equity=10_000.0, current_equity=5_000.0))

    await mgr.execute_order(_order())

    assert broker.submitted == []
    assert math.isclose(_veto(mgr)._current_drawdown_pct, 0.5, rel_tol=1e-9)  # noqa: SLF001