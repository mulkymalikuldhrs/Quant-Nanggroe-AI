"""Execution Agent Tools for Quant Nanggroe Algorithmics Trading Framework.

PRODUCTION: Wired to real order management:
- submit_order: Uses ExecutionManager for real order routing
- cancel_order: Uses ExecutionManager/OrderManager for real cancellation
- get_fills: Uses FillTracker for real fill information
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Optional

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

from quant_nanggroe.engine.kelly import FractionalKelly, KellyParameters

logger = logging.getLogger(__name__)


# ── Shared execution plumbing ───────────────────────────────────────────
def _run_coroutine(coro):
    """Run an async engine call from a synchronous tool body.

    `submit_order`/`cancel_order` are synchronous `@tool` functions (a model
    calls them synchronously and LangGraph dispatches them on a worker
    thread), but `ExecutionManager.execute_order` and `cancel_order` are
    `async`. The old `asyncio.get_event_loop()` idiom no longer returns a
    usable loop on this interpreter — it raises RuntimeError both in the main
    thread and in a worker thread — so every such call site was dead.

    Runs the coroutine on a private loop in a worker thread. That is correct
    from either context: a fresh loop in a fresh thread never contends with
    an outer loop, and it cannot be cancelled out from under a live server
    loop.

    Raises:
        RuntimeError: if a loop is already running in THIS thread and the
            coroutine cannot be handed off (never silently skipped).
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "Execution tool called from inside a running event loop; the "
            "engine call must be awaited directly rather than run in a thread."
        )
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _refusal_reason(em: Any, order_id: str, symbol: str) -> str:
    """Explain why `execute_order` returned no fill, from the audit log.

    `ExecutionManager.execute_order` swallows every refusal into `None`
    (engine/execution/manager.py:252/341/428/475/501/548) and records the
    cause as an audit entry. Reporting one undifferentiated "not filled"
    for all six is the failure this replaces: a constitutional permission
    denial, a risk veto, a guard block and a broker rejection are different
    facts, and an operator reading them as one cannot tell whether the
    constitution is working.

    Mirrors `api/routes/trading.py:195-217` (_find_permission_denial), which
    recovers the same fact for the HTTP order path.

    Args:
        em: The ExecutionManager that refused the order.
        order_id: The order's id, to pick its audit entries out.
        symbol: For the message.

    Returns:
        A sentence naming the refusal. Falls back to stating the fact that
        is actually known — that no order reached the broker — rather than
        guessing a cause.
    """
    known = {
        "RISK_VETOED": "blocked by the constitutional RiskManager",
        "GUARD_BLOCKED": "blocked by an order guard",
        "DUPLICATE_POSITION_BLOCKED": "blocked: a position is already open on this symbol",
        "POSITION_QUERY_FAILED": "blocked: the broker position query failed",
        "ORDER_NOT_FILLED": "rejected by the broker before filling",
        "EXECUTION_FAILED": "raised during execution",
    }
    entries = []
    try:
        entries = em.get_audit_log()
    except Exception:  # a missing audit log is not a reason to invent a cause
        entries = []

    for entry in reversed(entries):
        if not isinstance(entry, dict) or entry.get("order_id") != order_id:
            continue
        action = str(entry.get("action") or "")
        if action == "EXECUTION_FAILED" and entry.get("error_type") == "TradingPermissionDenied":
            return (
                f"Order for {symbol} REFUSED by the constitutional trading "
                f"permission gate: {entry.get('error')}. It never reached the "
                f"broker."
            )
        detail = entry.get("reason") or entry.get("error") or entry.get("guard")
        suffix = f" ({detail})" if detail else ""
        return f"Order for {symbol} was {known.get(action, 'not filled')}{suffix}."
    return (
        f"Order for {symbol} produced no fill and the execution manager "
        f"recorded no reason. No order reached the broker."
    )


# ── Single source of truth for wired ExecutionManager ──────────────────
def _get_execution_manager():
    """Lazy-load a fully-wired ExecutionManager (live MT5/crypto)."""
    try:
        from quant_nanggroe.engine.execution.builder import build_execution_manager
        return build_execution_manager()
    except Exception as exc:
        logger.warning("Failed to build ExecutionManager: %s", exc)
        return None


