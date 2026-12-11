"""WebSocket API routes — real-time market data streaming.

Streams live data from ExchangeManager, RegimeDetector, and RiskManager
to connected clients at configurable intervals. Includes heartbeat
ping/pong for connection health monitoring.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)
router = APIRouter()

_WARNED: set[str] = set()
_WARNED_MAX = 256


def _warn_once(event: str, extra: dict[str, Any]) -> None:
    """Log a repeated stream failure once per distinct cause.

    The push loop runs twice a second; an unavailable feed otherwise writes
    the same warning 172k times a day and buries every other line in the log.
    """
    key = f"{event}:{sorted(extra.items())!r}"
    if key in _WARNED:
        return
    if len(_WARNED) >= _WARNED_MAX:
        _WARNED.clear()
    _WARNED.add(key)
    logger.warning(event, extra=extra)


HEARTBEAT_INTERVAL = 10.0
HEARTBEAT_TIMEOUT = 30.0
PUSH_INTERVAL = 0.5


class ConnectionManager:
    """Manages WebSocket connections for real-time data streaming.

    Each connection maintains its own set of subscribed channels and symbols,
    and receives periodic push updates via the background _push_loop.
    Heartbeat task tracks pong responses and disconnects stale clients.
    """

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []
        self.subscriptions: dict[int, dict[str, Any]] = {}  # id -> {channels, symbols, last_pong}
        self._push_task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None
        self._app: Any = None  # FastAPI app ref, set on first connect

    async def connect(self, websocket: WebSocket) -> int:
        """Accept and register a new WebSocket connection. Returns connection id."""
        await websocket.accept()
        self.active_connections.append(websocket)
        cid = id(websocket)
        self.subscriptions[cid] = {
            "channels": set(),
            "symbols": set(),
            "last_pong": time.time(),
        }

        # Store app ref for live data access
        if self._app is None:
            self._app = getattr(websocket, "app", None)

        # Start background tasks on first connection
        if self._push_task is None or self._push_task.done():
            self._push_task = asyncio.create_task(self._push_loop())
        if self._heartbeat_task is None or self._heartbeat_task.done():
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        if getattr(self, "_candle_task", None) is None or self._candle_task.done():
            self._candle_task = asyncio.create_task(self._candle_event_loop())

        return cid

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection."""
        cid = id(websocket)
        self.subscriptions.pop(cid, None)
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

        # Stop background tasks if no connections left
        if not self.active_connections:
            for task in (self._push_task, self._heartbeat_task):
                if task and not task.done():
                    task.cancel()
            self._push_task = None
            self._heartbeat_task = None

    async def send(self, websocket: WebSocket, message: dict[str, Any]) -> None:
        """Send a JSON message to a single connection, handling disconnect."""
        try:
            await websocket.send_json(message)
        except Exception:
            self.disconnect(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Broadcast a message to all connected clients."""
        for connection in self.active_connections[:]:
            await self.send(connection, message)

    async def _heartbeat_loop(self) -> None:
        """Background loop that sends pings every 10s and disconnects stale clients."""
        while self.active_connections:
            try:
                now = time.time()
                stale = []
                for ws in self.active_connections[:]:
                    cid = id(ws)
                    sub = self.subscriptions.get(cid)
                    if sub is None:
                        stale.append(ws)
                        continue
                    last_pong = sub.get("last_pong", 0)
                    if now - last_pong > HEARTBEAT_TIMEOUT:
                        stale.append(ws)
                    else:
                        try:
                            await ws.send_json({"type": "ping"})
                        except Exception:
                            stale.append(ws)
                for ws in stale:
                    logger.info("ws_heartbeat_timeout", extra={"cid": id(ws)})
                    self.disconnect(ws)
                await asyncio.sleep(HEARTBEAT_INTERVAL)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                _warn_once("ws_heartbeat_error", {"error": str(exc)})
                await asyncio.sleep(5.0)

    async def _push_loop(self) -> None:
        """Background loop that pushes live market data to subscribed clients every 500ms."""
        while self.active_connections:
            try:
                await self._push_updates()
                await asyncio.sleep(PUSH_INTERVAL)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                _warn_once("ws_push_loop_error", {"error": str(exc)})
                await asyncio.sleep(5.0)

    async def _candle_event_loop(self) -> None:
        """Drain the candle_events bus and push to clients on the 'candles' channel.

        Bridges the CandleScheduler thread → async WS world (v8.0.6).
        """
        from quant_nanggroe.engine import candle_events

        q = candle_events.subscribe()
        try:
            while self.active_connections:
                try:
                    # async-friendly wait: poll with small sleep (bus is thread-side)
                    event = None
                    try:
                        event = q.get_nowait()
                    except queue.Empty:
                        await asyncio.sleep(0.25)
                        continue
                    if event is None:
                        continue
                    payload = {"type": "candle", "data": event}
                    for ws in self.active_connections[:]:
                        sub = self.subscriptions.get(id(ws)) or {}
                        if "candles" in sub.get("channels", set()):
                            await self.send(ws, payload)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    _warn_once("ws_candle_loop_error", {"error": str(exc)})
                    await asyncio.sleep(1.0)
        finally:
            candle_events.unsubscribe(q)

    # ------------------------------------------------------------------ #
    # Data source access
    # ------------------------------------------------------------------ #

    @property
    def _services(self) -> dict[str, Any]:
        """Return app.state._services dict, or empty if no app reference."""
        if self._app is None:
            return {}
        return getattr(getattr(self._app, "state", None), "_services", {})

    # ------------------------------------------------------------------ #
    # Price channel
    # ------------------------------------------------------------------ #

    async def _get_prices(self, symbols: list[str]) -> dict[str, dict[str, float]]:
        """Fetch real prices from ExchangeManager. Raises RuntimeError if unavailable."""
        exchange_mgr = self._services.get("exchange_manager")
        result: dict[str, dict[str, float]] = {}

        for s in symbols:
            price = 0.0
            change_24h = 0.0
            volume = 0.0
            used_fallback = False

            if exchange_mgr is not None:
                try:
                    ticker = await asyncio.wait_for(
                        exchange_mgr.get_ticker(s), timeout=5.0
                    )
                    price = ticker.last_price
                    change_24h = ticker.change_pct_24h or 0.0
                    volume = ticker.volume_24h or 0.0
                except Exception as exc:
                    used_fallback = True
                    _warn_once("ws_fallback_price", {"symbol": s, "error": str(exc)})
            else:
                used_fallback = True
                _warn_once(
                    "ws_fallback_price",
                    {"symbol": s, "error": "no exchange manager"},
                )

            if used_fallback:
                raise RuntimeError(
                    f"No real price data for {s} — exchange manager unavailable or failed. "
                    "Cannot generate simulated prices. Failing closed."
                )

            result[s] = {
                "price": round(price, 2),
                "change_24h": round(change_24h, 2),
                "volume": round(volume, 0),
            }

        return result

    # ------------------------------------------------------------------ #
    # Regime channel
    # ------------------------------------------------------------------ #

    def _get_regime(self) -> dict[str, Any]:
        """Get market regime from MarketStateEngine / RiskManager, with fallback."""
        market_engine = self._services.get("market_engine")
        risk_mgr = self._services.get("risk_manager")

        regime_str = "neutral"
        regime_score = 0.5
        available = False  # FAIL-CLOSED: silent neutral must carry available:false

        if market_engine is not None:
            try:
                result = market_engine.detect_regime()
                raw = result.get("regime", "UNKNOWN")
                regime_str = self._map_regime(raw)
                regime_score = 0.75 if raw != "UNKNOWN" else 0.3
                available = raw != "UNKNOWN"
            except Exception as exc:
                _warn_once("ws_fallback_regime", {"error": str(exc)})
                if risk_mgr is not None:
                    regime_str, regime_score = self._risk_regime(risk_mgr)
                    available = True
        elif risk_mgr is not None:
            regime_str, regime_score = self._risk_regime(risk_mgr)
            available = True
        else:
            _warn_once("ws_fallback_regime", {"error": "no data source"})

        return {"market": regime_str, "regime_score": round(regime_score, 2), "available": available}

    @staticmethod
    def _map_regime(raw: str) -> str:
        """Map internal regime names to simple WS-facing labels."""
        mapping = {
            "TRENDING_UP": "bullish",
            "TRENDING_DOWN": "bearish",
            "TRENDING": "bullish",
            "RANGING": "neutral",
            "MEAN_REVERT": "neutral",
            "VOLATILE": "volatile",
            "CRISIS": "volatile",
            "PANIC": "volatile",
            "RISK_OFF": "bearish",
            "NO_TRADE": "volatile",
            "RECOVERY": "bullish",
            "UNKNOWN": "neutral",
        }
        return mapping.get(raw, "neutral")

    @staticmethod
    def _risk_regime(risk_mgr: Any) -> tuple[str, float]:
        """Extract regime label/score from RiskManager's correlation regime."""
        try:
            status = risk_mgr.status()
            corr = status.get("correlation_regime", {})
            name = corr.get("regime", "normal_corr")
            mapping = {
                "crisis_corr": "volatile",
                "high_corr": "volatile",
                "normal_corr": "neutral",
                "low_corr": "neutral",
            }
            scores = {
                "crisis_corr": 0.85,
                "high_corr": 0.70,
                "normal_corr": 0.50,
                "low_corr": 0.30,
            }
            return mapping.get(name, "neutral"), scores.get(name, 0.5)
        except Exception:
            return "neutral", 0.5

    # ------------------------------------------------------------------ #
    # Risk channel
    # ------------------------------------------------------------------ #

    def _get_risk(self) -> dict[str, Any]:
        """Get risk snapshot from KillSwitch and RiskManager, with fallback."""
        risk_mgr = self._services.get("risk_manager")
        ks = self._services.get("kill_switch")

        kill_switch_active = False
        daily_pnl = 0.0
        drawdown = 0.0

        if risk_mgr is not None:
            try:
                status = risk_mgr.status()
                daily_pnl = float(status.get("daily_pnl", 0.0) or 0.0)
                dd_info = status.get("drawdown", {})
                if isinstance(dd_info, dict):
                    raw = dd_info.get("current_drawdown", "0.0")
                    drawdown = float(raw) if raw else 0.0
                ks_info = status.get("kill_switch", {})
                if isinstance(ks_info, dict):
                    kill_switch_active = bool(
                        ks_info.get("is_active", False)
                    )
            except Exception as exc:
                _warn_once("ws_fallback_risk", {"error": str(exc)})

        if ks is not None and risk_mgr is None:
            try:
                kill_switch_active = bool(
                    ks.status().get("is_active", False)
                )
            except Exception:
                pass

        return {
            "kill_switch_active": kill_switch_active,
            "daily_pnl": round(daily_pnl, 2),
            "drawdown": round(drawdown, 4),
        }

    # ------------------------------------------------------------------ #
    # Portfolio channel
    # ------------------------------------------------------------------ #

    async def _get_portfolio(self) -> dict[str, Any]:
        """Get portfolio snapshot from ExchangeManager, with fallback."""
        exchange_mgr = self._services.get("exchange_manager")

        if exchange_mgr is not None:
            try:
                pf = await asyncio.wait_for(
                    exchange_mgr.get_aggregated_portfolio(), timeout=5.0
                )
                return {
                    "total_value": round(pf.total_value, 2),
                    "position_count": len(pf.positions),
                    "unrealized_pnl": round(pf.total_unrealized_pnl, 2),
                }
            except Exception as exc:
                _warn_once("ws_fallback_portfolio", {"error": str(exc)})
        else:
            _warn_once(
                "ws_fallback_portfolio",
                {"error": "no exchange manager"},
            )

        raise RuntimeError(
            "No real portfolio data — exchange manager unavailable or failed. "
            "Cannot generate simulated portfolio. Failing closed."
        )

    # ------------------------------------------------------------------ #
    # Main push loop body
    # ------------------------------------------------------------------ #

    async def _push_updates(self) -> None:
        """Fetch live data and push to each client based on their subscriptions."""
        # Collect unique symbols across all clients
        all_symbols: set[str] = set()
        for ws in self.active_connections[:]:
            sub = self.subscriptions.get(
                id(ws), {"channels": set(), "symbols": set()}
            )
            if sub["channels"]:
                all_symbols.update(sub["symbols"] or ["BTC/USDT"])

        # Fetch global data once per push cycle
        prices = (
            await self._get_prices(list(all_symbols)) if all_symbols else {}
        )
        regime = self._get_regime()
        risk = self._get_risk()
        portfolio = await self._get_portfolio()
        now = datetime.now(timezone.utc).isoformat()

        for ws in self.active_connections[:]:
            cid = id(ws)
            sub = self.subscriptions.get(
                cid, {"channels": set(), "symbols": set()}
            )
            channels = sub["channels"]
            symbols = list(sub["symbols"]) or ["BTC/USDT"]

            payload: dict[str, Any] = {"timestamp": now}

            if "price" in channels:
                payload["price"] = {
                    s: prices.get(s, prices.get("BTC/USDT", {}))
                    for s in symbols
                }
            if "regime" in channels:
                payload["regime"] = regime
            if "risk" in channels:
                payload["risk"] = risk
            if "portfolio" in channels:
                payload["portfolio"] = portfolio

            if payload.keys() - {"timestamp"}:
                await self.send(ws, payload)


manager = ConnectionManager()


@router.websocket("/stream")
async def websocket_stream(websocket: WebSocket) -> None:
    """Main WebSocket endpoint for real-time market data streaming.

    Protocol:
    - Client sends JSON:  {"action": "subscribe",   "channels": ["price"], "symbols": ["BTC/USDT"]}
    - Server sends JSON:  {"type": "price", "data": {...}}
    """
    # FIX S2: Require auth token on WebSocket connections
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing auth token")
        return
    try:
        from quant_nanggroe.security.auth import JWTAuth
        # Single truth: app.state.auth built from settings.jwt_secret at boot.
        # Fresh JWTAuth(os.environ) diverged on env/settings drift.
        jwt_auth = getattr(websocket.app.state, "auth", None)
        if not isinstance(jwt_auth, JWTAuth):
            await websocket.close(code=4001, reason="Server auth not configured")
            return
        jwt_auth.validate_token(token)
    except Exception:
        await websocket.close(code=4001, reason="Invalid or expired token")
        return

    cid = await manager.connect(websocket)
    logger.info("ws_client_connected", extra={"cid": cid})

    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action", "")
            channels = data.get("channels", [])
            symbols = data.get("symbols", [])
            # ponytail: cap unbounded sub input; str would explode into chars
            _allowed = {"price", "regime", "risk", "portfolio", "candles"}
            if not isinstance(channels, list):
                channels = []
            channels = [c for c in channels if c in _allowed][:10]
            if not isinstance(symbols, list):
                symbols = []
            symbols = [s for s in symbols if isinstance(s, str)][:50]

            sub = manager.subscriptions.get(cid, {"channels": set(), "symbols": set()})

            if action == "pong":
                sub["last_pong"] = time.time()

            elif action == "subscribe":
                sub["channels"].update(channels)
                sub["symbols"].update(symbols)
                await websocket.send_json({
                    "type": "subscription",
                    "status": "confirmed",
                    "channels": list(sub["channels"]),
                    "symbols": list(sub["symbols"]),
                })

            elif action == "unsubscribe":
                sub["channels"].difference_update(channels)
                sub["symbols"].difference_update(symbols)
                await websocket.send_json({
                    "type": "subscription",
                    "status": "unsubscribed",
                    "channels": list(sub["channels"]),
                    "symbols": list(sub["symbols"]),
                })

            elif action == "list_channels":
                await websocket.send_json({
                    "type": "channels",
                    "available": ["price", "regime", "risk", "portfolio", "candles"],
                })

    except WebSocketDisconnect:
        manager.disconnect(websocket)
        logger.info("ws_client_disconnected", extra={"cid": cid})
    except Exception as exc:
        manager.disconnect(websocket)
        logger.error("ws_error", extra={"cid": cid, "error": str(exc)})
