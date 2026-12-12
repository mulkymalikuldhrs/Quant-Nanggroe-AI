from __future__ import annotations

import os
import asyncio

os.environ.setdefault("QNA_ALLOW_PAPER", "1")

from quant_nanggroe.engine.execution.manager import ExecutionManager
from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType


def main() -> int:
    manager = ExecutionManager()

    if manager._paper_mode is False:
        print("FAIL: ExecutionManager did not detect QNA_ALLOW_PAPER=1")
        return 1
    if manager._paper_broker is None:
        print("FAIL: PaperBroker was not initialized despite paper mode")
        return 1
    if manager.get_primary_broker_name() != "paper":
        print(f"FAIL: Expected primary broker 'paper', got {manager.get_primary_broker_name()}")
        return 1

    asyncio.run(manager._paper_broker.connect())

    order = Order(
        id="test-paper-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        quantity=1.0,
        order_type=OrderType.MARKET,
        price=1.1000,
    )

    manager._paper_broker._prices[order.symbol] = 1.1000
    updated = asyncio.run(manager._paper_broker.submit_order(order))

    if updated is None or getattr(updated, "status", None) != updated.status.__class__.FILLED:
        print(f"FAIL: Paper broker did not fill order; status={getattr(updated, 'status', None)}")
        print(f"      rejection_reason={getattr(updated, 'metadata', {}).get('rejection_reason')}")
        return 1

    print(f"PASS: Paper order executed via broker={manager.get_primary_broker_name()}, status={updated.status}")
    print(f"      fill_price={updated.metadata.get('fill_price')}, commission={updated.metadata.get('commission')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