def _get_execution_tool():
    """Fail-closed placeholder for the removed ExecutionTool path.

    `agents/tools/execution.py::ExecutionTool` is a compat shim whose every
    method raises NotImplementedError. The three tools here used to prefer
    it, so each of them hit a guaranteed raise before reaching the real
    ExecutionManager. The name is retained only because it is a seam
    production code and tests monkeypatch; it now returns None and no tool
    consults it for a capability.
    """
    return None

# ═══════════════════════════════════════════════════════════════════════
# LangChain @tool functions — PRODUCTION wired
# ═══════════════════════════════════════════════════════════════════════

@tool
def submit_order(
    symbol: str,
    action: str,
    quantity: float,
    order_type: str = "limit",
    price: Optional[float] = None,
    time_in_force: str = "GTC",
    strategy: Optional[str] = None,
) -> str:
    """
    Submit an order to the broker through the guarded execution pipeline.

    Routes through ExecutionManager.execute_order, so the guard pipeline,
    the one-position-per-symbol mandate, the kill switch and the
    constitutional RiskManager all apply. There is no path around them:
    this tool cannot open a position the gate refuses. It fails closed by
    raising, naming the refusal it found in the audit log.

    `strategy` is the attribution the constitutional permission gate
    evaluates. It is not metadata for the operator's benefit: an order with
    no named strategy is judged by evidence that was never produced for it.

    Args:
        symbol: Trading symbol
        action: BUY or SELL
        quantity: Number of shares/contracts
        order_type: Order type (market, limit, stop, stop_limit)
        price: Limit price (required for limit orders)
        time_in_force: Time in force (GTC, DAY, IOC, FOK)
        strategy: Strategy name the gate should evaluate

    Returns:
        JSON string with the real fill, or raises RuntimeError naming why
        no order was transmitted.

    Raises:
        RuntimeError: The execution engine is unavailable, or the order was
            refused. Never returns a placeholder for a refused order.
    """
    # The ExecutionTool branch this used to try first is gone on purpose.
    # Every method on that compat shim raises NotImplementedError
    # (agents/tools/execution.py:229-269), so the branch could only ever
    # reach `raise RuntimeError` at :105 — the "ExecutionManager" branch
    # below it was unreachable, and `submit_order` was a tool that always
    # failed. One real path, and it is the guarded one.
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError(
            f"Cannot submit order for {symbol}: real execution engine unavailable."
        )

    from quant_nanggroe.engine.execution.base import Order, OrderSide
    from quant_nanggroe.engine.execution.base import OrderType as OT

    side_map = {"BUY": OrderSide.BUY, "SELL": OrderSide.SELL}
    ot_map = {"market": OT.MARKET, "limit": OT.LIMIT,
              "stop": OT.STOP, "stop_limit": OT.STOP_LIMIT}
    try:
        side = side_map[action.upper()]
    except KeyError:
        raise ValueError(
            f"Unknown action {action!r}: expected BUY or SELL."
        ) from None

    order = Order(
        id=str(uuid.uuid4()),
        symbol=symbol,
        side=side,
        order_type=ot_map.get(order_type.lower(), OT.LIMIT),
        quantity=quantity,
        price=price,
        time_in_force=time_in_force,
        # Carry the strategy attribution through to the terminal gate. The
        # MT5 connector reads `strategy` out of this metadata dict
        # (connectors/mt5_broker.py:238-258); without it every order arrives
        # at `order_send` attributed to a placeholder and the constitutional
        # permission gate evaluates a name that was never chosen.
        metadata={"strategy": strategy} if strategy else {},
    )

    fill = _run_coroutine(em.execute_order(order))

    # `execute_order` returns None for every refusal it swallows, including
    # a raised TradingPermissionDenied. A tool that reported "not filled"
    # for all of them would be indistinguishable from a bad broker, so the
    # audit log is read back for the real cause.
    if fill is None:
        raise RuntimeError(_refusal_reason(em, order.id, symbol))

    return json.dumps({
        "order_id": fill.order_id,
        "symbol": symbol.upper(),
        "action": action.upper(),
        "quantity": quantity,
        "order_type": order_type,
        "price": price,
        "time_in_force": time_in_force,
        "status": "FILLED",
        "submitted_at": fill.timestamp,
        # `Fill.price` is the field the engine actually fills in
        # (engine/execution/base.py:105); reading `fill_price` here raised
        # AttributeError on every genuine fill.
        "fill_price": fill.price,
        "venue": em.get_primary_broker_name() or "UNKNOWN",
        "message": f"Order filled: {action} {quantity} {symbol} @ {fill.price}",
        "_source": "ExecutionManager",
    }, indent=2)


