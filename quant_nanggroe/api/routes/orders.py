"""Order gateway proxy — sanctioned path for all order operations.

Mounted at /api/orders. Every order that reaches MetaTrader5 must pass the
same decisions before ``order_send``: the kill switch, the trading-permission
(OOS edge) gate, and the constitutional risk / position-size gate.

The proxy delegates to ``send_order_request`` in engine/execution/order_gateway.py
which is the single sanctioned order path. Raw broker calls are a suspected
bypass until traced.
"""

from __future__ import annotations

import inspect
import logging
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from quant_nanggroe.engine.execution.account_type import AccountType
from quant_nanggroe.engine.execution.order_gateway import (
    OrderGatewayRefused,
    send_order_request,
)

logger = logging.getLogger(__name__)
router = APIRouter()


class PlaceOrderRequest(BaseModel):
    symbol: str
    side: str  # BUY | SELL
    order_type: str = "MARKET"  # MARKET | LIMIT | STOP | STOP_LIMIT
    quantity: float
    price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    strategy: Optional[str] = None
    # A REQUEST, not an assertion: the gateway exempts the order from the
    # kill switch, admission, permission, and size gates when it is true, so
    # the route verifies it against broker positions before forwarding it.
    risk_reducing: bool = False


class OrderResponse(BaseModel):
    order_id: str
    status: str
    symbol: str
    side: str
    quantity: float
    price: Optional[float] = None
    timestamp: str


class GatewayOutcomeRefused(Exception):
    """The broker's send result is a refusal, not a submission."""


def _result_field(result: Any, name: str, default: Any = None) -> Any:
    if isinstance(result, dict):
        return result.get(name, default)
    return getattr(result, name, default)


def _outcome_response(result: Any, body: PlaceOrderRequest) -> OrderResponse:
    """Translate the broker's real send result; never fabricate "SENT".

    The gateway returns ``broker.order_send(...)`` untouched, so a refusal
    (retcode != 10009/10010) and a missing outcome are both returned to the
    caller as errors. This route used to discard the result and answer with a
    freshly generated UUID and status ``SENT``, which made every vetoed,
    rejected, or never-sent order look accepted.
    """
    from quant_nanggroe.engine.execution.brokers.retcodes import (
        classify_retcode,
        is_complete_fill,
        is_partial_fill,
        RETCODE_DONE,
        RETCODE_DONE_PARTIAL,
    )

    retcode = _result_field(result, "retcode")
    name = _result_field(result, "retcode_name") or _result_field(result, "comment")
    if retcode is None:
        raise GatewayOutcomeRefused(
            f"ORDER_OUTCOME_UNKNOWN: broker returned {type(result).__name__} "
            "without a retcode; the order may or may not have been sent."
        )
    try:
        code = int(retcode)
    except (TypeError, ValueError) as exc:
        raise GatewayOutcomeRefused(
            f"ORDER_OUTCOME_UNKNOWN: non-numeric retcode {retcode!r}"
        ) from exc

    if code == RETCODE_DONE or is_complete_fill(code, name):
        status = "FILLED"
    elif code == RETCODE_DONE_PARTIAL or is_partial_fill(code, name):
        status = "PARTIALLY_FILLED"
    else:
        verdict = classify_retcode(code, name)
        raise GatewayOutcomeRefused(
            f"ORDER_REFUSED_BY_BROKER: {verdict.error_class.value} "
            f"(retcode {code}, {verdict.name or 'unnamed'}) — {verdict.message}"
        )

    ticket = _result_field(result, "order") or _result_field(result, "order_id")
    filled_price = _result_field(result, "price")
    filled_volume = _result_field(result, "volume")
    return OrderResponse(
        order_id=str(ticket if ticket not in (None, "") else ""),
        status=status,
        symbol=body.symbol,
        side=body.side.upper(),
        quantity=float(filled_volume) if filled_volume not in (None, 0) else body.quantity,
        price=float(filled_price) if filled_price not in (None, 0) else body.price,
        timestamp=datetime.now().isoformat(),
    )


