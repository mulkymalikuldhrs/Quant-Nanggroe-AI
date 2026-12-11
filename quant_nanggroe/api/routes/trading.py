"""Trading API routes."""

from __future__ import annotations

import asyncio
import logging
import math
import os
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.api.schemas import (
    OrderRequest,
    OrderResponse,
    PositionResponse,
    PositionsResponse,
    RiskCheckpointResult,
    RiskCheckRequest,
    RiskCheckResponse,
    TradeHistoryItem,
    TradeHistoryResponse,
)
from quant_nanggroe.engine.execution.base import (
    AccountInfo,
    Broker,
)
from quant_nanggroe.engine.execution.base import (
    Order as ExecOrder,
)
from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied

logger = logging.getLogger(__name__)
router = APIRouter()

_LIVE_TRADING_ENV = "QNA_LIVE_TRADING"


class LiveTradingDisabled(RuntimeError):
    """A live-exposure action was attempted while live trading is disabled.

    Distinct from a risk-gate veto: the gate pipelines decide *whether* an
    action is allowed, this decides whether live exposure exists at all. Both
    deny; only this one is a deployment-mode fact, so the API reports it as
    403 with its own reason rather than as a broker failure.
    """


def live_trading_enabled() -> bool:
    """True only for an explicit ``QNA_LIVE_TRADING=1``. Anything else is off."""
    return os.environ.get(_LIVE_TRADING_ENV, "0") == "1"


def require_live_exposure_enabled(action: str = "open or increase exposure") -> None:
    """Fail closed when live mode is off and an action would add live exposure.

    Deliberately NOT applied to risk-reducing operations: close, reduce,
    cancel, or tighten a stop must remain executable while live mode is off,
    or the operator is trapped inside an existing position.
    """
    if not live_trading_enabled():
        raise LiveTradingDisabled(
            f"Live trading is disabled ({_LIVE_TRADING_ENV} is not '1'): "
            f"refusing to {action}. Risk-reducing operations (close, reduce, "
            "cancel, tighten stop) remain allowed."
        )