@tool
def cancel_order(order_id: str, reason: str = "User request") -> str:
    """
    Cancel an existing order through the real execution engine.

    Cancelling is risk-REDUCING: it must never be refused by the
    constitutional permission gate, and this path never asks. A failure is
    reported as a failure; it is never dressed as a cancellation.

    Args:
        order_id: Order ID to cancel
        reason: Cancellation reason

    Returns:
        JSON string with the real cancellation outcome

    Raises:
        RuntimeError: engine unavailable, or the cancel call failed.
    """
    em = _get_execution_manager()
    if em is None:
        raise RuntimeError(
            f"Cannot cancel order {order_id}: real execution engine unavailable."
        )

    try:
        # `ExecutionManager.cancel_order` (manager.py:550) is the real
        # cancellation path. The old `em._order_manager.cancel_order` it
        # replaced does not exist on OrderManager at all
        # (engine/execution/order.py declares create_order/track/get/
        # update_status/get_by_symbol/get_by_status/get_open_orders), so
        # every cancel raised AttributeError.
        success = _run_coroutine(em.cancel_order(order_id))
    except Exception as exc:
        logger.error("ExecutionManager cancel_order failed for %s: %s", order_id, exc)
        raise RuntimeError(
            f"Failed to cancel order {order_id}: {exc}."
        ) from exc

    return json.dumps({
        "order_id": order_id,
        "status": "CANCELLED" if success else "CANCEL_FAILED",
        "cancelled": bool(success),
        "reason": reason,
        # A failed cancel is still recorded at the moment the attempt
        # happened, so the timestamp describes the attempt and not a
        # cancellation that did not occur.
        "attempted_at": datetime.now().isoformat(),
        "_source": "ExecutionManager",
    }, indent=2)


@tool
def get_fills(order_id: Optional[str] = None, symbol: Optional[str] = None) -> str:
    """
    Read recorded fills from the live execution engine.

    Every field returned is read off a real `Fill` the engine recorded.
    The previous version read `fill_id`, `fill_price`, `slippage_bps` and
    `broker` — none of which exist on `Fill` (engine/execution/base.py:84)
    — so `getattr` silently substituted `''`, `0.0`, `0` and `'PAPER'`
    for every field, and the tool reported invented numbers as execution
    data. It also called `FillTracker.get_fills(order_id=...)`, which is
    not a method (`engine/execution/fill.py` declares get/get_by_order/
    get_by_symbol/…), so it always raised.

    Args:
        order_id: Optional specific order ID
        symbol: Optional symbol to list fills for. Required when no
            `order_id` is given — the tracker exposes no way to enumerate
            every fill it holds, and inventing one is not an option.

    Returns:
        JSON string with the real recorded fills

    Raises:
        RuntimeError: engine unavailable, or neither order_id nor symbol was
            supplied, so there is nothing real to report.
    """
    if not order_id and not symbol:
        raise RuntimeError(
            "Cannot get fills: supply order_id or symbol. The fill tracker "
            "exposes no full enumeration, and this tool will not report a "
            "guessed one."
        )

    em = _get_execution_manager()
    if em is None:
        raise RuntimeError(
            "Cannot get fills: real execution engine unavailable."
        )

    try:
        # No public accessor exists on ExecutionManager for its FillTracker,
        # so this reaches for the instance the engine actually records into
        # rather than constructing a second, empty one that would report
        # zero fills as fact.
        tracker = em._fill_tracker
        if order_id:
            fills = tracker.get_by_order(order_id)
        else:
            fills = tracker.get_by_symbol(symbol)

        venue = em.get_primary_broker_name() or "UNKNOWN"
        return json.dumps({
            "order_id": order_id,
            "symbol": symbol,
            "fills": [
                {
                    "fill_id": f.id,
                    "order_id": f.order_id,
                    "symbol": f.symbol,
                    "side": getattr(f.side, "value", f.side),
                    "filled_quantity": f.quantity,
                    "fill_price": f.price,
                    "commission": f.commission,
                    # null = slippage was NOT MEASURED (no intended price
                    # reached the fill). A 0.0 here is a real, measured
                    # zero-bps fill. The agent must not read null as zero.
                    "slippage_bps": f.slippage,
                    "slippage_measured": f.slippage is not None,
                    "fill_time": f.timestamp,
                    "venue": venue,
                }
                for f in fills
            ],
            "total_fills": len(fills),
            "_source": "ExecutionManager",
        }, indent=2, default=str)
    except Exception as exc:
        logger.error("ExecutionManager get_fills failed: %s", exc)
        raise RuntimeError(
            f"Failed to get fills: {exc}."
        ) from exc


