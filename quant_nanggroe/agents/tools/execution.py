"""
Execution Tool — Order Routing & Trade Execution for Agents
============================================================
REAL-ONLY: routes orders through the real `ExecutionManager` (kill switch,
one-position mandate and constitutional RiskManager all enforced).
NO paper trading, NO simulation, NO fallback. Fails closed if the engine is
unavailable.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from langchain_core.tools import tool
except ImportError:
    def tool(func=None, *args, **kwargs):
        """No-op fallback when langchain_core is not installed."""
        if func is not None:
            return func
        def decorator(f):
            return f
        return decorator


# The execution helpers are shared with `agents/execution/tools.py` so both
# tool surfaces agree on how to reach an async engine call and how to name a
# refusal. Re-implementing them here is how the two drifted into disagreeing
# about what a refused order looks like.
from quant_nanggroe.agents.execution.tools import (
    _refusal_reason,
    _run_coroutine,
)

logger = logging.getLogger(__name__)


# ── REAL-ONLY: Lazy import for the wired execution engine ────────────────
def _get_execution_manager():
    """Lazy-load the single wired ExecutionManager.

    Replaces the old `ProductionExecutionManager` loader, which could not
    execute an order at all: that class exposes only `execute_signal` and
    `get_exchange_balance`, so every `place_order` call raised AttributeError
    behind a docstring promising a real MT5 route.
    """
    try:
        from quant_nanggroe.engine.execution.builder import build_execution_manager
        return build_execution_manager()
    except Exception as exc:
        logger.error("Failed to load ExecutionManager: %s", exc)
        return None


# ═══════════════════════════════════════════════════════════════════════
# LangChain @tool functions — REAL-ONLY
# ═══════════════════════════════════════════════════════════════════════

@tool
def place_order(
    symbol: str,
    side: str,
    quantity: float,
    order_type: str = "MARKET",
    price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    strategy: Optional[str] = None,
) -> str:
    """
    Place a trading order through the real guarded execution engine.

    Routes through `ExecutionManager.execute_order`, so the guard pipeline,
    one-position-per-symbol mandate, kill switch and constitutional
    RiskManager all apply and none can be stepped around. Fails closed by
    raising: it never returns a confirmation for an order that was not
    filled.

    This previously called `ProductionExecutionManager.execute_order`, which
    does not exist — that class exposes only `execute_signal` and
    `get_exchange_balance` — so it raised AttributeError on every use.

    Args:
        symbol: Trading symbol (e.g., EURUSD, BTCUSD)
        side: BUY or SELL
        quantity: Number of lots
        order_type: MARKET, LIMIT, STOP, STOP_LIMIT
        price: Limit price (required for LIMIT orders)
        stop_loss: Stop loss price
        take_profit: Take profit price
        strategy: Strategy attribution the constitutional gate evaluates

    Returns:
        JSON string with the real fill

    Raises:
        RuntimeError: engine unavailable, or the order was refused. The
            message names the refusal.
    """
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError(
            "REAL-ONLY: real execution engine unavailable; no order placed."
        )

    from quant_nanggroe.engine.execution.base import Order
    from quant_nanggroe.engine.execution.base import OrderSide as OSide
    from quant_nanggroe.engine.execution.base import OrderType as OType

    side_map = {"BUY": OSide.BUY, "SELL": OSide.SELL}
    ot_map = {"MARKET": OType.MARKET, "LIMIT": OType.LIMIT,
              "STOP": OType.STOP, "STOP_LIMIT": OType.STOP_LIMIT}
    try:
        order_side = side_map[side.upper()]
    except KeyError:
        raise ValueError(f"Unknown side {side!r}: expected BUY or SELL.") from None

    order = Order(
        id=str(uuid.uuid4()),
        symbol=symbol,
        side=order_side,
        quantity=quantity,
        order_type=ot_map.get(order_type.upper(), OType.MARKET),
        price=price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        # The MT5 connector resolves the strategy from this metadata dict
        # (connectors/mt5_broker.py:238-258) and hands it to the
        # constitutional gate. Omitting it means the gate is asked to judge
        # a name nobody chose.
        metadata={"strategy": strategy} if strategy else {},
    )

    try:
        fill = _run_coroutine(em.execute_order(order))
    except Exception as exc:
        logger.error("place_order failed for %s: %s", symbol, exc)
        raise RuntimeError(f"Failed to place order for {symbol}: {exc}.") from exc

    if fill is None:
        # No fill means the order was refused somewhere in the pipeline. The
        # audit log says where; "not filled" alone would hide a
        # constitutional denial behind a generic failure.
        raise RuntimeError(_refusal_reason(em, order.id, symbol))

    return json.dumps({
        "order_id": fill.order_id,
        "symbol": symbol.upper(),
        "side": side.upper(),
        "quantity": quantity,
        "order_type": order_type,
        "price": price,
        # `Fill.price` (engine/execution/base.py:105); `fill_price` does not
        # exist and raised AttributeError on every real fill.
        "fill_price": fill.price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "status": "FILLED",
        "timestamp": fill.timestamp,
        "_source": em.get_primary_broker_name() or "UNKNOWN",
    }, indent=2)


@tool
def cancel_order(order_id: str, symbol: Optional[str] = None) -> str:
    """Cancel an open order through the real engine. REAL-ONLY.

    Risk-REDUCING: never asks the constitutional permission gate.
    """
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError("REAL-ONLY: execution engine unavailable")

    try:
        # Was `bridge.cancel_order` on a `ProductionExecutionManager` that
        # has no such method, driven through a `get_event_loop()` that
        # raises on this interpreter — so it always raised, and the
        # fall-through then reported the failure as a plain string.
        cancelled = _run_coroutine(em.cancel_order(order_id))
    except Exception as exc:
        logger.error("Cancel order failed: %s", exc)
        raise RuntimeError(f"Failed to cancel order {order_id}: {exc}.") from exc

    return json.dumps({
        "order_id": order_id,
        "symbol": symbol,
        "cancelled": bool(cancelled),
        "status": "CANCELLED" if cancelled else "CANCEL_FAILED",
        "attempted_at": datetime.now(timezone.utc).isoformat(),
        "_source": em.get_primary_broker_name() or "UNKNOWN",
    }, indent=2)


@tool
def get_order_status(order_id: str) -> str:
    """Read a tracked order's real status from the engine. REAL-ONLY."""
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError("REAL-ONLY: execution engine unavailable")

    try:
        order = em.order_manager.get(order_id)
    except Exception as exc:
        logger.error("Get order status failed: %s", exc)
        raise RuntimeError(f"Failed to get order status {order_id}: {exc}.") from exc

    if order is None:
        # The engine holds no such order. Say so, rather than inventing a
        # terminal status for an id it never issued.
        return json.dumps({
            "order_id": order_id,
            "known": False,
            "status": None,
            "message": "No order with this id is tracked by the engine.",
        }, indent=2)

    return json.dumps({
        "order_id": order.id,
        "known": True,
        "symbol": order.symbol,
        "side": getattr(order.side, "value", order.side),
        "quantity": order.quantity,
        "status": getattr(order.status, "value", order.status),
        "price": order.price,
        "_source": em.get_primary_broker_name() or "UNKNOWN",
    }, indent=2, default=str)