class ExchangeBrokerAdapter(Broker):
    """Bridge the live ExchangeManager (MT5/crypto) into ExecutionManager.

    ExecutionManager expects an ``execution.base.Broker``; the live brokers in
    ExchangeManager implement a different ``exchange.base.ExchangeInterface``. This
    adapter delegates every execution call to the ExchangeManager's failover path,
    so a POST /api/trading/order actually reaches a real broker after passing the
    kill-switch + constitutional risk-manager guards.
    """

    def __init__(
        self,
        exchange_manager,
        *,
        account_name: str | None = None,
        account_login: int = 0,
    ) -> None:
        self._em = exchange_manager
        self._account_name = account_name
        self._account_login = int(account_login or 0)

    @property
    def name(self) -> str:
        if self._account_name:
            return f"exchange_account:{self._account_name}"
        return "exchange_manager"

    @property
    def login(self) -> int:
        return self._account_login

    @property
    def is_connected(self) -> bool:
        return True  # ExchangeManager handles per-broker health internally

    async def connect(self) -> bool:
        return True

    async def disconnect(self) -> None:
        return None

    async def get_account(self) -> AccountInfo:
        try:
            if self._account_name:
                portfolio = await self._em.get_portfolio(self._account_name)
            else:
                portfolio = await self._em.get_aggregated_portfolio()
            return AccountInfo(
                balance=portfolio.cash,
                equity=portfolio.cash + portfolio.total_market_value,
                buying_power=portfolio.cash,
            )
        except Exception as exc:
            # A broker we cannot read is not an account with no money. A
            # balance of 0.0 renders as "$0.00", which is a measurement, not
            # an absence — and it is the one value a risk check reads to decide
            # whether trading is safe. Propagate the failure.
            logger.error("get_account_failed: %s", exc)
            raise

    async def get_positions(self):
        if self._account_name:
            return await self._em.get_positions(self._account_name)
        portfolio = await self._em.get_aggregated_portfolio()
        return [
            type("_P", (), {"symbol": s, "quantity": p.quantity})()
            for s, p in portfolio.positions.items()
        ]

    async def get_price(self, symbol: str) -> float:
        if self._account_name:
            ticker = await self._em.get_ticker(symbol, preferred=self._account_name)
        else:
            ticker = await self._em.get_ticker(symbol)
        return float(ticker.last_price)

    async def get_current_price(self, symbol: str, side: str = "buy") -> float:
        """Side-aware executable quote for risk measurement and submission.

        BUY pays the ask, SELL receives the bid. A missing or non-positive
        side price falls back to last only when that is itself positive; the
        caller still rejects anything non-finite, so this cannot manufacture
        a price that was never quoted.
        """
        ticker = await self._em.get_ticker(symbol, preferred=self._account_name)
        px = ticker.ask if str(side).lower() == "buy" else ticker.bid
        if px is None or float(px) <= 0:
            px = ticker.last_price
        return float(px)

    async def get_order(self, order_id: str):
        return None

    async def _verify_risk_reducing(self, order: ExecOrder, metadata: dict) -> bool:
        """Return True only when the broker's own book proves a close/reduce.

        A client-asserted ``reduce_only``/``risk_reducing`` flag is a request,
        not evidence. Trusting it would let a caller exempt an exposure-adding
        order from the live-mode gate. The claim is checked against broker
        truth: a position must exist on the same instrument, on the OPPOSITE
        side, and the order may not exceed that position's quantity.

        Anything unreadable or ambiguous is NOT risk-reducing — fail closed.
        """
        requested = bool(
            metadata.get("risk_reducing") or metadata.get("reduce_only")
        )
        if not requested:
            return False
        try:
            positions = await self.get_positions()
            order_qty = float(order.quantity)
        except Exception as exc:
            logger.warning(
                "risk_reducing_unverified: position read failed: %s", exc
            )
            return False
        if not (order_qty > 0 and math.isfinite(order_qty)):
            return False
        incoming_buy = str(order.side.value).lower() in ("buy", "long")
        symbol = str(order.symbol).upper().split(".")[0]
        for position in positions or []:
            pos_symbol = str(getattr(position, "symbol", "")).upper().split(".")[0]
            if pos_symbol != symbol:
                continue
            raw_side = getattr(position, "side", None)
            pos_side = str(getattr(raw_side, "value", raw_side) or "").lower()
            if pos_side not in ("long", "short", "buy", "sell"):
                # A position whose direction cannot be read cannot prove that
                # this order reduces it.
                return False
            if (pos_side in ("long", "buy")) == incoming_buy:
                # Same side: this order adds to the position, not reduces it.
                return False
            try:
                pos_qty = float(getattr(position, "quantity", 0) or 0)
            except (TypeError, ValueError):
                return False
            if pos_qty <= 0:
                return False
            return order_qty <= pos_qty
        return False

    async def submit_order(self, order: ExecOrder):
        from quant_nanggroe.types.orders import OrderSide as EmSide
        from quant_nanggroe.types.orders import OrderType as EmType
        # execution.base uses UPPERCASE enum values ("BUY"); exchange.types uses
        # lowercase ("buy"). Normalize to the exchange convention.
        side = EmSide(order.side.value.lower())
        otype = EmType(order.order_type.value.lower())
        metadata = order.metadata or {}
        # This adapter is the API-to-live-broker choke point: every route that
        # reaches a real broker passes through here. Gate ADDING exposure on
        # live mode being explicitly on, after the execution manager's own
        # guards have run. A risk-reducing order skips only the env gate (it
        # still passes every existing guard), and only once the broker's book
        # proves the reduction — never on the client's say-so.
        risk_reducing = await self._verify_risk_reducing(order, metadata)
        if not risk_reducing:
            require_live_exposure_enabled(
                f"submit {side.value} {order.quantity} {order.symbol}"
            )
        placed = await self._em.place_order(
            symbol=order.symbol,
            side=side,
            order_type=otype,
            quantity=order.quantity,
            price=order.price,
            stop_price=order.stop_price,
            strategy_name=metadata.get("strategy_name"),
            notes=metadata.get("notes"),
            # Derived from broker truth, never copied from client metadata.
            risk_reducing=risk_reducing,
            account_name=self._account_name,
        )
        status_val = placed.status.value if hasattr(placed.status, "value") else str(placed.status)
        order.status = type(order.status)(status_val.upper())
        order.metadata = getattr(placed, "metadata", {}) or {}
        return order

    async def cancel_order(self, order_id: str) -> bool:
        return False


