"""The MT5-outage exchange failover path must forward `risk_reducing`.

Audit finding (P1): the API bridge passed `risk_reducing=` to
`ExchangeManager.place_order`, whose signature did not accept it, so every
order through the exchange failover raised TypeError instead of placing.
"""
from __future__ import annotations

import asyncio

from quant_nanggroe.exchange.manager import ExchangeManager
from quant_nanggroe.types.orders import Order, OrderSide, OrderType


class _Exchange:
    def __init__(self):
        self.calls = []

    async def place_order(self, **kwargs):
        self.calls.append(kwargs)
        return Order(
            id="x1", symbol=kwargs["symbol"], side=kwargs["side"],
            order_type=kwargs["order_type"], quantity=kwargs["quantity"],
            price=kwargs.get("price"),
        )


def test_place_order_accepts_and_forwards_risk_reducing():
    manager = ExchangeManager()
    exchange = _Exchange()
    manager.register("fake", exchange, role="primary")
    reg = manager._registrations["fake"]
    reg.connected = True
    reg.healthy = True

    order = asyncio.run(
        manager.place_order(
            symbol="EURUSD", side=OrderSide.BUY, order_type=OrderType.MARKET,
            quantity=0.01, risk_reducing=True,
        )
    )

    assert order.id == "x1"
    assert exchange.calls and exchange.calls[0]["risk_reducing"] is True
