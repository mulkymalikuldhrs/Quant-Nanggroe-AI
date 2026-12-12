"""Brokers API routes — multi-account MT5 (Exness / Valutrades / etc).

Exness, Valutrades, dan broker retail lain TIDAK punya API publik resmi untuk
eksekusi otomatis. Solusinya: jalankan via MetaTrader 5 terminal lokal —
setiap akun = 1 instance MT5 (login + password + server). Quant Nanggroe Algorithmics
connect langsung ke terminal MT5, monitor saldo/portofolio/posisi, dan eksekusi
order per-akun. Semua lewat ExchangeManager yang sudah ada (multi-account +
failover + aggregated portfolio).

Endpoint:
  GET  /api/brokers/                 -> list akun terdaftar + status
  GET  /api/brokers/{name}/account   -> saldo + equity per akun
  GET  /api/brokers/{name}/positions -> posisi terbuka per akun
  GET  /api/brokers/{name}/portfolio -> portofolio lengkap per akun
  POST /api/brokers/{name}/order     -> eksekusi order langsung per akun
  POST /api/brokers/register         -> daftarkan akun MT5 dari config
"""

from __future__ import annotations

import logging
import math
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.engine.execution.base import (
    Order as ExecutionOrder,
)
from quant_nanggroe.engine.execution.base import (
    OrderSide as ExecutionSide,
)
from quant_nanggroe.engine.execution.base import (
    OrderType as ExecutionType,
)
from quant_nanggroe.exchange.base import ExchangeError
from quant_nanggroe.types.orders import Order, OrderSide, OrderType
from quant_nanggroe.types.positions import PositionSide

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_em(request: Request):
    from quant_nanggroe.exchange.manager import ExchangeManager

    if not hasattr(request.app.state, "_services"):
        request.app.state._services = {}
    if "exchange_manager" not in request.app.state._services:
        request.app.state._services["exchange_manager"] = ExchangeManager()
    return request.app.state._services["exchange_manager"]


def _get_execution_manager(request: Request):
    """The ExecutionManager that actually enforces orders.

    `trading.py` owns this helper and has the ExchangeBrokerAdapter bridge
    wired into it; importing it here keeps a single construction path rather
    than a second, differently-wired manager.
    """
    from quant_nanggroe.api.routes.trading import _get_execution_manager as _get

    return _get(request)


