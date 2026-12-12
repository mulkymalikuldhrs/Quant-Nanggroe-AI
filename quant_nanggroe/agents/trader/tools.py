"""
Trader Agent Tools for Quant Nanggroe Algorithmics Trading Framework.

REAL-ONLY: All paper/simulation removed. Wired to ProductionExecutionManager
and MT5Broker via engine_production_bridge. Fails closed if MT5 unavailable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import uuid
from datetime import datetime
from typing import Optional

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


logger = logging.getLogger(__name__)

# ── REAL-ONLY: Lazy imports for production engine components ──────────────
def _get_production_bridge():
    """Lazy-load ProductionExecutionManager from engine_production_bridge."""
    try:
        from quant_nanggroe.engine_production_bridge import ProductionExecutionManager
        return ProductionExecutionManager()
    except Exception as exc:
        logger.error("Failed to load ProductionExecutionManager: %s", exc)
        return None


# ═══════════════════════════════════════════════════════════════════════
# LangChain @tool functions — REAL-ONLY
# ═══════════════════════════════════════════════════════════════════════

@tool
def place_order(
    symbol: str,
    action: str,
    quantity: float,
    strategy: str,
    order_type: str = "market",
    price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
) -> str:
    """Place an order only through the canonical guarded ExecutionManager."""
    bridge = _get_production_bridge()
    if bridge is None:
        raise RuntimeError("ProductionExecutionManager unavailable")

    symbol = str(symbol or "").strip()
    action = str(action or "").strip().upper()
    strategy = str(strategy or "").strip()
    order_type = str(order_type or "").strip().lower()
    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType

    side_map = {"BUY": OrderSide.BUY, "SELL": OrderSide.SELL}

    type_map = {
        "market": OrderType.MARKET,
        "limit": OrderType.LIMIT,
        "stop": OrderType.STOP,
        "stop_limit": OrderType.STOP_LIMIT,
    }
    if not symbol:
        raise ValueError("A trading symbol is required")
    if action not in side_map:
        raise ValueError("Action must be BUY or SELL")
    if not strategy:
        raise ValueError("An admitted strategy identity is required")
    if order_type not in type_map:
        raise ValueError("Unsupported order type")
    try:
        quantity = float(quantity)
        reference_price = float(price)
    except (TypeError, ValueError) as exc:
        raise ValueError("Quantity and reference price must be numeric") from exc
    if not math.isfinite(quantity) or quantity <= 0:
        raise ValueError("Quantity must be finite and positive")
    if not math.isfinite(reference_price) or reference_price <= 0:
        raise ValueError("A finite positive reference price is required")

    order = Order(
        id=uuid.uuid4().hex,
        symbol=symbol,
        side=side_map[action],
        quantity=quantity,
        order_type=type_map[order_type],
        price=reference_price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        metadata={
            "strategy": strategy,
            "source": "qna_trader_agent_tool",
            "reduce_only": False,
        },
    )

    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            fill = asyncio.run(bridge.execute_order(order))
        else:
            raise RuntimeError(
                "Synchronous place_order cannot run inside an active event loop"
            )
        if fill is None:
            raise RuntimeError(
                order.metadata.get("reason")
                or "ExecutionManager rejected the order"
            )
        return json.dumps({
            "order_id": fill.order_id,
            "fill_id": fill.id,
            "symbol": fill.symbol.upper(),
            "action": fill.side.value,
            "quantity": fill.quantity,
            "order_type": order_type,
            "reference_price": reference_price,
            "fill_price": fill.price,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "retcode": fill.retcode,
            "status": "FILLED",
            "timestamp": datetime.now().isoformat(),
            "_source": "ExecutionManager/MT5Broker",
        }, indent=2)
    except Exception as exc:
        logger.error("Production bridge place_order failed for %s: %s", symbol, exc)
        raise RuntimeError(f"Failed to place order for {symbol}: {exc}.") from exc


@tool
def get_position(symbol: str) -> str:
    """
    Get current position information for a symbol via MT5.

    REAL-ONLY: Requires live MT5 connection.

    Args:
        symbol: Trading symbol

    Returns:
        JSON string with position details

    Raises:
        RuntimeError: If MT5 unavailable
    """
    bridge = _get_production_bridge()
    if bridge is None:
        raise RuntimeError("REAL-ONLY: ProductionExecutionManager unavailable")

    try:
        pos = asyncio.run(bridge.get_position(symbol))
        if pos is not None:
            return json.dumps({
                    "symbol": symbol.upper(),
                    "quantity": getattr(pos, 'quantity', 0),
                    "entry_price": getattr(pos, 'entry_price', 0.0),
                    "current_price": getattr(pos, 'current_price', 0.0),
                    "unrealized_pnl": getattr(pos, 'unrealized_pnl', 0.0),
                    "direction": getattr(pos, 'direction', 'FLAT'),
                    "stop_loss": getattr(pos, 'stop_loss', None),
                    "take_profit": getattr(pos, 'take_profit', None),
                    "_source": "MT5Broker",
                }, indent=2, default=str)
    except Exception as exc:
        logger.error("MT5 get_position failed for %s: %s", symbol, exc)
        raise RuntimeError(f"Failed to get position for {symbol}: {exc}.") from exc

    raise RuntimeError(f"Cannot get position for {symbol}: MT5 unavailable.")


@tool
def get_portfolio() -> str:
    """
    Get current portfolio overview via MT5.

    REAL-ONLY: Requires live MT5 connection.

    Returns:
        JSON string with portfolio summary

    Raises:
        RuntimeError: If MT5 unavailable
    """
    bridge = _get_production_bridge()
    if bridge is None:
        raise RuntimeError("REAL-ONLY: ProductionExecutionManager unavailable")

    try:
        summary = asyncio.run(bridge.get_account_summary())
        if summary:
            summary["_source"] = "ExecutionManager/MT5Broker"
            return json.dumps(summary, indent=2, default=str)
    except Exception as exc:
        logger.error("MT5 get_portfolio failed: %s", exc)
        raise RuntimeError(f"Failed to get portfolio: {exc}.") from exc

    raise RuntimeError("Cannot get portfolio: MT5 unavailable.")


TRADER_TOOLS = [place_order, get_position, get_portfolio]