def _get_execution_manager(http_request: Request):
    """Retrieve the singleton ExecutionManager from services, with ExchangeManager bridge.

    The ExecutionManager is ALWAYS wired with the constitutional RiskManager and
    KillSwitch so every order is enforced (no override path). A trade that breaches
    the daily/weekly loss budget or a halt is vetoed before it reaches the broker.

    The ExecutionManager is also bridged to the live ExchangeManager (MT5 /
    crypto), so executes_order actually reaches a real broker instead of a phantom
    mode. Without this bridge, execute_order routes to a broker that was
    never registered and silently returns None (no fill, no error).
    """
    from quant_nanggroe.services import get_execution_manager

    em = get_execution_manager(http_request.app)

    # Bridge: ensure the live ExchangeManager is registered as a broker.
    # The adapter is idempotent — adding it twice is a no-op if already present.
    if not hasattr(em, "_exchange_bridge_added"):
        em.add_broker(ExchangeBrokerAdapter(_get_exchange_manager(http_request)))
        em._exchange_bridge_added = True
    return em


def ensure_account_broker(
    execution_manager,
    exchange_manager,
    account_name: str,
    account_login: int,
) -> None:
    """Register the account-bound bridge for one named exchange account.

    The default bridge routes by symbol/primary and cannot prove which login
    it reached. This adapter carries the login, so ``_route_order`` selects it
    only for an order that names that account. A conflicting login already
    registered under the same name is a hard error, never an overwrite.
    """
    login = int(account_login or 0)
    if login <= 0:
        raise ValueError("account_login must be positive")
    name = f"exchange_account:{account_name}"
    existing = execution_manager.get_broker(name)
    if existing is not None:
        if int(getattr(existing, "login", 0) or 0) != login:
            raise RuntimeError(
                f"account bridge {name!r} is bound to a different login"
            )
        return
    execution_manager.add_broker(
        ExchangeBrokerAdapter(
            exchange_manager,
            account_name=account_name,
            account_login=login,
        ),
    )


def _build_checkpoints(result: dict[str, Any]) -> dict[str, RiskCheckpointResult]:
    """Build the per-checkpoint map from a real RiskManager.check_trade result.

    No producer anywhere in the tree emits a "checkpoints" key for this path:
    engine/risk/checks.py:429 and manager.py emit "failed_checkpoints" (a list
    of reason strings) plus "reasons"/"warnings". The route used to read
    result.get("checkpoints", {}), so the endpoint whose docstring promises
    "9-checkpoint risk validation" returned an empty map on EVERY call,
    including on a VETO — and an empty map reads as "no problems found".

    Every entry here is sourced from a key that is actually present, so
    `passed=False` can only be produced by a gate that genuinely failed.
    A missing key raises rather than defaulting to a passing checkpoint.
    """

    failed_raw = result.get("failed_checkpoints")
    if failed_raw is None:
        raise KeyError("failed_checkpoints missing from risk-check result")
    failed = {str(x) for x in failed_raw}

    reasons = [str(r) for r in (result.get("reasons") or [])]
    warnings = [str(w) for w in (result.get("warnings") or [])]
    reason = result.get("reason")

    out: dict[str, RiskCheckpointResult] = {}
    for name in sorted(failed):
        detail = f"{name}: {reason}" if reason else name
        out[name] = RiskCheckpointResult(
            name=name,
            value=detail,
            limit="constitutional",
            passed=False,
        )

    # Surface the engine's other reported signals too, so the veto reasons the
    # gate actually recorded are visible to the caller rather than dropped.
    for name, detail in (("reasons", reasons), ("warnings", warnings)):
        if detail:
            out.setdefault(
                name,
                RiskCheckpointResult(
                    name=name,
                    value="; ".join(detail),
                    limit="informational",
                    passed=True,
                ),
            )
    return out