async def _verified_risk_reducing(broker, body: PlaceOrderRequest) -> bool:
    """Return True only when the Rust verifier proves this reduces a position.

    The rule lives in ``qna-reduction-py`` / ``qna-risk-engine``. This route
    only supplies the live book; an unreadable book or an unavailable native
    module is a denial, never a caller-trusted exemption.
    """
    if not body.risk_reducing:
        return False
    try:
        positions = broker.get_positions()
        if inspect.isawaitable(positions):
            positions = await positions
    except Exception as exc:  # noqa: BLE001 - unreadable book is a deny
        logger.warning(
            "risk_reducing_unverified: cannot read broker positions: %s", exc
        )
        return False
    from quant_nanggroe.engine.execution.risk_reduction import verify_risk_reducing

    return verify_risk_reducing(
        body.side, body.quantity, body.symbol, positions or []
    )


@router.post("", response_model=OrderResponse)
async def place_order(body: PlaceOrderRequest, http_request: Request) -> OrderResponse:
    """Place an order through the sanctioned gateway.

    Every order passes kill-switch + permission + size gates before reaching
    the broker. A refusal returns 403/409, never a silent skip.
    """
    from quant_nanggroe.security.auth import require_role
    require_role(http_request)

    try:
        from quant_nanggroe.services import get_execution_manager
        em = get_execution_manager(http_request.app)

        # Resolve the broker from the execution manager's registered brokers.
        # The MT5X CLI adapter has no in-process order_send; it uses the public
        # gate helpers directly. For other brokers, find one exposing order_send.
        broker = None
        for name in getattr(em, "_brokers", {}) or {}:
            b = em._brokers[name]
            if getattr(b, "order_send", None):
                broker = b
                break
        if broker is None:
            # No broker with order_send registered — refuse rather than fabricate.
            raise OrderGatewayRefused("NO_BROKER: no registered broker exposes order_send")

        request = {
            "action": 1 if body.side.upper() == "BUY" else 0,
            "type": 0 if body.order_type.upper() == "MARKET" else 1,
            "symbol": body.symbol,
            "volume": body.quantity,
            "price": body.price or 0.0,
            "sl": body.stop_loss or 0.0,
            "tp": body.take_profit or 0.0,
        }

        account_type = AccountType.UNKNOWN
        # Attempt to read the account type from the exchange manager if available.
        try:
            acct_type = getattr(em, "account_type", None) or AccountType.UNKNOWN
            account_type = acct_type if isinstance(acct_type, AccountType) else AccountType.UNKNOWN
        except Exception:
            pass

        # Verify the client's reduction claim against broker truth before the
        # gateway treats it as an exemption from the kill switch and gates.
        risk_reducing = await _verified_risk_reducing(broker, body)

        result = send_order_request(
            broker,
            request,
            strategy=body.strategy,
            risk_reducing=risk_reducing,
            account_type=account_type,
            direction=body.side.upper(),
            entry=body.price,
            stop_loss=body.stop_loss,
            take_profit=body.take_profit,
            account_balance=None,
            account_login=0,
        )
        return _outcome_response(result, body)
    except GatewayOutcomeRefused as exc:
        logger.error("order_outcome_refused symbol=%s reason=%s", body.symbol, exc)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OrderGatewayRefused as exc:
        logger.warning("order_refused symbol=%s strategy=%s reason=%s",
                       body.symbol, body.strategy, exc)
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("order_proxy_failed symbol=%s error=%s", body.symbol, exc)
        raise HTTPException(
            status_code=502,
            detail=f"Order execution failed: {type(exc).__name__}",
        ) from exc


@router.get("")
async def list_orders(limit: int = 50, http_request: Request = None) -> dict[str, Any]:
    """List recent orders from the execution manager audit log.

    Returns the same shape as /api/trading/orders so frontend callers can
    use either path.
    """
    try:
        from quant_nanggroe.services import get_execution_manager
        em = get_execution_manager(http_request.app)
        audit_log = em.get_audit_log()
        orders = []
        for entry in audit_log[-limit:]:
            orders.append({
                "id": entry.get("order_id", str(uuid.uuid4())[:8]),
                "symbol": entry.get("symbol", ""),
                "side": entry.get("action", "UNKNOWN"),
                "quantity": entry.get("quantity", 0.0),
                "status": entry.get("status", "PENDING"),
                "timestamp": entry.get("timestamp", datetime.now().isoformat()),
            })
        return {"orders": orders, "total": len(orders), "limit": limit}
    except Exception as exc:
        logger.error("list_orders_failed error=%s", exc)
        return {"orders": [], "total": 0, "limit": limit, "error": str(exc)}
