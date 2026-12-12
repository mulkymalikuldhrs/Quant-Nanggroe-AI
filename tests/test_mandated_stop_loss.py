"""A mandated stop-loss must actually reach the broker.

``ConstitutionalRiskGuard`` computed a 2% stop when the caller supplied none,
recorded it on ``result.stop_loss_required``, and appended a warning reading
"Stop-loss not set — enforced at 2.0%" — then **continued and approved**.

Nothing read the field. It was not even present in the dict ``evaluate()``
returns. ``api/routes/brokers.py`` built an ``Order`` without a stop, so
``Order.stop_price`` stayed ``None`` and ``mt5_adapter`` handed the broker a
naked position. The operator saw APPROVED and a reassuring warning; the position
had no floor.

The requirement was computed, reported, and dropped. These tests pin the whole
chain:

  1. the guard reports the mandate as usable data (``stop_loss_required_pct``),
  2. ``check_trade`` forwards it to its caller,
  3. ``ExecutionManager.execute_order`` applies it to the order before
     submission, deriving the stop price from entry and side,
  4. it refuses rather than guessing when the stop price cannot be measured.

No test here reaches a broker. The risk manager and broker are fakes; the
paper broker is never asked to connect to anything.
"""

from __future__ import annotations

import asyncio

import pytest

from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.execution.manager import ExecutionManager
from quant_nanggroe.engine.risk.checks import (
    MANDATORY_STOP_LOSS_PCT,
    ConstitutionalRiskGuard,
    PortfolioSnapshot,
    TradeAction,
    TradeRequest,
)

# ── 1. the guard reports the mandate ──────────────────────────────────


def test_guard_reports_the_mandated_stop_as_usable_data():
    """The mandate must be reachable by whoever has to apply it."""
    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0, cash=100_000.0)

    result = guard.evaluate(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.001,
        entry=1.10,
        stop_loss=0.0,
        account_balance=100_000.0,
    )

    assert result["verdict"] == "APPROVED", result
    assert result["stop_loss_required_pct"] == MANDATORY_STOP_LOSS_PCT, (
        "the mandated stop was dropped again — a caller cannot apply what it "
        f"cannot read; got {result.get('stop_loss_required_pct')!r}"
    )


def test_guard_does_not_claim_to_enforce_what_it_did_not():
    """"enforced" was false: no stop was applied at approval time."""
    guard = ConstitutionalRiskGuard()

    result = guard.evaluate(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.001,
        entry=1.10,
        stop_loss=0.0,
        account_balance=100_000.0,
    )

    warnings = " ".join(result["warnings"])
    assert "enforced at" not in warnings, (
        "the guard still claims to have enforced the stop; it has not — the "
        f"order boundary does that, and the message must say so: {warnings!r}"
    )


def test_a_caller_supplied_stop_is_not_overridden():
    """An explicit stop must be respected, not replaced by the mandate."""
    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0, cash=100_000.0)

    request = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=0.01,
        price=1.10,
        stop_loss_pct=0.5,
    )
    result = guard.check_trade(request, portfolio)

    assert result.stop_loss_required_pct is None, (
        "a mandate was raised even though the caller supplied a 0.5% stop"
    )


# ── 2. check_trade forwards the mandate ───────────────────────────────


def test_check_trade_forwards_the_mandate_to_its_caller():
    """RiskManager.check_trade returns ``**result``; the field must survive."""
    from quant_nanggroe.engine.risk.manager import RiskManager

    rm = RiskManager()
    verdict = rm.check_trade(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.01,
        entry=1.10,
        stop_loss=0.0,
        account_balance=100_000.0,
        risk_reducing=False,
    )

    # Whatever the verdict, a mandate must be present as data or absent as None —
    # never a string, and never silently dropped on the approve path.
    if verdict.get("verdict") == "APPROVED":
        assert "stop_loss_required_pct" in verdict, (
            f"approved without forwarding the mandate: {sorted(verdict)}"
        )
    assert isinstance(
        verdict.get("stop_loss_required_pct", None), (float, type(None))
    ), verdict.get("stop_loss_required_pct")


# ── 3. the order boundary applies it ─────────────────────────────────


class _StubAccount:
    def __init__(self, balance: float = 100_000.0) -> None:
        self.balance = balance
        self.equity = balance


class _RecordingBroker:
    """Captures the order that would have reached a broker."""

    def __init__(self) -> None:
        self.submitted: Order | None = None
        self.positions = []

    async def get_account(self):
        return _StubAccount()

    async def submit_order(self, order: Order):
        self.submitted = order
        order.status = order.status.FILLED
        return order

    async def get_positions(self):
        return list(self.positions)

    async def close(self):
        return None

    is_connected = True