def _to_dict(obj) -> Dict[str, Any]:
    """Pydantic v2 safe model_dump."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return dict(obj)


# ponytail: a registered-but-offline MT5 account (terminal not running,
# connect deferred) is the NORMAL state for Exness/Valutrades. Return its
# data-or-empty with 200, not 502. AttributeError = broker doesn't implement
# the method (e.g. paper broker), treat same as offline.
_OFFLINE_OK = (ExchangeError, AttributeError)


async def _safe_positions(em, name: str) -> List[Any]:
    try:
        return await em.get_positions(name)
    except _OFFLINE_OK:
        return []


async def _safe_portfolio(em, name: str):
    try:
        return await em.get_portfolio(name)
    except _OFFLINE_OK:
        return None


def _is_risk_increasing_stop_modification(position, new_stop: float) -> bool:
    """True when a proposed stop widens or removes the protective stop.

    The protective stop is what caps loss on a position, so moving it further
    from price (or dropping it) increases risk and must clear the RiskManager
    gate. Tightening it, or adding one where none exists, reduces risk and is
    always allowed — an operator must be able to cut risk even during a halt.

    ``mt5_broker.modify_position`` treats ``stop_loss=None`` as "leave the
    current stop unchanged", so a None stop never removes protection; callers
    only reach this helper with an explicit numeric stop.
    """
    side = getattr(position, "side", None)
    is_long = str(getattr(side, "value", side)).lower() in ("long", "buy")
    current = float(getattr(position, "stop_loss", None) or 0.0)
    if current <= 0.0:
        # No protective stop today: adding one only reduces risk.
        return False
    # MT5's "no stop" sentinel. Deleting an existing stop is the maximal
    # widen and must clear the same gate as moving it away from price.
    if new_stop <= 0.0:
        return True
    if is_long:
        # LONG stop sits below price: lowering it widens the loss window.
        return new_stop < current
    # SHORT stop sits above price: raising it widens the loss window.
    return new_stop > current



# ---------------------------------------------------------------------------
# List accounts
# ---------------------------------------------------------------------------

@router.get("")
@router.get("/")
async def list_brokers(request: Request):
    em = _get_em(request)
    accounts = []
    for name, reg in em._registrations.items():
        accounts.append({
            "name": name,
            "role": reg.role.value,
            "connected": reg.connected,
            "healthy": reg.healthy,
            "state": reg.exchange.state.value if hasattr(reg.exchange, "state") else "unknown",
        })
    return {"accounts": accounts, "count": len(accounts)}


# ---------------------------------------------------------------------------
# Per-account endpoints
# ---------------------------------------------------------------------------

@router.get("/{name}/account")
async def get_account(name: str, request: Request):
    em = _get_em(request)
    if name not in em._registrations:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    try:
        info = await em._registrations[name].exchange.get_account_info()
        return _to_dict(info)
    except _OFFLINE_OK:
        reg = em._registrations[name]
        return {"name": name, "offline": True, "state": reg.exchange.state.value if hasattr(reg.exchange, "state") else "unknown"}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MT5 query failed: {exc}")


@router.get("/{name}/positions")
async def get_positions(name: str, request: Request):
    em = _get_em(request)
    if name not in em._registrations:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    try:
        positions = await _safe_positions(em, name)
        return {"account": name, "positions": [_to_dict(p) for p in positions], "offline": positions is not None and len(positions) == 0}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MT5 positions failed: {exc}")


@router.get("/{name}/portfolio")
async def get_portfolio(name: str, request: Request):
    em = _get_em(request)
    if name not in em._registrations:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    try:
        pf = await _safe_portfolio(em, name)
        if pf is None:
            return {"account": name, "offline": True, "positions": {}}
        return _to_dict(pf)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MT5 portfolio failed: {exc}")


async def _resolve_account_login(em, name: str) -> int:
    """Return the broker login behind registration ``name``.

    The path segment is an operator label, not an identity. ExecutionManager
    routes only by ``account_login``, so the label must be resolved to the
    login the terminal actually reports. Unknown, unreadable, or zero is a
    refusal: routing an unidentified order would let the manager pick any
    connected broker.
    """
    reg = em._registrations.get(name)
    if reg is None:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    exchange = getattr(reg, "exchange", None)
    if exchange is None:
        raise HTTPException(
            status_code=409,
            detail=f"Account '{name}' has no verified exchange identity",
        )
    for attr in ("login", "account_login"):
        try:
            value = int(getattr(exchange, attr, 0) or 0)
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value
    try:
        info = await exchange.get_account_info()
        login = int(getattr(info, "login", 0) or 0)
    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Account '{name}' identity could not be verified: {exc}",
        ) from exc
    if login <= 0:
        raise HTTPException(
            status_code=409,
            detail=f"Account '{name}' reported no positive login; refusing to route",
        )
    return login


def _base_symbol(symbol: Any) -> str:
    """Strip the broker suffix so ``EURUSD`` matches ``EURUSD.vx``."""
    return str(symbol).upper().split(".")[0]


async def _verified_reduce_only(
    em,
    name: str,
    *,
    symbol: str,
    side: OrderSide,
    quantity: Any,
) -> bool:
    """Return True only when broker positions prove the order reduces one.

    ``reduce_only`` is not merely a broker instruction: ``ExecutionManager``
    reads it from the order metadata to exempt an order from the kill switch,
    the live-quote requirement, and several max-position guards. A client that
    could assert it would buy itself out of the guards before the exchange
    bridge (which independently verifies reductions) is ever reached.

    So the flag is verified here, against broker truth, before the order is
    built: a position must exist on the same base symbol, on the OPPOSITE
    side, with a readable positive quantity at least as large as the order.
    Any read failure, ambiguity, same-side order, or oversize is NOT
    reduce-only (fail closed).
    """
    try:
        order_qty = float(quantity)
    except (TypeError, ValueError):
        return False
    if not (order_qty > 0 and math.isfinite(order_qty)):
        return False
    try:
        positions = await em.get_positions(name)
    except Exception as exc:
        logger.warning(
            "reduce_only_unverified: cannot read positions for %s: %s", name, exc
        )
        return False
    incoming_buy = side == OrderSide.BUY
    symbol_base = _base_symbol(symbol)
    for position in positions or []:
        if _base_symbol(getattr(position, "symbol", "")) != symbol_base:
            continue
        raw_side = getattr(position, "side", None)
        pos_side = str(getattr(raw_side, "value", raw_side) or "").lower()
        if pos_side not in ("long", "short", "buy", "sell"):
            # An unreadable direction cannot prove this order reduces it.
            return False
        if (pos_side in ("long", "buy")) == incoming_buy:
            # Same side: the order adds to the position.
            return False
        try:
            pos_qty = float(getattr(position, "quantity", 0) or 0)
        except (TypeError, ValueError):
            return False
        if pos_qty <= 0:
            return False
        return order_qty <= pos_qty
    return False


@router.post("/{name}/order")
async def place_order(name: str, payload: Dict[str, Any], request: Request):
    from quant_nanggroe.api.routes.trading import (
        LIVE_TRADING_DISABLED_DETAIL,
        LiveTradingDisabled,
        ensure_account_broker,
        find_live_trading_refusal,
    )
    from quant_nanggroe.security.auth import require_role
    require_role(request)
    em = _get_em(request)
    if name not in em._registrations:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    try:
        side = OrderSide(payload["side"].lower())
        otype = OrderType(str(payload.get("type", "market")).lower())
        symbol = str(payload["symbol"])
        quantity = float(payload["quantity"])
        raw_price = payload.get("price")
        price = float(raw_price) if raw_price is not None else None
        if price is not None and price <= 0:
            raise HTTPException(status_code=400, detail="price must be positive")
        # A MARKET order may omit price: the manager resolves a fresh
        # side-aware quote from the selected account's broker before any guard
        # runs. Every other order type must carry its trigger price.
        if price is None and otype != OrderType.MARKET:
            raise HTTPException(
                status_code=400,
                detail="price is required for non-market orders",
            )

        # `reduce_only` exempts the order from ExecutionManager guards, so it
        # must be verified against broker truth BEFORE the order is built.
        # Never forward the client's assertion.
        reduce_only = False
        if payload.get("reduce_only"):
            reduce_only = await _verified_reduce_only(
                em, name, symbol=symbol, side=side, quantity=quantity
            )

        account_login = await _resolve_account_login(em, name)
        execution_em = _get_execution_manager(request)
        ensure_account_broker(execution_em, em, name, account_login)

        def _optional_level(key: str) -> Optional[float]:
            value = payload.get(key)
            if value is None:
                return None
            level = float(value)
            if level <= 0:
                raise HTTPException(status_code=400, detail=f"{key} must be positive")
            return level

        try:
            exec_side = ExecutionSide.BUY if side == OrderSide.BUY else ExecutionSide.SELL
            exec_type = ExecutionType(otype.value.upper())
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"order type '{otype.value}' is not executable",
            ) from exc

        order = ExecutionOrder(
            id=str(uuid.uuid4()),
            symbol=symbol,
            side=exec_side,
            order_type=exec_type,
            quantity=quantity,
            price=price,
            stop_price=_optional_level("stop_price"),
            stop_loss=_optional_level("stop_loss"),
            take_profit=_optional_level("take_profit"),
            account_login=account_login,
            metadata={
                "source": "brokers_route",
                "account_name": name,
                "account_login": account_login,
                # Verified against broker positions above, never the client's
                # assertion: ExecutionManager reads this flag to skip the kill
                # switch and position guards, so an unverified true would be a
                # guard bypass.
                "reduce_only": reduce_only,
                "strategy_name": payload.get("strategy_name"),
                "notes": payload.get("notes"),
            },
        )
        fill = await execution_em.execute_order(order)
        if fill is None:
            # The exchange bridge raises LiveTradingDisabled inside
            # submit_order; ExecutionManager logs it and returns None. Say
            # "live mode is off" instead of blaming the guard pipeline.
            if find_live_trading_refusal(execution_em, order.id) is not None:
                raise HTTPException(
                    status_code=403, detail=LIVE_TRADING_DISABLED_DETAIL
                )
            raise HTTPException(
                status_code=403,
                detail=(
                    "Order rejected by the execution guard pipeline (kill "
                    "switch, guards, or risk manager). No order was sent."
                ),
            )
        return _to_dict(fill)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"Missing field: {exc}")
    except LiveTradingDisabled as exc:
        # Raised directly when the manager does not swallow it. A deployment
        # mode refusal is never a broker fault, so it must not become a 502.
        logger.warning("order_refused_live_disabled account=%s reason=%s", name, exc)
        raise HTTPException(
            status_code=403, detail=LIVE_TRADING_DISABLED_DETAIL
        ) from exc
    except HTTPException:
        raise
    except (AttributeError, TypeError, NameError) as exc:
        # A missing method or a bad signature is a PROGRAM defect, not a
        # broker fault. Reporting it as "MT5 order failed" points the operator
        # at the broker when the fault is here, and hides the real traceback.
        logger.error("Order route defect: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Internal order-route defect: {exc}"
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MT5 order failed: {exc}")


@router.post("/{name}/modify")
async def modify_position(name: str, payload: Dict[str, Any], request: Request):
    """Modify a live position's SL/TP (drag-to-adjust from the UI).

    Body: {"ticket": int, "stop_loss": float|null, "take_profit": float|null}

    A modification that widens or removes the protective stop is real,
    risk-increasing portfolio action, so it is routed through
    ``RiskManager.can_modify_position`` (kill switch + constitutional
    drawdown). Tightening a stop, adding one, or editing only the take-profit
    reduces or leaves risk unchanged and is allowed without that gate — the
    operator must stay able to cut risk even while the switch is engaged.
    """
    from quant_nanggroe.security.auth import require_role
    require_role(request)
    em = _get_em(request)
    if name not in em._registrations:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    try:
        ticket = int(payload["ticket"])
        sl = payload.get("stop_loss")
        tp = payload.get("take_profit")
        new_sl = float(sl) if sl is not None else None
        new_tp = float(tp) if tp is not None else None
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid modify payload: {exc}")

    # A None stop leaves the current stop untouched (TP-only edit) and cannot
    # increase risk, so it needs no position lookup. An explicit stop does.
    if new_sl is not None:
        try:
            positions = await em.get_positions(name)
        except Exception as exc:  # cannot read the book -> cannot measure risk
            raise HTTPException(
                status_code=503,
                detail=f"Cannot read positions to classify the SL change: {exc}",
            )
        position = next(
            (p for p in positions if getattr(p, "ticket", None) == ticket), None
        )
        if position is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Position {ticket} not found on '{name}'; refusing an "
                    "SL change whose risk cannot be measured."
                ),
            )
        if _is_risk_increasing_stop_modification(position, new_sl):
            from quant_nanggroe.api.routes.trading import (
                LIVE_TRADING_DISABLED_DETAIL,
                LiveTradingDisabled,
                require_live_exposure_enabled,
            )

            # Widening or removing the protective stop creates live exposure.
            # Tightening a stop, adding one, or a TP-only edit never reaches
            # this branch, so risk-reducing edits stay allowed while live
            # trading is off.
            try:
                require_live_exposure_enabled(
                    "widen or remove the protective stop on "
                    f"{position.symbol} ticket {ticket}"
                )
            except LiveTradingDisabled as exc:
                raise HTTPException(
                    status_code=403, detail=LIVE_TRADING_DISABLED_DETAIL
                ) from exc
            risk_manager = _get_execution_manager(request).get_risk_manager()
            if risk_manager is None:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "No RiskManager attached — risk-increasing SL "
                        "modification refused (fail closed)."
                    ),
                )
            verdict = risk_manager.can_modify_position(
                symbol=position.symbol,
                ticket=ticket,
                new_stop=new_sl,
                direction=(
                    "LONG"
                    if str(getattr(position.side, "value", position.side)).lower()
                    in ("long", "buy")
                    else "SHORT"
                ),
            )
            if verdict.get("verdict") != "APPROVED":
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "SL modification vetoed by the risk gate: "
                        f"{verdict.get('reason', 'unknown')}"
                    ),
                )

    try:
        result = await em._registrations[name].exchange.modify_position(
            ticket,
            stop_loss=new_sl,
            take_profit=new_tp,
        )
        if not result.get("success", False):
            raise HTTPException(status_code=502, detail=result.get("error", "modify failed"))
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MT5 modify failed: {exc}")


@router.post("/{name}/close/{ticket}")
async def close_position(name: str, ticket: int, payload: Optional[Dict[str, Any]] = None,
                         request: Request = None):
    """Close a live position by ticket (full close, or partial via body.volume)."""
    from quant_nanggroe.security.auth import require_role
    require_role(request)
    em = _get_em(request)
    if name not in em._registrations:
        raise HTTPException(status_code=404, detail=f"Account '{name}' not registered")
    try:
        volume = (payload or {}).get("volume")
        result = await em._registrations[name].exchange.close_position(
            ticket, volume=float(volume) if volume is not None else None,
        )
        if not result.get("success", False):
            raise HTTPException(status_code=502, detail=result.get("error", "close failed"))
        return result
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MT5 close failed: {exc}")


# ---------------------------------------------------------------------------
# Register MT5 account (Exness / Valutrades / etc)
# ---------------------------------------------------------------------------

@router.post("/register")
async def register_account(payload: Dict[str, Any], request: Request):
    """Deprecated: account creation moved to the connection registry.

    The old implementation defaulted ``role="primary"`` and called
    ``await broker.connect()`` with live credentials, bypassing
    ``evaluate_account`` and able to re-point the process-global MT5 terminal.
    It is refused outright so no client can keep using that bypass.
    """
    from quant_nanggroe.security.auth import UserRole, require_role
    require_role(request, UserRole.ADMIN)
    raise HTTPException(
        status_code=410,
        detail="POST /api/brokers/register is retired; use /api/accounts/connections",
    )