@tool
def get_positions(symbol: Optional[str] = None) -> str:
    """Read open positions from the real broker. REAL-ONLY.

    Was `bridge.get_positions` on a class with no such method.
    """
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError("REAL-ONLY: execution engine unavailable")

    broker = em.get_broker()
    if broker is None:
        # No broker registered means nothing can be read. An empty list here
        # would be indistinguishable from "flat", which is the single most
        # dangerous thing this tool could assert.
        raise RuntimeError(
            "Cannot read positions: no broker/exchange is registered "
            "(fail-closed). Positions are unknown, not empty."
        )

    async def _fetch():
        result = broker.get_positions(symbol)
        if hasattr(result, "__await__"):
            result = await result
        return result

    try:
        positions = _run_coroutine(_fetch())
    except Exception as exc:
        logger.error("Get positions failed: %s", exc)
        raise RuntimeError(f"Failed to get positions: {exc}.") from exc

    rows = [
        {
            "symbol": getattr(p, "symbol", None),
            "position_id": getattr(p, "id", None),
            "side": getattr(getattr(p, "side", None), "value", getattr(p, "side", None)),
            "quantity": getattr(p, "quantity", None),
            "entry_price": getattr(p, "entry_price", None),
            "stop_loss": getattr(p, "stop_loss", None),
            "take_profit": getattr(p, "take_profit", None),
            "profit": getattr(p, "profit", None),
            "opened_at": getattr(p, "opened_at", None),
        }
        for p in (positions or [])
    ]

    return json.dumps({
        "symbol": symbol,
        "positions": rows,
        "count": len(rows),
        "read_at": datetime.now(timezone.utc).isoformat(),
        "_source": em.get_primary_broker_name() or "UNKNOWN",
    }, indent=2, default=str)


