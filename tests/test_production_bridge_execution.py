"""Execution bridge must delegate all orders to the canonical guarded manager."""
from types import SimpleNamespace

import pytest

from quant_nanggroe.engine.execution.base import Fill, OrderSide
from quant_nanggroe.engine_production_bridge import ProductionExecutionManager, Signal


class FakeExecutionManager:
    def __init__(self, fill=None):
        self.fill = fill
        self.orders = []

    async def execute_order(self, order):
        self.orders.append(order)
        return self.fill

    def get_mt5_connector(self):
        return SimpleNamespace(connected=True)


@pytest.mark.asyncio
async def test_signal_execution_uses_canonical_manager_and_returns_confirmed_fill():
    fill = Fill(
        id="fill-1",
        order_id="order-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        quantity=0.1,
        price=1.085,
        retcode=10009,
    )
    manager = FakeExecutionManager(fill)
    bridge = ProductionExecutionManager()
    bridge._exec_mgr = manager
    bridge._mt5 = SimpleNamespace(connected=True)

    result = await bridge.execute_signal_async(
        Signal(
            symbol="EURUSD",
            side="buy",
            strategy="validated_strategy",
            quantity=0.1,
            stop_loss=1.08,
            take_profit=1.095,
        ),
        price=1.085,
        balance=1000,
    )

    assert len(manager.orders) == 1
    order = manager.orders[0]
    assert order.symbol == "EURUSD"
    assert order.side is OrderSide.BUY
    assert order.quantity == 0.1
    assert order.metadata["strategy"] == "validated_strategy"
    assert order.metadata["source"] == "qna_production_bridge"
    assert result["executed"] is True
    assert result["status"] == "filled"
    assert result["fill_id"] == "fill-1"
    assert result["price"] == 1.085


@pytest.mark.asyncio
async def test_signal_without_validated_quantity_fails_before_broker_init():
    bridge = ProductionExecutionManager()

    with pytest.raises(ValueError, match="no validated positive quantity"):
        await bridge.execute_signal_async(
            Signal(symbol="EURUSD", side="buy", strategy="validated_strategy"),
            price=1.085,
            balance=1000,
        )

    assert bridge._exec_mgr is None


@pytest.mark.asyncio
async def test_manager_rejection_is_not_reported_as_execution():
    manager = FakeExecutionManager(fill=None)
    bridge = ProductionExecutionManager()
    bridge._exec_mgr = manager
    bridge._mt5 = SimpleNamespace(connected=True)

    result = await bridge.execute_signal_async(
        Signal(
            symbol="EURUSD",
            side="buy",
            strategy="unapproved_strategy",
            quantity=0.1,
        ),
        price=1.085,
        balance=1000,
    )

    assert result["executed"] is False
    assert result["status"] == "rejected"


def test_bridge_sizing_uses_live_connector_and_broker_native_volume():
    connector = SimpleNamespace(
        connected=True,
        get_current_price=lambda symbol, side: 2_000.0,
        calculate_position_size=lambda symbol, side, entry, stop, risk: 0.12,
    )
    bridge = ProductionExecutionManager()
    bridge._exec_mgr = FakeExecutionManager()
    bridge._mt5 = connector

    price = bridge.get_current_price("XAUUSD", "buy")
    volume = bridge.calculate_position_size("XAUUSD", "buy", price, 1_990.0, 0.005)

    assert price == pytest.approx(2_000.0)
    assert volume == pytest.approx(0.12)


@pytest.mark.asyncio
async def test_execute_order_delegates_to_canonical_manager():
    fill = Fill(
        id="fill-2",
        order_id="order-2",
        symbol="EURUSD",
        side=OrderSide.SELL,
        quantity=0.1,
        price=1.084,
    )
    manager = FakeExecutionManager(fill)
    bridge = ProductionExecutionManager()
    bridge._exec_mgr = manager
    bridge._mt5 = SimpleNamespace(connected=True)

    from quant_nanggroe.engine.execution.base import Order, OrderType

    order = Order(
        id="order-2",
        symbol="EURUSD",
        side=OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=0.1,
        price=1.084,
        metadata={"strategy": "validated_strategy"},
    )
    result = await bridge.execute_order(order)

    assert result is fill
    assert manager.orders == [order]


def test_lazy_init_requires_live_intent_and_uses_builder(monkeypatch):
    bridge = ProductionExecutionManager()
    monkeypatch.delenv("QNA_LIVE_TRADING", raising=False)
    monkeypatch.delenv("QNA_MT5_LIVE", raising=False)

    with pytest.raises(RuntimeError, match="Live execution is disabled"):
        bridge._lazy_init()

    monkeypatch.setenv("QNA_LIVE_TRADING", "1")
    import quant_nanggroe.engine.execution.builder as builder
    import quant_nanggroe.engine.risk.kill_switch as kill_switch

    manager = FakeExecutionManager()
    calls = []
    monkeypatch.setattr(
        builder,
        "build_execution_manager",
        lambda *, allow_live: calls.append(allow_live) or manager,
    )
    monkeypatch.setattr(kill_switch, "configure_kill_switch_file", lambda: None)

    bridge._lazy_init()

    assert calls == [True]
    assert bridge._exec_mgr is manager
    assert bridge._mt5.connected is True
