"""Minimal FastAPI WebSocket router stub for live streaming.

Fail-closed rules:
- Reject unknown topics.
- Reject invalid symbols.
- Reject unauthenticated clients when a token secret is configured.
- On any handler error, send a sentinel error payload and close.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

ws_router = APIRouter()

_ALLOWED_TOPICS = {"price", "risk", "portfolio"}
_SYMBOL_RE = re.compile(r"^[A-Z0-9^.\-]{1,12}$")
_TOKEN_SECRET = ""


def _validate_token(token: Optional[str]) -> bool:
    if not _TOKEN_SECRET:
        return True
    return token == _TOKEN_SECRET


def _validate_symbol(symbol: str) -> bool:
    if not symbol:
        return True
    return bool(_SYMBOL_RE.match(symbol))


def _error_payload(message: str) -> Dict[str, Any]:
    return {"topic": "error", "symbol": "", "data": {"message": message}}


@ws_router.websocket("/ws/market/stream")
async def market_stream(
    websocket: WebSocket,
    topic: str = Query("price"),
    symbol: str = Query(""),
    token: Optional[str] = Query(None),
):
    """Stream live market data snapshots with input validation."""
    await websocket.accept()

    try:
        if topic not in _ALLOWED_TOPICS:
            await websocket.send_json(_error_payload("unsupported_topic"))
            await websocket.close()
            return

        if not _validate_symbol(symbol):
            await websocket.send_json(_error_payload("invalid_symbol"))
            await websocket.close()
            return

        if not _validate_token(token):
            await websocket.send_json(_error_payload("unauthorized"))
            await websocket.close()
            return

        payload = _build_payload(topic, symbol)
        await websocket.send_json(payload)
    except Exception as exc:
        logger.error("WebSocket market_stream error: %s", exc)
        try:
            await websocket.send_json(_error_payload("server_error"))
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@ws_router.websocket("/ws/risk/stream")
async def risk_stream(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """Stream risk snapshots: drawdown, VaR, kill switch state."""
    await websocket.accept()

    try:
        if not _validate_token(token):
            await websocket.send_json(_error_payload("unauthorized"))
            await websocket.close()
            return

        payload = _risk_payload()
        await websocket.send_json(payload)
    except Exception as exc:
        logger.error("WebSocket risk_stream error: %s", exc)
        try:
            await websocket.send_json(_error_payload("server_error"))
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@ws_router.websocket("/ws/portfolio/stream")
async def portfolio_stream(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """Stream portfolio state: positions, exposure, cash."""
    await websocket.accept()

    try:
        if not _validate_token(token):
            await websocket.send_json(_error_payload("unauthorized"))
            await websocket.close()
            return

        payload = _portfolio_payload()
        await websocket.send_json(payload)
    except Exception as exc:
        logger.error("WebSocket portfolio_stream error: %s", exc)
        try:
            await websocket.send_json(_error_payload("server_error"))
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


def _build_payload(topic: str, symbol: str) -> Dict[str, Any]:
    if topic == "price":
        return {
            "topic": "price",
            "symbol": symbol,
            "data": {"price": 0.0, "source": "unavailable"},
        }
    return {"topic": "error", "symbol": "", "data": {"message": "unsupported_topic"}}


def _risk_payload() -> Dict[str, Any]:
    return {
        "topic": "risk",
        "symbol": "",
        "data": {
            "drawdown": 0.0,
            "var95": 0.0,
            "cvar95": 0.0,
            "kill_switch_active": False,
            "source": "unavailable",
        },
    }


def _portfolio_payload() -> Dict[str, Any]:
    return {
        "topic": "portfolio",
        "symbol": "",
        "data": {
            "cash": 0.0,
            "exposure": 0.0,
            "positions": 0,
            "source": "unavailable",
        },
    }


__all__ = ["ws_router"]
