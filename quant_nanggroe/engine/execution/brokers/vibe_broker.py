"""Vibe-Trading-style broker adapter for QNA.

Wraps objects that follow Vibe-Trading connector conventions into QNA's
engine.execution.base.Broker ABC. The wrapped object is duck-typed; optional
runtime import of Vibe-Trading connector modules is supported when they are
on ``sys.path``.

Fail-closed by default: any missing/None broker field is mapped to a safe
QNA default (0.0, empty list, None) instead of raising. Live writes remain
gated by ExecutionManager/account policy unless the wrapped connector is
explicitly a live-enabled profile.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from quant_nanggroe.engine.execution.base import (
    AccountInfo,
    Broker,
    Fill,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionInfo,
)

logger = logging.getLogger(__name__)


def _as_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _side_from_str(value: Any) -> OrderSide:
    text = _as_str(value, "").strip().upper()
    if text == "SELL":
        return OrderSide.SELL
    return OrderSide.BUY


def _status_from_str(value: Any) -> OrderStatus:
    text = _as_str(value, "").strip().upper()
    mapping = {
        "PENDING": OrderStatus.PENDING,
        "SUBMITTED": OrderStatus.SUBMITTED,
        "PARTIALLY_FILLED": OrderStatus.PARTIALLY_FILLED,
        "FILLED": OrderStatus.FILLED,
        "CANCELLED": OrderStatus.CANCELLED,
        "REJECTED": OrderStatus.REJECTED,
        "EXPIRED": OrderStatus.EXPIRED,
    }
    return mapping.get(text, OrderStatus.PENDING)


def _order_type_from_str(value: Any) -> OrderType:
    text = _as_str(value, "").strip().upper()
    mapping = {
        "MARKET": OrderType.MARKET,
        "LIMIT": OrderType.LIMIT,
        "STOP": OrderType.STOP,
        "STOP_LIMIT": OrderType.STOP_LIMIT,
        "TRAILING_STOP": OrderType.TRAILING_STOP,
    }
    return mapping.get(text, OrderType.MARKET)


class _VibeEnvelopeShaping:
    """Reusable shaping helpers modeled after Vibe-Trading connector envelopes."""

    @staticmethod
    def account_from_envelope(payload: Dict[str, Any]) -> AccountInfo:
        account = payload.get("account") or payload
        return AccountInfo(
            balance=_as_float(account.get("balance") or account.get("cash")),
            equity=_as_float(account.get("equity") or account.get("net_liquidation")),
            margin_used=_as_float(
                account.get("margin_used") or account.get("used_margin") or account.get("margin")
            ),
            margin_available=_as_float(
                account.get("margin_available") or account.get("free_margin") or account.get("available_margin")
            ),
            buying_power=_as_float(
                account.get("buying_power") or account.get("buy_power") or account.get("available_equity")
            ),
        )

    @staticmethod
    def position_from_dict(row: Dict[str, Any]) -> PositionInfo:
        return PositionInfo(
            symbol=_as_str(row.get("symbol") or row.get("instrument")),
            quantity=_as_float(row.get("quantity") or row.get("qty") or row.get("position")),
            avg_entry_price=_as_float(row.get("avg_entry_price") or row.get("avg_price") or row.get("entry_price")),
            current_price=_as_float(row.get("current_price") or row.get("mark_price") or row.get("price")),
            unrealized_pnl=_as_float(row.get("unrealized_pnl") or row.get("unrealizedPnl") or 0.0),
            market_value=_as_float(row.get("market_value") or row.get("marketValue") or 0.0),
            ticket=_as_int(row.get("ticket") or row.get("id") or row.get("position_id"), default=None),
            stop_loss=_as_float(row.get("stop_loss") or row.get("stopLoss"), default=None) or None,
            take_profit=_as_float(row.get("take_profit") or row.get("takeProfit"), default=None) or None,
        )

    @staticmethod
    def fill_from_dict(row: Dict[str, Any], order_id: Optional[str] = None) -> Fill:
        return Fill(
            id=_as_str(row.get("id") or row.get("fill_id") or row.get("trade_id")),
            order_id=order_id or _as_str(row.get("order_id") or row.get("client_order_id") or row.get("orderId")),
            symbol=_as_str(row.get("symbol") or row.get("instrument")),
            side=_side_from_str(row.get("side") or row.get("direction")),
            quantity=_as_float(row.get("quantity") or row.get("qty") or row.get("filled") or 0.0),
            price=_as_float(row.get("price") or row.get("fill_price") or row.get("avg_fill_price") or 0.0),
            commission=_as_float(row.get("commission") or row.get("fee") or 0.0),
            slippage=_as_float(row.get("slippage"), default=None) or None,
            timestamp=_as_str(row.get("timestamp") or row.get("time") or row.get("transact_time")),
        )


class VibeBrokerAdapter(Broker):
    """QNA Broker backed by a Vibe-Trading-style connector object.

    The wrapped connector is duck-typed. Supported method names follow
    Vibe-Trading connector conventions:

        - get_account_snapshot() -> dict
        - get_positions() -> list[dict]
        - get_open_orders() -> dict | list[dict]
        - get_quote(symbol) -> dict
        - submit_order(order_dict) -> dict
        - cancel_order(order_id) -> dict | bool

    Any absent method degrades to fail-closed behavior: empty list, zeroed
    AccountInfo, or NotImplementedError for mutating operations.
    """

    def __init__(self, connector: Any, *, name: str = "vibe") -> None:
        self._connector = connector
        self._name = name
        self._connected = False
        self._shaper = _VibeEnvelopeShaping()

    # ── identity ──

    @property
    def name(self) -> str:
        return self._name

    # ── lifecycle ──

    async def connect(self) -> bool:
        try:
            if hasattr(self._connector, "connect"):
                result = self._connector.connect()
                if asyncio_ismethod(result):
                    result = await result
                self._connected = bool(result)
            else:
                self._connected = True
            return self._connected
        except Exception as exc:
            logger.warning("VibeBrokerAdapter connect failed: %s", exc)
            self._connected = False
            return False

    async def disconnect(self) -> None:
        try:
            if hasattr(self._connector, "disconnect"):
                result = self._connector.disconnect()
                if asyncio_ismethod(result):
                    await result
        except Exception as exc:
            logger.debug("VibeBrokerAdapter disconnect error: %s", exc)
        finally:
            self._connected = False

    # ── reads ──

    async def get_account(self) -> AccountInfo:
        try:
            if not hasattr(self._connector, "get_account_snapshot"):
                return AccountInfo(balance=0.0, equity=0.0)
            payload = self._connector.get_account_snapshot()
            if asyncio_ismethod(payload):
                payload = await payload
            if not isinstance(payload, dict):
                return AccountInfo(balance=0.0, equity=0.0)
            return self._shaper.account_from_envelope(payload)
        except Exception as exc:
            logger.warning("VibeBrokerAdapter get_account failed: %s", exc)
            return AccountInfo(balance=0.0, equity=0.0)

    async def get_positions(self) -> List[PositionInfo]:
        try:
            if not hasattr(self._connector, "get_positions"):
                return []
            payload = self._connector.get_positions()
            if asyncio_ismethod(payload):
                payload = await payload
            rows = payload if isinstance(payload, list) else payload.get("positions", []) if isinstance(payload, dict) else []
            return [self._shaper.position_from_dict(r) for r in rows if isinstance(r, dict)]
        except Exception as exc:
            logger.warning("VibeBrokerAdapter get_positions failed: %s", exc)
            return []

    async def submit_order(self, order: Order) -> Order:
        if os.environ.get("QNA_ALLOW_PAPER", "").strip() != "1":
            raise RuntimeError(
                "VibeBrokerAdapter submit_order requires QNA_ALLOW_PAPER=1 in this build"
            )
        try:
            if not hasattr(self._connector, "submit_order"):
                raise NotImplementedError("wrapped connector has no submit_order")
            order_payload = _order_to_vibe_dict(order)
            result = self._connector.submit_order(order_payload)
            if asyncio_ismethod(result):
                result = await result
            return _order_from_vibe_dict(result, fallback_id=order.id)
        except Exception as exc:
            logger.warning("VibeBrokerAdapter submit_order failed: %s", exc)
            rejected = Order(
                id=order.id,
                symbol=order.symbol,
                side=order.side,
                order_type=order.order_type,
                quantity=order.quantity,
                price=order.price,
                stop_price=order.stop_price,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                time_in_force=order.time_in_force,
                status=OrderStatus.REJECTED,
            )
            rejected.metadata["error"] = str(exc)
            return rejected

    async def cancel_order(self, order_id: str) -> bool:
        if os.environ.get("QNA_ALLOW_PAPER", "").strip() != "1":
            raise RuntimeError(
                "VibeBrokerAdapter cancel_order requires QNA_ALLOW_PAPER=1 in this build"
            )
        try:
            if not hasattr(self._connector, "cancel_order"):
                return False
            result = self._connector.cancel_order(order_id)
            if asyncio_ismethod(result):
                result = await result
            return bool(result)
        except Exception as exc:
            logger.warning("VibeBrokerAdapter cancel_order failed: %s", exc)
            return False

    async def get_order(self, order_id: str) -> Optional[Order]:
        try:
            if not hasattr(self._connector, "get_open_orders"):
                return None
            payload = self._connector.get_open_orders()
            if asyncio_ismethod(payload):
                payload = await payload
            rows = _open_orders_rows(payload)
            match = next((r for r in rows if str(r.get("id") or r.get("order_id") or "") == str(order_id)), None)
            if not match:
                return None
            return _order_from_vibe_dict(match)
        except Exception as exc:
            logger.warning("VibeBrokerAdapter get_order failed: %s", exc)
            return None

    async def get_fills(self, order_id: Optional[str] = None) -> List[Fill]:
        try:
            if not hasattr(self._connector, "get_open_orders"):
                return []
            payload = self._connector.get_open_orders(include_executions=True)
            if asyncio_ismethod(payload):
                payload = await payload
            rows = _open_orders_rows(payload)
            fills: List[Fill] = []
            for row in rows:
                executions = row.get("executions") or row.get("fills") or []
                for ex in executions:
                    if not isinstance(ex, dict):
                        continue
                    if order_id and str(
                        ex.get("order_id") or ex.get("orderId") or row.get("order_id") or row.get("id") or ""
                    ) != str(order_id):
                        continue
                    fills.append(self._shaper.fill_from_dict(ex, order_id=order_id or _as_str(row.get("id") or row.get("order_id"))))
            return fills
        except Exception as exc:
            logger.warning("VibeBrokerAdapter get_fills failed: %s", exc)
            return []

    async def get_prices(self, symbols: List[str]) -> Dict[str, float]:
        try:
            prices: Dict[str, float] = {}
            for symbol in symbols:
                if not hasattr(self._connector, "get_quote"):
                    prices[symbol] = 0.0
                    continue
                payload = self._connector.get_quote(symbol)
                if asyncio_ismethod(payload):
                    payload = await payload
                quote = payload.get("quote") if isinstance(payload, dict) else None
                if isinstance(quote, dict):
                    prices[symbol] = _as_float(quote.get("bid") or quote.get("last") or quote.get("price") or 0.0)
                else:
                    prices[symbol] = 0.0
            return prices
        except Exception as exc:
            logger.warning("VibeBrokerAdapter get_prices failed: %s", exc)
            return {symbol: 0.0 for symbol in symbols}

    async def health_check(self) -> bool:
        try:
            acct = await self.get_account()
            return acct is not None
        except Exception:
            return False
    async def get_price(self, symbol: str) -> float:
        prices = await self.get_prices([symbol])
        return float(prices.get(symbol) or 0.0)

    @property
    def is_connected(self) -> bool:
        return bool(self._connected)



# ── concrete Vibe connector constructors ──────────────────────────────


class VibeMT5Connector:
    """Lightweight wrapper that imports the Vibe-Trading MT5 connector
    and maps ``get_account_snapshot`` / ``get_positions`` / ``get_open_orders``
    / ``get_quote`` to QNA-compatible envelopes.

    Order placement is intentionally left unimplemented in this wiring:
    live MT5 trading should continue to flow through the existing
    ``MT5Broker`` + ``MT5ExecutionBroker`` path to preserve retcode handling,
    filling mode negotiation, account policy, and kill switch checks.
    """

    def __init__(self, config: Any | None = None) -> None:
        self._config = config
        self._connected = False
        self._module: Any | None = None

    @property
    def name(self) -> str:
        return "vibe-mt5"

    def connect(self) -> bool:
        try:
            self._module = try_import_vibe_connector("mt5")
            if self._module is None:
                return False
            status = getattr(self._module, "check_status", None)
            if callable(status):
                payload = status(self._config)
                self._connected = isinstance(payload, dict) and payload.get("status") == "ok"
            else:
                self._connected = True
            return bool(self._connected)
        except Exception as exc:
            logger.debug("VibeMT5Connector connect failed: %s", exc)
            self._connected = False
            return False

    def disconnect(self) -> None:
        self._connected = False
        self._module = None

    def get_account_snapshot(self) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "mt5 connector not loaded"}
        fn = getattr(self._module, "get_account_snapshot", None)
        if not callable(fn):
            return {"status": "error", "error": "missing get_account_snapshot"}
        cfg = self._config or _load_vibe_mt5_config()
        try:
            return fn(cfg)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_positions(self) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "mt5 connector not loaded"}
        fn = getattr(self._module, "get_positions", None)
        if not callable(fn):
            return {"status": "ok", "positions": []}
        cfg = self._config or _load_vibe_mt5_config()
        try:
            return fn(cfg)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_open_orders(self, include_executions: bool = False) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "mt5 connector not loaded"}
        fn = getattr(self._module, "get_open_orders", None)
        if not callable(fn):
            return {"status": "ok", "open_orders": []}
        cfg = self._config or _load_vibe_mt5_config()
        try:
            return fn(cfg, include_executions=include_executions)
        except TypeError:
            try:
                return fn(cfg)
            except Exception as exc:
                return {"status": "error", "error": str(exc)}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_quote(self, symbol: str) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "mt5 connector not loaded"}
        fn = getattr(self._module, "get_quote", None)
        if not callable(fn):
            return {"status": "error", "error": "missing get_quote"}
        cfg = self._config or _load_vibe_mt5_config()
        try:
            return fn(symbol, config=cfg)
        except TypeError:
            try:
                return fn(symbol)
            except Exception as exc:
                return {"status": "error", "error": str(exc)}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}


class VibeBinanceConnector:
    """Lightweight wrapper around the Vibe-Trading Binance connector.

    In this wiring, Binance is read-only by default. Any order-placement
    methods on the underlying connector are intentionally not exposed here;
    if Binance live trading is later required, it should be wired through a
    dedicated adapter with explicit host/profile validation and permission
    gating.
    """

    def __init__(self, config: Any | None = None) -> None:
        self._config = config
        self._connected = False
        self._module: Any | None = None

    @property
    def name(self) -> str:
        return "vibe-binance"

    def connect(self) -> bool:
        try:
            self._module = try_import_vibe_connector("binance")
            if self._module is None:
                return False
            status = getattr(self._module, "check_status", None)
            if callable(status):
                payload = status(self._config)
                self._connected = isinstance(payload, dict) and payload.get("status") == "ok"
            else:
                self._connected = True
            return bool(self._connected)
        except Exception as exc:
            logger.debug("VibeBinanceConnector connect failed: %s", exc)
            self._connected = False
            return False

    def disconnect(self) -> None:
        self._connected = False
        self._module = None

    def get_account_snapshot(self) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "binance connector not loaded"}
        fn = getattr(self._module, "get_account_snapshot", None)
        if not callable(fn):
            return {"status": "error", "error": "missing get_account_snapshot"}
        cfg = self._config or _load_vibe_binance_config()
        try:
            return fn(cfg)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_positions(self) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "binance connector not loaded"}
        fn = getattr(self._module, "get_positions", None)
        if not callable(fn):
            return {"status": "ok", "positions": []}
        cfg = self._config or _load_vibe_binance_config()
        try:
            return fn(cfg)
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_open_orders(self, include_executions: bool = False) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "binance connector not loaded"}
        fn = getattr(self._module, "get_open_orders", None)
        if not callable(fn):
            return {"status": "ok", "open_orders": []}
        cfg = self._config or _load_vibe_binance_config()
        try:
            return fn(cfg, include_executions=include_executions)
        except TypeError:
            try:
                return fn(cfg)
            except Exception as exc:
                return {"status": "error", "error": str(exc)}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def get_quote(self, symbol: str) -> dict[str, Any]:
        if self._module is None:
            return {"status": "error", "error": "binance connector not loaded"}
        fn = getattr(self._module, "get_quote", None)
        if not callable(fn):
            return {"status": "error", "error": "missing get_quote"}
        cfg = self._config or _load_vibe_binance_config()
        try:
            return fn(symbol, config=cfg)
        except TypeError:
            try:
                return fn(symbol)
            except Exception as exc:
                return {"status": "error", "error": str(exc)}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}


# ── optional Vibe-Trading connector import ──

def try_import_vibe_connector(broker_name: str = "mt5") -> Optional[Any]:
    """Attempt to import a Vibe-Trading connector module by broker name.

    Returns the connector module or None if unavailable. This is opt-in:
    QNA must add the Vibe-Trading repo to ``sys.path`` or install it as a
    package for these imports to succeed.
    """
    import importlib
    import sys

    module_map = {
        "mt5": "src.trading.connectors.mt5.reads",
        "binance": "src.trading.connectors.binance.usdm",
    }
    module_name = module_map.get(broker_name.lower())
    if not module_name:
        return None
    try:
        return importlib.import_module(module_name)
    except Exception:
        return None


def _load_vibe_mt5_config() -> Any | None:
    module = try_import_vibe_connector("mt5")
    if module is None:
        return None
    load = getattr(module, "load_config", None)
    if not callable(load):
        return None
    try:
        return load()
    except Exception:
        return None


def _load_vibe_binance_config() -> Any | None:
    module = try_import_vibe_connector("binance")
    if module is None:
        return None
    load = getattr(module, "load_config", None)
    if not callable(load):
        return None
    try:
        return load()
    except Exception:
        return None


# ── internal helpers ──

def _open_orders_rows(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        orders = payload.get("orders") or payload.get("open_orders") or []
        return [r for r in orders if isinstance(r, dict)]
    return []


def _order_to_vibe_dict(order: Order) -> Dict[str, Any]:
    return {
        "id": order.id,
        "symbol": order.symbol,
        "side": order.side.value,
        "type": order.order_type.value,
        "quantity": order.quantity,
        "price": order.price,
        "stop_price": order.stop_price,
        "stop_loss": order.stop_loss,
        "take_profit": order.take_profit,
        "time_in_force": order.time_in_force,
        "status": order.status.value,
        "client_order_id": order.id,
        "metadata": order.metadata or {},
    }


def _order_from_vibe_dict(payload: Dict[str, Any], fallback_id: str) -> Order:
    return Order(
        id=_as_str(payload.get("id") or payload.get("order_id") or fallback_id),
        symbol=_as_str(payload.get("symbol")),
        side=_side_from_str(payload.get("side") or payload.get("direction")),
        order_type=_order_type_from_str(payload.get("type") or payload.get("order_type")),
        quantity=_as_float(payload.get("quantity") or payload.get("qty") or 0.0),
        price=_as_float(payload.get("price"), default=None) or None,
        stop_price=_as_float(payload.get("stop_price") or payload.get("stopPrice"), default=None) or None,
        stop_loss=_as_float(payload.get("stop_loss") or payload.get("stopLoss"), default=None) or None,
        take_profit=_as_float(payload.get("take_profit") or payload.get("takeProfit"), default=None) or None,
        time_in_force=_as_str(payload.get("time_in_force") or payload.get("timeInForce") or "GTC"),
        status=_status_from_str(payload.get("status") or payload.get("state")),
    )


def asyncio_ismethod(value: Any) -> bool:
    return callable(value) and hasattr(value, "__await__")
