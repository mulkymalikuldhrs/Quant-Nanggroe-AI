"""Pending-order surface: `/pending` must list working orders, not trades.

`/api/trading/orders` is an alias of closed trade history. A dashboard tab
labelled "pending" that reads it would print filled trades as if they were
still working, so the route is pinned separately here.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from quant_nanggroe.api.routes import trading
from quant_nanggroe.engine.execution.base import OrderSide, OrderStatus, OrderType
from quant_nanggroe.engine.execution.order import OrderManager


def _manager_with_orders():
    manager = OrderManager()
    manager._orders.clear()
    open_order = manager.create_order(
        symbol="EURUSD", side=OrderSide.BUY, quantity=0.1,
        order_type=OrderType.LIMIT, price=1.08,
    )
    open_order.metadata["ticket"] = 4242
    manager.update_status(open_order.id, OrderStatus.SUBMITTED)
    filled = manager.create_order(
        symbol="GBPUSD", side=OrderSide.SELL, quantity=0.2,
        order_type=OrderType.MARKET,
    )
    manager.update_status(filled.id, OrderStatus.FILLED)
    return SimpleNamespace(order_manager=manager), open_order, filled


def test_pending_lists_only_working_orders(monkeypatch):
    manager, open_order, filled = _manager_with_orders()
    monkeypatch.setattr(trading, "_get_execution_manager", lambda _req: manager)

    payload = asyncio.run(trading.get_pending_orders(SimpleNamespace()))

    ids = [order["id"] for order in payload["orders"]]
    assert ids == [open_order.id]
    assert filled.id not in ids
    order = payload["orders"][0]
    assert order["ticket"] == 4242
    assert order["side"] == "BUY"
    assert order["status"] == "SUBMITTED"
    assert payload["total_count"] == 1