def _checkpoints_reported(result: dict[str, Any]) -> bool:
    """True when the gate actually reported checkpoint data.

    Drives the `checkpoints_reported` flag: an empty map with no flag reads as
    "all checkpoints passed", which is exactly the lie this endpoint was
    serving. False means "the gate told us nothing", not "everything is fine".
    """
    return "failed_checkpoints" in result


def _find_permission_denial(em: Any, order_id: str) -> dict[str, Any] | None:
    """Return the audit entry proving a TradingPermissionDenied fired, if any.

    The ExecutionManager catches the raised TradingPermissionDenied and
    returns None, recording `EXECUTION_FAILED` with
    `error_type="TradingPermissionDenied"` in its audit log
    (engine/execution/manager.py:540-548). Scanning the newest entry for this
    order recovers the true cause after the exception has been swallowed.

    Returns None when the order was refused by something else, which is the
    only case in which a caller may treat the refusal as a plain guard block.
    """
    try:
        entries = em.get_audit_log()
    except Exception:
        return None
    for entry in reversed(entries):
        if not isinstance(entry, dict) or entry.get("order_id") != order_id:
            continue
        if entry.get("error_type") == "TradingPermissionDenied":
            return entry
        return None
    return None


LIVE_TRADING_DISABLED_DETAIL = (
    "Live trading is disabled (QNA_LIVE_TRADING is not '1'): no order was "
    "sent to a broker. Risk-reducing operations (close, reduce, cancel, "
    "tighten stop) remain allowed."
)


def find_live_trading_refusal(em: Any, order_id: str) -> dict[str, Any] | None:
    """Recover a LiveTradingDisabled that the execution manager swallowed.

    `ExecutionManager.execute_order` catches every exception raised by
    `broker.submit_order` (including this one), records `EXECUTION_FAILED`
    with `error_type="LiveTradingDisabled"`, and returns None. Without reading
    that audit entry back, a deployment-mode refusal would surface as a
    generic "no fill" and be indistinguishable from a broker fault.
    """
    try:
        entries = em.get_audit_log()
    except Exception:
        return None
    for entry in reversed(entries):
        if not isinstance(entry, dict) or entry.get("order_id") != order_id:
            continue
        if entry.get("error_type") == "LiveTradingDisabled":
            return entry
        return None
    return None


def _get_exchange_manager(http_request: Request):
    """Retrieve the singleton ExchangeManager from services."""
    from quant_nanggroe.services import get_exchange_manager
    return get_exchange_manager(http_request.app)