@tool
def kelly_lot_size(
    symbol: str,
    balance: float,
    confidence: float = 0.5,
    win_rate: Optional[float] = None,
    avg_win: Optional[float] = None,
    avg_loss: Optional[float] = None,
) -> str:
    """Compute optimal position size using FractionalKelly.

    Uses conservative quarter-Kelly defaults when trade-history
    parameters are not provided. The returned lot/quantity respects
    the FractionalKelly f_star capped at 2% of balance.

    Args:
        symbol: Trading symbol (e.g. EURUSD, BTCUSD)
        balance: Current account balance in USD
        confidence: Signal confidence 0-1 (default 0.5)
        win_rate: Optional win rate from trade history
        avg_win: Optional average win amount as fraction of balance
        avg_loss: Optional average loss amount as fraction of balance

    Returns:
        JSON string with lot_size and kelly_fraction
    """
    try:
        kelly = FractionalKelly(fraction=0.0025)
        params = KellyParameters(
            win_rate=win_rate or 0.55,
            avg_win=avg_win or 0.012,
            avg_loss=avg_loss or 0.008,
            fraction=0.0025,
            leverage_max=0.02,
        )
        result = kelly.compute(params)
        kelly_fraction = max(0.01, min(result.f_star, params.leverage_max))
    except Exception as exc:
        logger.warning("FractionalKelly computation failed: %s", exc)
        kelly_fraction = 0.01

    # Convert to lot size using standard FX conventions.
    #
    # atr_val is a CONSTANT, not a measurement. It used to be wrapped in
    # `from quant_nanggroe.hedge_fund.hedge_fund import calc_atr` inside a bare
    # `except Exception: pass`, but hedge_fund.py does not define calc_atr at
    # all, so the import raised every single time and the handler discarded it.
    # The block computed nothing; it only looked like it did.
    #
    # The real calc_atr is hedge_fund.utils.indicators.calc_atr(df, ...), which
    # takes an OHLCV DataFrame (or opens an MT5 session for a symbol string).
    # Neither is available here, and inventing either would be a fabricated
    # number feeding a position size. So the conservative default stands and is
    # named as a constant rather than dressed up as a measurement.
    #
    # Consequence, stated plainly: stop distance is fixed, so lot size does not
    # adapt to volatility. That is a real limitation of this sizing path, not
    # a tuned parameter. Anything needing volatility-scaled sizing must call
    # AutonomousPipeline._compute_atr, which has real OHLCV.
    contract_size = 100000.0
    pip_size = 0.0001
    atr_val = 0.0010  # constant default, NOT a measured ATR
    sl_dist = max(atr_val * 2, 0.0010)
    sl_pips = sl_dist / pip_size if pip_size > 0 else sl_dist / 0.0001
    dollar_per_pip_per_lot = contract_size * pip_size

    risk_amount = balance * kelly_fraction
    raw_lot = (risk_amount / (sl_pips * dollar_per_pip_per_lot)) if (sl_pips * dollar_per_pip_per_lot) > 0 else 0.01
    conf = max(0.1, min(1.0, confidence))
    lot = round(raw_lot * conf, 2)
    lot = max(0.01, lot)
    notional_cap_lot = max(0.01, round((balance * kelly_fraction * 2) / (1.0 / contract_size) if contract_size > 0 else 0.02, 2))
    lot = min(lot, notional_cap_lot)
    lot = max(0.01, lot)

    return json.dumps({
        "symbol": symbol.upper(),
        "lot_size": lot,
        "kelly_fraction": round(kelly_fraction, 4),
        "f_star": round(kelly_fraction, 4),
        "risk_amount": round(risk_amount, 2),
        "_source": "FractionalKelly",
    }, indent=2, default=str)


EXECUTION_TOOLS = [submit_order, cancel_order, get_fills, kelly_lot_size]
