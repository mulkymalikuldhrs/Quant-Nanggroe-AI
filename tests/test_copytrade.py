"""Focused test for copytrade execution broadcast.

Verifies that execute_order_copytrade broadcasts a single order to all
connected brokers, skips disconnected ones, and resolves per-broker symbols.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from quant_nanggroe.engine.execution.base import (
    CopytradeFill,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from quant_nanggroe.engine.execution.manager import ExecutionManager


class MockBroker:
    """Async mock broker that tracks submits and returns a configurable order."""

    def __init__(
        self,
        name: str,
        connected: bool = True,
        fill_status: OrderStatus = OrderStatus.FILLED,
        broker_order_id: str | None = None,
        fill_price: float = 1.0,
        resolve_symbol_fn=None,
    ):
        self._name = name
        self._connected = connected
        self._fill_status = fill_status
        self._broker_order_id = broker_order_id or str(uuid.uuid4())
        self._fill_price = fill_price
        self._resolve_symbol_fn = resolve_symbol_fn
        self.submitted_orders: list[Order] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def connect(self) -> bool:
        return self._connected

    async def disconnect(self) -> None:
        pass

    async def get_account(self):
        return MagicMock()

    async def submit_order(self, order: Order) -> Order:
        self.submitted_orders.append(order)
        updated = Order(
            id=order.id,
            symbol=order.symbol,
            side=order.side,
            order_type=order.order_type,
            quantity=order.quantity,
            price=order.price,
            stop_price=order.stop_price,
            stop_loss=order.stop_loss,
            take_profit=order.take_profit,
            time_in_force=order.time_in_force,
            status=self._fill_status,
            created_at=order.created_at,
            updated_at=order.updated_at,
            metadata={
                "fill_price": self._fill_price,
                "broker_order_id": self._broker_order_id,
            },
        )
        return updated

    async def cancel_order(self, order_id: str) -> bool:
        return True

    async def get_order(self, order_id: str):
        return None

    async def get_positions(self):
        return []

    async def get_price(self, symbol: str) -> float:
        return self._fill_price

    def resolve_symbol(self, symbol: str) -> str:
        if self._resolve_symbol_fn:
            return self._resolve_symbol_fn(symbol)
        return symbol


@pytest.fixture
def sample_order() -> Order:
    return Order(
        id="order-" + uuid.uuid4().hex[:8],
        symbol="XAUUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.10,
        price=2350.0,
        stop_loss=2320.0,
        take_profit=2380.0,
        metadata={"strategy": "test_strat"},
    )


@pytest.fixture
def execution_manager():
    """Create an ExecutionManager with kill switch, risk manager, and guards
    fully mocked/patched so the copytrade path runs without external deps."""

    with patch("quant_nanggroe.engine.execution.manager.KillSwitch") as MockKillSwitch, \
         patch("quant_nanggroe.engine.execution.manager.OrderManager") as MockOrderManager, \
         patch("quant_nanggroe.engine.execution.manager.FilTracker") if False else \
         patch("quant_nanggroe.engine.execution.manager.FillTracker") as MockFillTracker, \
         patch("quant_nanggroe.engine.execution.manager.RiskManager", create=True):
        MockKillSwitch.return_value.can_trade.return_value = True
        MockKillSwitch.return_value.check_auto_activate.return_value = None
        MockKillSwitch.return_value.check_warning.return_value = False
        MockKillSwitch.return_value.current_level = MagicMock()
        MockKillSwitch.return_value.current_level.value = "none"
        MockKillSwitch.return_value.status.return_value = {"status": "inactive"}

        MockOrderManager.return_value.track = MagicMock()

        MockFillTracker.return_value = MagicMock()

        em = ExecutionManager()

        # Patch the guard pipeline so guards always allow
        em._cooldown_guard.check = MagicMock(return_value={"allowed": True, "reason": ""})
        em._max_position_guard.check = MagicMock(return_value={"allowed": True, "reason": ""})
        em._whitelist_guard.check = MagicMock(return_value={"allowed": True, "reason": ""})
        em._governance_veto.check = MagicMock(
            return_value={"allowed": True, "reason": "", "guard_name": "governance_veto"}
        )
        # Liquidity guard: fails closed with no OHLCV provider registered and
        # would block every order before the copytrade broadcast under test.
        em._liquidity_guard.check = MagicMock(
            return_value={"allowed": True, "reason": "stubbed in test"}
        )

        # Mock RiskManager so check_trade returns APPROVED
        rm = MagicMock()
        rm.check_trade.return_value = {"verdict": "APPROVED", "approved": True}
        rm.state.current_equity = 1_000_000.0
        em.set_risk_manager(rm)

        yield em


@pytest.mark.asyncio
async def test_execute_order_copytrade_broadcast(execution_manager, sample_order):
    """Test that copytrade broadcasts to all brokers and skips disconnected."""
    em = execution_manager

    # Broker A: connected, resolves to XAUUSDc
    broker_a = MockBroker(
        name="brokerA",
        connected=True,
        fill_price=2350.50,
        broker_order_id="BO_A_001",
        resolve_symbol_fn=lambda s: "XAUUSDc",
    )

    # Broker B: connected, resolves to XAUUSDm
    broker_b = MockBroker(
        name="brokerB",
        connected=True,
        fill_price=2351.20,
        broker_order_id="BO_B_001",
        resolve_symbol_fn=lambda s: "XAUUSDm",
    )

    # Broker C: disconnected
    broker_c = MockBroker(
        name="brokerC",
        connected=False,
    )

    em.add_broker(broker_a)
    em.add_broker(broker_b)
    em.add_broker(broker_c)

    results = await em.execute_order_copytrade(sample_order, copytrade_id="test-123")

    # Assert: 3 CopytradeFill results
    assert len(results) == 3, f"Expected 3 fills, got {len(results)}"

    # Assert: 2 FILLED with different broker_order_ids
    filled = [r for r in results if r.status == "FILLED"]
    skipped = [r for r in results if r.status == "SKIPPED"]

    assert len(filled) == 2, f"Expected 2 FILLED, got {len(filled)}"
    assert len(skipped) == 1, f"Expected 1 SKIPPED, got {len(skipped)}"

    fill_broker_ids = {r.broker_order_id for r in filled}
    assert len(fill_broker_ids) == 2, (
        f"Expected 2 distinct broker_order_ids, got {fill_broker_ids}"
    )
    assert "BO_A_001" in fill_broker_ids
    assert "BO_B_001" in fill_broker_ids

    # Assert: resolved symbol different per broker
    by_broker = {r.broker_name: r for r in results}
    assert by_broker["brokerA"].symbol_resolved == "XAUUSDc"
    assert by_broker["brokerB"].symbol_resolved == "XAUUSDm"

    # Assert: SKIPPED broker has empty symbol_resolved
    assert by_broker["brokerC"].symbol_resolved == ""
    assert by_broker["brokerC"].status == "SKIPPED"
    assert by_broker["brokerC"].reason is not None

    # Assert: each connected broker received exactly one order; disconnected broker did not
    assert len(broker_a.submitted_orders) == 1
    assert len(broker_b.submitted_orders) == 1
    assert len(broker_c.submitted_orders) == 0

    # Assert: all CopytradeFill instances
    for r in results:
        assert isinstance(r, CopytradeFill), f"Expected CopytradeFill, got {type(r)}"


@pytest.mark.asyncio
async def test_execute_order_copytrade_no_risk_manager(execution_manager, sample_order):
    """Test that copytrade is blocked when no RiskManager is attached."""
    em = execution_manager
    em._risk_manager = None

    results = await em.execute_order_copytrade(sample_order, copytrade_id="test-no-rm")

    assert results == [], "Should return empty list when RiskManager is missing"


@pytest.mark.asyncio
async def test_execute_order_copytrade_kill_switch_active(execution_manager, sample_order):
    """Test that copytrade is blocked when kill switch is active.

    T19.3/T20.2: gating is per leg now. A halted DEFAULT switch still vetoes
    every leg whose account has no scoped switch (the scoped switch inherits
    global halts), so the leg is REJECTED — not silently broadcast — and the
    result carries the veto instead of an empty list.
    """
    em = execution_manager
    em._kill_switch = MagicMock()
    em._kill_switch.can_trade.return_value = False
    em._kill_switch.current_level = MagicMock()
    em._kill_switch.current_level.value = "level_1"
    em._kill_switch.status.return_value = {"status": "active"}

    broker_a = MockBroker(name="brokerA", connected=True, fill_price=2350.0)
    em.add_broker(broker_a)

    results = await em.execute_order_copytrade(sample_order, copytrade_id="test-ks")

    assert len(results) == 1, "the leg must be accounted for, not dropped"
    assert results[0].status == "REJECTED"
    assert results[0].reason == "KILL_SWITCH_ACTIVE"
    assert len(broker_a.submitted_orders) == 0