class _MandatingRiskManager:
    """Stands in for RiskManager: approves, and demands a 2% stop."""

    def __init__(self, stop_pct: float | None = MANDATORY_STOP_LOSS_PCT) -> None:
        self._stop_pct = stop_pct

    class _State:
        """ExecutionManager reads state.current_equity for the size guard."""

        current_equity = 100_000.0
        peak_equity = 100_000.0

    state = _State()

    def check_trade(self, **kwargs):
        return {

            "verdict": "APPROVED",
            "reason": "stub",
            "failed_checkpoints": [],
            "stop_loss_required_pct": self._stop_pct,
        }

    def check_total_concentration(self, book, portfolio_value):
        return {"verdict": "APPROVED"}


def _manager_with(risk_manager) -> tuple[ExecutionManager, _RecordingBroker]:
    broker = _RecordingBroker()
    em = ExecutionManager()
    em._risk_manager = risk_manager
    # REAL-ONLY mode refuses a paper fallback, so _select_broker raises unless
    # a connected broker is registered under the name EURUSD prefers.
    em._brokers["mt5"] = broker
    # The liquidity guard fails closed when no OHLCV provider is registered
    # ("No providers registered for forex"), blocking every order before the
    # mandated-stop path is reached. This module tests stop application, not
    # liquidity admission — stub the guard at the seam, as `_sync_realized_pnl`
    # is stubbed in tests/test_mandated_stop_veto_is_actually_a_refusal.py.
    em._liquidity_guard.check = lambda order: {"allowed": True, "reason": "stubbed in test"}
    return em, broker


def _order(**overrides) -> Order:
    fields = dict(
        id="test-stop-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.1000,
    )
    fields.update(overrides)
    return Order(**fields)


def test_mandated_stop_is_applied_before_the_order_is_submitted():
    """The core fix: a BUY at 1.1000 gets a stop 2% below it."""
    em, broker = _manager_with(_MandatingRiskManager())

    asyncio.run(em.execute_order(_order()))

    assert broker.submitted is not None, "order was never submitted"
    stop = broker.submitted.stop_loss
    assert stop is not None, (
        "the order reached the broker with no stop — the mandate was computed, "
        "reported, and dropped, exactly as before"
    )
    expected = 1.1000 * (1 - MANDATORY_STOP_LOSS_PCT / 100.0)
    assert stop == pytest.approx(expected, abs=1e-9), (
        f"stop {stop} should be {expected} (entry minus 2%)"
    )
    assert broker.submitted.stop_price == pytest.approx(expected, abs=1e-9), (
        "the broker-facing stop_price trigger was not carried either"
    )


def test_sell_side_gets_its_stop_above_the_entry():
    """A SELL's stop must sit above entry, not below."""
    em, broker = _manager_with(_MandatingRiskManager())

    asyncio.run(em.execute_order(_order(side=OrderSide.SELL)))

    assert broker.submitted is not None
    expected = 1.1000 * (1 + MANDATORY_STOP_LOSS_PCT / 100.0)
    assert broker.submitted.stop_loss == pytest.approx(expected, abs=1e-9), (
        f"a SELL stop at {broker.submitted.stop_loss} is on the wrong side"
    )


def test_an_existing_stop_is_not_overwritten():
    """An explicit stop is the caller's decision and must survive."""
    em, broker = _manager_with(_MandatingRiskManager(stop_pct=None))
    order = _order(stop_loss=1.0500)

    asyncio.run(em.execute_order(order))

    assert broker.submitted is not None
    assert broker.submitted.stop_loss == pytest.approx(1.0500, abs=1e-9)


# ── 4. refuse rather than guess ──────────────────────────────────────


def test_unpriceable_mandate_refuses_instead_of_fabricating_a_stop():
    """No entry price means no measurable stop distance — refuse."""
    em, broker = _manager_with(_MandatingRiskManager())

    fill = asyncio.run(em.execute_order(_order(price=None)))

    assert fill is None, "an order with no measurable stop distance was sent"
    assert broker.submitted is None, "a naked order reached the broker"


def test_a_reduce_only_close_is_not_given_a_mandated_stop():
    """Closing a position needs no stop; mandating one would be wrong."""
    import types

    em, broker = _manager_with(_MandatingRiskManager())
    broker.positions = [
        types.SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.01)
    ]

    asyncio.run(
        em.execute_order(
            _order(side=OrderSide.SELL, metadata={"reduce_only": True})
        )
    )

    assert broker.submitted is not None, "a reduce-only order was wrongly refused"
    assert broker.submitted.stop_loss is None, (
        "a closing order must not be given a stop that would open new risk"
    )