@router.post("/order", response_model=OrderResponse)
async def place_order(request: OrderRequest, http_request: Request) -> OrderResponse:
    """Place a trade order.

    Submits an order through the ExecutionManager guard pipeline for
    validation and execution. The guard pipeline enforces cooldown,
    max-position, and whitelist checks before routing to a broker.

    Args:
        request: OrderRequest with order details.
        http_request: HTTP request for accessing app state.

    Returns:
        OrderResponse with order status.
    """
    from quant_nanggroe.security.auth import require_role
    require_role(http_request)

    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderStatus, OrderType

    # Map direction string to OrderSide enum
    try:
        side = OrderSide(request.direction.upper())
    except ValueError:
        return OrderResponse(
            order_id="",
            status="REJECTED",
            symbol=request.symbol,
            direction=request.direction,
            quantity=request.quantity,
        )

    # Map order type string
    try:
        order_type = OrderType(request.order_type.upper())
    except ValueError:
        order_type = OrderType.MARKET

    # Build the Order object for the execution manager
    order = Order(
        id=str(uuid.uuid4()),
        symbol=request.symbol,
        side=side,
        order_type=order_type,
        quantity=request.quantity,
        price=request.price,
        stop_price=request.stop_loss,
        stop_loss=request.stop_loss,
        take_profit=request.take_profit,
        status=OrderStatus.PENDING,
        # Carry attribution through to the broker so place_order can stamp
        # this order's own magic. An omitted strategy stays absent and is
        # recorded as UNKNOWN_MAGIC — never credited to a default.
        metadata={"strategy_name": request.strategy} if request.strategy else {},
    )

    em = _get_execution_manager(http_request)

    try:
        fill = await em.execute_order(order)

        if fill is not None:
            return OrderResponse(
                order_id=order.id,
                status="FILLED",
                symbol=request.symbol,
                direction=request.direction,
                quantity=request.quantity,
                filled_price=fill.price,
                timestamp=datetime.now(),
            )
        # execute_order returned no fill. A LiveTradingDisabled raised by the
        # exchange bridge is swallowed into `None` too, so check it first;
        # otherwise a deployment-mode refusal would be reported as a guard
        # block (409) and the caller could not tell it from a risk veto.
        if find_live_trading_refusal(em, order.id) is not None:
            raise HTTPException(status_code=403, detail=LIVE_TRADING_DISABLED_DETAIL)
        # Distinguish the constitutional gate refusal from an ordinary guard
        # block: the ExecutionManager swallows the raised
        # TradingPermissionDenied into `None`
        # (engine/execution/manager.py:540-548), but it always records the
        # cause in its audit log. Reading it back is what stops a 403-worthy
        # denial from being reported as a generic guard rejection.
        denial = _find_permission_denial(em, order.id)
        if denial is not None:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Trading denied by constitutional permission gate "
                    f"({denial.get('error_type')}): {denial.get('error')}"
                ),
            )
        raise HTTPException(
            status_code=409,
            detail="Order rejected by a risk guard or broker (no fill produced).",
        )

    except LiveTradingDisabled as exc:
        # Raised directly by the exchange bridge (or by an in-process caller
        # of execute_order that did not swallow it). 403: a deployment-mode
        # refusal, never a broker fault, so it must not become a 502.
        logger.warning("order_refused_live_disabled symbol=%s reason=%s", request.symbol, exc)
        raise HTTPException(
            status_code=403, detail=LIVE_TRADING_DISABLED_DETAIL
        ) from exc

    except TradingPermissionDenied as exc:
        # Raised directly (un-swallowed) — must never share a shape with a
        # transient failure. 403 + the gate's own reason code.
        logger.warning(
            "order_denied_by_permission_gate symbol=%s strategy=%s reason=%s",
            request.symbol, getattr(exc, "strategy", None), getattr(exc, "reason", exc),
        )
        raise HTTPException(
            status_code=403,
            detail=f"Trading denied by constitutional permission gate: {exc.reason}",
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        logger.error("place_order_failed symbol=%s error=%s", request.symbol, exc)
        raise HTTPException(
            status_code=502,
            detail=f"Order execution failed: {type(exc).__name__}",
        ) from exc


@router.get("/positions", response_model=PositionsResponse)
async def get_positions(http_request: Request) -> PositionsResponse:
    """Get all open positions.

    Queries real positions from the broker through the ExchangeManager's
    aggregated portfolio endpoint.

    Args:
        http_request: HTTP request for accessing app state.

    Returns:
        PositionsResponse with current portfolio positions.
    """
    try:
        em = _get_exchange_manager(http_request)
        portfolio = await em.get_aggregated_portfolio()

        positions = []
        for symbol, pos in portfolio.positions.items():
            positions.append(
                PositionResponse(
                    ticker=symbol,
                    amount=pos.quantity,
                    avg_price=pos.entry_price,
                    current_price=pos.current_price,
                    pnl=pos.market_value - pos.cost_basis if pos.cost_basis > 0 else 0.0,
                )
            )

        return PositionsResponse(
            positions=positions,
            total_count=len(positions),
        )
    except Exception as exc:
        # "0 open positions" and "we could not reach the broker" are different
        # facts, and only the first is good news. A flat book read during a
        # broker outage is precisely how a live exposure looks absent.
        logger.error("get_positions_failed error=%s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Positions unavailable — broker read failed: {exc}",
        )


@router.get("/trades", response_model=TradeHistoryResponse)
async def get_trade_history(limit: int = 50, http_request: Request = None) -> TradeHistoryResponse:
    """Get trade history.

    Retrieves the execution audit log from the ExecutionManager, which
    records every order submission, guard block, and execution failure.

    Args:
        limit: Maximum number of trades to return.
        http_request: HTTP request for accessing app state.

    Returns:
        TradeHistoryResponse with recent trade records.
    """
    try:
        em = _get_execution_manager(http_request)
        audit_log = em.get_audit_log()

        # Convert audit log entries to TradeHistoryItem objects
        trades = []
        for entry in audit_log[-limit:]:
            action = entry.get("action", "UNKNOWN")
            trades.append(
                TradeHistoryItem(
                    id=entry.get("order_id", str(uuid.uuid4())[:8]),
                    timestamp=datetime.now(),
                    ticker=entry.get("symbol", ""),
                    action=action,
                    amount=entry.get("quantity", 0.0),
                    # An audit entry records that an action was ATTEMPTED; it
                    # does not carry an execution price. Reporting price=0.0,
                    # total_value=0.0, fees=0.0 invented a fill that may never
                    # have happened, at a price of zero, into a table the
                    # dashboard reads as executed trades.
                    price=None,
                    total_value=None,
                    fees=None,
                )
            )

        # Also include filled trades from the fill tracker
        fill_tracker = em.fill_tracker
        for fill_id, fill in list(fill_tracker._fills.items())[-limit:]:
            trades.append(
                TradeHistoryItem(
                    id=fill.id,
                    timestamp=datetime.fromisoformat(fill.timestamp) if isinstance(fill.timestamp, str) else fill.timestamp,
                    ticker=fill.symbol,
                    action=fill.side.value,
                    amount=fill.quantity,
                    price=fill.price,
                    total_value=fill.quantity * fill.price,
                    fees=fill.commission,
                )
            )

        # Sort by most recent and apply limit
        trades = sorted(trades, key=lambda t: t.timestamp, reverse=True)[:limit]

        return TradeHistoryResponse(
            trades=trades,
            total_count=len(trades),
            limit=limit,
        )
    except Exception as exc:
        # An empty trade history is a real, meaningful state (no trades yet).
        # This exception path manufactured that same shape while meaning
        # "the audit log could not be read" — erasing the record a caller
        # would otherwise see was missing.
        logger.error("get_trade_history_failed error=%s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Trade history unavailable — audit log read failed: {exc}",
        )


@router.post("/risk-check", response_model=RiskCheckResponse)
async def risk_check(request: RiskCheckRequest, http_request: Request) -> RiskCheckResponse:
    """Run 9-checkpoint risk validation on a proposed trade.

    Evaluates the trade through the constitutional risk management system.

    Args:
        request: RiskCheckRequest with trade details.
        http_request: HTTP request for accessing app state.

    Returns:
        RiskCheckResponse with verdict and checkpoint details.
    """
    from quant_nanggroe.services import get_risk_manager

    try:
        rm = get_risk_manager(http_request.app)
        stop_loss = request.stop_loss or (request.entry * 0.99)
        result = rm.check_trade(
            symbol=request.symbol,
            direction=request.direction,
            lot_size=request.lot_size,
            entry=request.entry,
            stop_loss=stop_loss,
            account_balance=request.account_balance,
            take_profit=request.take_profit,
            strategy=request.strategy,
            regime=request.regime,
        )
        return RiskCheckResponse(
            symbol=result.get("symbol", request.symbol),
            direction=result.get("direction", request.direction),
            lot_size=request.lot_size,
            entry=request.entry,
            stop_loss=request.stop_loss,
            take_profit=request.take_profit,
            risk_pct=result.get("risk_pct", 0.0),
            rr_ratio=result.get("rr_ratio", 0.0),
            verdict=result.get("verdict", "UNKNOWN"),
            checkpoints=_build_checkpoints(result),
            checkpoints_reported=_checkpoints_reported(result),
            veto_count_total=result.get("veto_count_total", 0),
            approval_count_total=result.get("approval_count_total", 0),
        )
    except Exception as exc:
        # Fail-closed: an errored check is NOT "no problems found". Report the
        # failure explicitly and flag checkpoints_reported=False so an empty
        # map can never be misread as a clean bill of health.
        logger.error("risk_check_failed", extra={"error": str(exc)})
        return RiskCheckResponse(
            symbol=request.symbol,
            direction=request.direction,
            lot_size=request.lot_size,
            entry=request.entry,
            stop_loss=request.stop_loss,
            take_profit=request.take_profit,
            risk_pct=0.0,
            verdict="ERROR",
            checkpoints={},
            checkpoints_reported=False,
        )


@router.get("/orders", response_model=TradeHistoryResponse)
async def get_orders(limit: int = 50, http_request: Request = None) -> TradeHistoryResponse:
    """Get all orders (alias for /trades for frontend compat)."""
    return await get_trade_history(limit=limit, http_request=http_request)


@router.get("/pending")
async def get_pending_orders(http_request: Request) -> dict:
    """List orders the execution manager still considers open.

    ``/orders`` is an alias of closed trade history and must not be used to
    populate a pending-order table: a filled trade is not a working order.
    """
    em = _get_execution_manager(http_request)
    open_orders = em.order_manager.get_open_orders()
    orders = [
        {
            "id": order.id,
            "ticket": order.metadata.get("ticket") or order.metadata.get("position_ticket"),
            "symbol": order.symbol,
            "side": order.side.value if hasattr(order.side, "value") else str(order.side),
            "quantity": order.quantity,
            "price": order.price,
            "status": order.status.value if hasattr(order.status, "value") else str(order.status),
            "created_at": order.created_at,
        }
        for order in sorted(open_orders, key=lambda o: o.created_at or "", reverse=True)
    ]
    return {"orders": orders, "total_count": len(orders)}


@router.delete("/order/{order_id}")
async def cancel_order(order_id: str, http_request: Request) -> dict:
    """Cancel an open order by ID."""
    from quant_nanggroe.security.auth import require_role
    require_role(http_request)
    try:
        em = _get_execution_manager(http_request)
        success = await em.cancel_order(order_id.replace("order-", ""))
        return {"success": success, "order_id": order_id}
    except Exception as exc:
        logger.warning("cancel_order_failed id=%s error=%s", order_id, exc)
        return {"success": False, "order_id": order_id, "error": str(exc)}


@router.get("/exchanges")
async def get_exchanges(http_request: Request) -> dict:
    """Get connected exchanges and their status."""
    try:
        em = _get_exchange_manager(http_request)
        registrations = em._registrations if hasattr(em, "_registrations") else {}
        exchanges = [
            {"id": name, "name": name, "type": "Equity", "status": "connected" if reg.connected else "disconnected"}
            for name, reg in registrations.items()
        ]
        return {"exchanges": exchanges, "count": len(exchanges)}
    except Exception as exc:
        # "0 exchanges registered" and "the registry could not be read" are
        # different states, and the second is far more likely to mean something
        # is wrong than that nothing is configured.
        logger.error("get_exchanges_failed error=%s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Exchange registry unavailable: {exc}",
        )


@router.post("/slice-order")
async def slice_order(request: dict, http_request: Request) -> dict:
    """Refuse order slicing until a scheduler actually executes the plan.

    The old handler returned a list of slices all marked ``"pending"`` and
    nothing ever scheduled or executed them. A caller could not distinguish
    "five orders are queued" from "the endpoint fabricated five rows"; an
    execution status that no component owns is a lie in the ledger. Until a
    scheduler exists behind the sanctioned gateway, 501 is the only truthful
    answer.
    """
    from quant_nanggroe.security.auth import require_role
    require_role(http_request)
    raise HTTPException(
        status_code=501,
        detail="Order slicing is not implemented; no slices were scheduled",
    )


# ── Hedge-fund cycle (wires strategy -> risk -> execution -> portfolio) ──
from typing import Dict, Optional  # noqa: E402

from pydantic import BaseModel  # noqa: E402

# ponytail: lazy import — trading_loop stub is broken (dead AutonomousAgent);
# defer failure to call time so routes package (incl. macro) can load


class CycleRequest(BaseModel):
    symbol: str = "AAPL"
    strategy: str = "trend_follow"
    quantity: float = 10.0


class CycleResponse(BaseModel):
    symbol: str
    signal: str
    confidence: float
    order: Optional[Dict[str, Any]] = None
    portfolio: Dict[str, Any] = {}
    error: Optional[str] = None


@router.post("/cycle", response_model=CycleResponse)
async def trading_cycle(request: CycleRequest, http_request: Request) -> CycleResponse:
    """Retired: this cycle entry point does not exist.

    `run_cycle` has never existed: engine/trading_loop.py defined only
    `class TradingLoop`, which nothing constructs, and imported two names that
    never existed (AutonomousAgent, and a FinalDecider it never used because it
    called `self.decider`). The module has been deleted.

    Answering 501 states that fact directly. It must be answered BEFORE any
    ExchangeManager access: the old body lazily called `em.connect_all()` on
    the way to its own refusal, so a request for a capability that does not
    exist still drove the process-global MT5 terminal. The live cycle is
    POST /api/autonomous/evaluate.
    """
    # FIX S5: Require TRADER+ role for cycle execution
    from quant_nanggroe.security.auth import require_role
    require_role(http_request)
    raise HTTPException(
        status_code=501,
        detail=(
            "trading cycle is not implemented: engine/trading_loop.py was removed "
            "(it defined an unwired TradingLoop and imported names that "
            "never existed). Use POST /api/autonomous/evaluate."
        ),
    )

# ── Purified Engine Routes — REMOVED 2026-09-30 ────────────────────
# See the note near the bottom of this file. `engine_production_bridge_purified`
# does not exist, so these could never work; three of them reported a failed
# capability as HTTP 200, and two of the rest bypassed every QNA gate by
# talking to MetaTrader5 directly.


@router.get("/accounts")
async def list_accounts() -> dict:
    """Return every MT5 account QNA can see (auto-detected terminals + config).

    GATE-6: dashboard monitors ALL accounts, not just the traded one.
    Fail-closed: empty list if MT5 is unavailable — never a fabricated account.

    Each row carries its account-policy verdict. Without it the endpoint looks
    identical whether every account is tradeable or all of them are refused:
    discovery answers "which account is logged in?", not "may QNA trade it?".
    An operator hitting a refused account saw only a log line and an accounts
    list that looked perfectly healthy.
    """
    from quant_nanggroe.engine.execution.account_discovery import discover_accounts
    from quant_nanggroe.engine.execution.account_policy import (
        evaluate_account,
        partition_accounts,
    )
    from quant_nanggroe.engine.execution.account_type import AccountType

    try:
        # account discovery enumerates MT5 terminals through the native module;
        # that is blocking I/O and measured at 1.6 s per call, which stalls the
        # whole API when run on the event loop.
        accounts = await asyncio.to_thread(discover_accounts)
    except Exception as e:
        raise HTTPException(500, f"account discovery failed: {e}")

    rows = []
    for acct in accounts:
        row = acct.to_dict()
        # Forward the discovered account type: a demo account must be shown
        # as tradable here for the same reason it is tradable in the order
        # path, or the operator cannot see why one account is refused.
        verdict = evaluate_account(
            getattr(acct, "login", None),
            str(getattr(acct, "server", "") or ""),
            getattr(acct, "account_type", AccountType.UNKNOWN),
        )
        row["tradable"] = verdict.may_trade
        row["policy_status"] = verdict.status.value
        row["policy_reason"] = verdict.reason
        rows.append(row)

    tradable, refused = partition_accounts(accounts)
    return {
        "accounts": rows,
        "count": len(rows),
        "tradable_count": len(tradable),
        "refused_count": len(refused),
        # Explicit, so "none are tradable" cannot be misread as "nothing
        # discovered". The refusal reason is the actionable part.
        "any_tradable": bool(tradable),
    }