@tool
def get_account_summary() -> str:
    """Read the live account summary from the real broker. REAL-ONLY.

    Was `bridge.get_account_summary` on a class with no such method.
    """
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError("REAL-ONLY: execution engine unavailable")

    broker = em.get_broker()
    if broker is None:
        raise RuntimeError(
            "Cannot read account: no broker/exchange is registered "
            "(fail-closed). The balance is unknown, not zero."
        )

    async def _fetch():
        result = broker.get_account_info()
        if hasattr(result, "__await__"):
            result = await result
        return result

    try:
        info = _run_coroutine(_fetch())
    except Exception as exc:
        logger.error("Get account summary failed: %s", exc)
        raise RuntimeError(f"Failed to get account summary: {exc}.") from exc

    if info is None:
        return json.dumps({
            "available": False,
            "message": "The broker returned no account information.",
        }, indent=2)

    return json.dumps({
        "available": True,
        "account_id": getattr(info, "account_id", None),
        "balance": getattr(info, "balance", None),
        "equity": getattr(info, "equity", None),
        "margin": getattr(info, "margin", None),
        "free_margin": getattr(info, "free_margin", None),
        "leverage": getattr(info, "leverage", None),
        "currency": getattr(info, "currency", None),
        "read_at": datetime.now(timezone.utc).isoformat(),
        "_source": em.get_primary_broker_name() or "UNKNOWN",
    }, indent=2, default=str)


EXECUTION_TOOLS = [place_order, cancel_order, get_order_status, get_positions, get_account_summary]


# ── Compat shims (fail-closed) ─────────────────────────────────────────────
# Pre-REAL-ONLY callers (engine/trading_loop.py, agents/execution/tools.py,
# agents/tools/__init__.py) import ExecutionTool + module-level
# execute_order/get_open_orders. The REAL-ONLY bridge exposes none of the old
# paper-backed surface, so these shims exist only to keep imports working and
# fail closed (raise, never fake fills). No mock data, no silent success.


class ExecutionTool:
    """Fail-closed compat shim over the REAL-ONLY production bridge."""

    def __init__(self, market_data_tool=None, *args, **kwargs) -> None:
        self._market_data_tool = market_data_tool

    async def execute_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        raise NotImplementedError("REAL-ONLY: ExecutionTool.execute_order removed; use place_order tool")

    async def place_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        raise NotImplementedError("REAL-ONLY: ExecutionTool.place_order removed; use place_order tool")

    async def cancel_order(self, order_id: str) -> Dict[str, Any]:
        raise NotImplementedError("REAL-ONLY: ExecutionTool.cancel_order removed; use cancel_order tool")

    async def get_order_status(self, order_id: str) -> Dict[str, Any]:
        raise NotImplementedError("REAL-ONLY: ExecutionTool.get_order_status removed; use get_order_status tool")

    async def get_open_orders(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        raise NotImplementedError("REAL-ONLY: ExecutionTool.get_open_orders removed; use get_positions tool")

    async def get_account_summary(self) -> Dict[str, Any]:
        raise NotImplementedError("REAL-ONLY: ExecutionTool.get_account_summary removed; use tool")


@tool
async def execute_order(
    symbol: str,
    side: str,
    quantity: float,
    order_type: str = "MARKET",
    price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
) -> str:
    """Fail-closed alias of place_order. Never fakes fills."""
    raise NotImplementedError("REAL-ONLY: execute_order removed; use place_order tool")


@tool
async def get_open_orders(symbol: Optional[str] = None) -> str:
    """Fail-closed alias of get_positions. Never fakes orders."""
    raise NotImplementedError("REAL-ONLY: get_open_orders removed; use get_positions tool")