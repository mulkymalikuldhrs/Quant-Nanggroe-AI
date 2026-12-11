"""Exness broker — MT5 Web API adapter (RSA-signed REST, no live calls in tests).

The adapter is deliberately env-gated:

    EXNESS_API_KEY       API key id sent in ``X-Exness-Key``
    EXNESS_API_SECRET    RSA private key (PEM) or base64-encoded DER
    EXNESS_API_HOST      optional pinned host; skips discovery
    EXNESS_API_HOSTS     optional comma-separated discovery candidates

With no ``EXNESS_API_KEY``/``EXNESS_API_SECRET`` the client is inert: it does
not touch the network, ``connect()`` returns ``False`` and account discovery
returns an empty list. That is what makes it safe in CI and on a workstation
that has never been provisioned for Exness.

Signing
-------
Every authenticated request signs a canonical string with RSA PKCS#1 v1.5 /
SHA-256 and sends the base64 signature::

    METHOD \n PATH \n TIMESTAMP_MS \n BODY_BYTES

A 401/403 response is raised as :class:`AuthenticationError` — never retried,
never downgraded to an empty result.

Host discovery
--------------
Exness serves the MT5 Web API from more than one hostname and the correct one
can differ per region. ``discover_host()`` probes candidates in order and
caches the first that answers ``GET /api/v1/ping`` with 200. A pinned
``EXNESS_API_HOST`` bypasses probing entirely.

Capabilities
------------
REST account / position / market-data / order endpoints are implemented.
Streaming (WebSocket) is not: ``subscribe_*`` raise instead of pretending a
subscription exists, so callers must poll or use another transport.

Capital safety
--------------
``place_order`` calls
:func:`quant_nanggroe.engine.risk.trading_permission.enforce_trading_permission`
before every request. Capital remains NO-GO, so an unadmitted strategy is
refused locally and no order reaches the broker.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from quant_nanggroe.engine.risk.trading_permission import enforce_trading_permission
from quant_nanggroe.exchange.base import (
    AuthenticationError,
    ConnectionError,
    ExchangeConfig,
    ExchangeError,
    ExchangeInterface,
    ExchangeState,
    InsufficientFundsError,
    MarketDataError,
    OrderError,
    RateLimitError,
    WebSocketCallback,
)
from quant_nanggroe.types.market import OHLCV, OrderBook, OrderBookLevel, Ticker, TimeFrame
from quant_nanggroe.types.orders import Order, OrderSide, OrderStatus, OrderType
from quant_nanggroe.types.positions import Portfolio, Position, PositionSide

logger = logging.getLogger(__name__)

NAME = "exness"

DEFAULT_HOSTS: Tuple[str, ...] = (
    "https://api.exness.com",
    "https://mt5.exness.com",
)

#: ``transport(method, url, headers, body) -> (status, headers, body_bytes)``.
Transport = Callable[[str, str, Dict[str, str], bytes], Tuple[int, Dict[str, str], bytes]]

PING_PATH = "/api/v1/ping"
ACCOUNTS_PATH = "/api/v1/accounts"
BALANCE_PATH = "/api/v1/balance"
POSITIONS_PATH = "/api/v1/positions"
ORDERS_PATH = "/api/v1/orders"
SYMBOLS_PATH = "/api/v1/symbols"
TICKER_PATH = "/api/v1/ticker"
CANDLES_PATH = "/api/v1/candles"
DEPTH_PATH = "/api/v1/depth"
TRADES_PATH = "/api/v1/trades"


# ---------------------------------------------------------------------------
# Signing
# ---------------------------------------------------------------------------

def load_private_key(secret: str) -> rsa.RSAPrivateKey:
    """Parse a PEM or base64-DER RSA private key.

    Raises ``AuthenticationError`` for anything unusable. The message never
    contains the key material.
    """
    raw = (secret or "").strip()
    if not raw:
        raise AuthenticationError("EXNESS_API_SECRET is not configured", exchange=NAME)
    try:
        if "BEGIN" in raw:
            data = raw.encode("utf-8")
        else:
            try:
                data = base64.b64decode(raw, validate=True)
            except Exception:
                # Tolerate whitespace-wrapped base64 pasted from a shell.
                data = base64.b64decode("".join(raw.split()))
        key = serialization.load_der_private_key(data, password=None) \
            if "BEGIN" not in raw else serialization.load_pem_private_key(data, password=None)
    except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise AuthenticationError(
            "EXNESS_API_SECRET is not a loadable RSA private key", exchange=NAME,
        ) from exc
    if not isinstance(key, rsa.RSAPrivateKey):
        raise AuthenticationError(
            "EXNESS_API_SECRET is not an RSA private key", exchange=NAME,
        )
    return key


def canonical_payload(method: str, path: str, timestamp_ms: int, body: bytes = b"") -> bytes:
    """Exact bytes covered by the signature. Path includes the query string."""
    head = f"{method.upper()}\n{path}\n{int(timestamp_ms)}\n".encode("utf-8")
    return head + (body or b"")


def sign_request(
    method: str,
    path: str,
    body: bytes = b"",
    *,
    secret: Optional[str] = None,
    timestamp_ms: Optional[int] = None,
) -> Tuple[str, str]:
    """Return ``(timestamp_ms_as_str, base64_signature)`` for one request.

    ``timestamp_ms`` is injectable so tests are deterministic and so a caller
    retrying a request can reuse the signed timestamp.
    """
    key = load_private_key(secret if secret is not None else os.environ.get("EXNESS_API_SECRET", ""))
    ts = int(timestamp_ms if timestamp_ms is not None else time.time() * 1000)
    signature = key.sign(
        canonical_payload(method, path, ts, body),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return str(ts), base64.b64encode(signature).decode("ascii")


# ---------------------------------------------------------------------------
# Default transport
# ---------------------------------------------------------------------------

def urllib_transport(timeout: int = 30) -> Transport:
    """Build the stdlib transport. Tests inject their own instead."""

    def _send(method: str, url: str, headers: Dict[str, str], body: bytes):
        req = urllib.request.Request(url, data=body or None, headers=headers, method=method.upper())
        context = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as exc:  # status is data, not an exception
            return exc.code, dict(exc.headers.items()) if exc.headers else {}, exc.read()
        except urllib.error.URLError as exc:
            raise ConnectionError(f"Exness transport failed: {exc.reason}", exchange=NAME) from exc

    return _send


# ---------------------------------------------------------------------------
# Broker
# ---------------------------------------------------------------------------

class ExnessBroker(ExchangeInterface):
    """RSA-signed REST adapter for the Exness MT5 Web API."""

    def __init__(
        self,
        config: Optional[ExchangeConfig] = None,
        *,
        transport: Optional[Transport] = None,
        api_secret: Optional[str] = None,
        hosts: Optional[List[str]] = None,
        host: Optional[str] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self._config = config or ExchangeConfig(exchange_id=NAME)
        self._state = ExchangeState.DISCONNECTED
        self._transport: Transport = transport or urllib_transport(self._config.timeout)
        self._clock = clock or time.time
        self._api_key: Optional[str] = (
            self._config.api_key or os.environ.get("EXNESS_API_KEY") or None
        )
        # Never persist the secret as an attribute name that reprs it; the
        # ExchangeConfig field is already repr=False, and this one is private.
        self._secret: Optional[str] = (
            api_secret if api_secret is not None
            else self._config.api_secret or os.environ.get("EXNESS_API_SECRET") or None
        )
        self._hosts: List[str] = list(
            hosts
            or self._env_hosts()
            or ([os.environ["EXNESS_API_HOST"]]
                if os.environ.get("EXNESS_API_HOST") else DEFAULT_HOSTS)
        )
        self._host_cache: Optional[str] = (
            (host.rstrip("/") if host else None)
            or os.environ.get("EXNESS_API_HOST") or None
        )
        self._host_probes: List[str] = []
        self._account_login: Optional[int] = None
        self._key = None  # parsed private key, lazy

    # ----- identity / lifecycle -----

    @property
    def name(self) -> str:
        return NAME

    @property
    def state(self) -> ExchangeState:
        return self._state

    def is_connected(self) -> bool:
        return self._state is ExchangeState.CONNECTED

    @property
    def has_credentials(self) -> bool:
        return bool(self._api_key and self._secret)

    @property
    def account_login(self) -> Optional[int]:
        """Login bound by ``discover_accounts()``/``connect()``, if any."""
        return self._account_login

    @staticmethod
    def _env_hosts() -> List[str]:
        raw = os.environ.get("EXNESS_API_HOSTS", "")
        return [h.strip().rstrip("/") for h in raw.replace(";", ",").split(",") if h.strip()]

    def _private_key(self):
        if self._key is None:
            self._key = load_private_key(self._secret or "")
        return self._key

    async def connect(self) -> bool:
        if not self.has_credentials:
            # Inert by design: no key material, no network.
            self._state = ExchangeState.ERROR
            return False
        self._state = ExchangeState.CONNECTING
        try:
            host = self._host_cache or await self.discover_host()
            await self._request("GET", ACCOUNTS_PATH, host=host, signed=True)
            self._state = ExchangeState.CONNECTED
            return True
        except ExchangeError as exc:
            logger.warning("Exness connect failed: %s", exc)
            self._state = ExchangeState.ERROR
            return False

    async def disconnect(self) -> None:
        self._state = ExchangeState.DISCONNECTED
        self._account_login = None

    async def health_check(self) -> bool:
        if not self.has_credentials:
            return False
        try:
            await self._request("GET", PING_PATH, signed=False, auth_required=False)
            return True
        except ExchangeError:
            return False

    # ----- host discovery -----

    async def discover_host(self, force: bool = False) -> str:
        """Return the first candidate host that answers ping, cached in-process."""
        if self._host_cache and not force:
            return self._host_cache
        errors: List[str] = []
        seen: set[str] = set()
        for host in self._hosts:
            host = host.rstrip("/")
            if not host or host in seen:
                continue
            seen.add(host)
            self._host_probes.append(host)
            try:
                status, _, raw = await self._send("GET", host + PING_PATH, {}, b"")
            except ExchangeError as exc:
                errors.append(f"{host}: {exc}")
                continue
            if status == 200:
                self._host_cache = host
                logger.info("Exness host resolved to %s", host)
                return host
            errors.append(f"{host}: HTTP {status}")
        raise ConnectionError(
            "no Exness API host answered ping: " + "; ".join(errors or ["no candidates"]),
            exchange=NAME,
        )

    # ----- HTTP -----

    async def _send(self, method: str, url: str, headers: Dict[str, str], body: bytes):
        return await asyncio.to_thread(self._transport, method, url, headers, body)

    def _signed_headers(self, method: str, path: str, body: bytes) -> Dict[str, str]:
        if not self._api_key:
            raise AuthenticationError("EXNESS_API_KEY is not configured", exchange=NAME)
        if not self._secret:
            raise AuthenticationError("EXNESS_API_SECRET is not configured", exchange=NAME)
        ts, signature = sign_request(
            method, path, body,
            secret=self._secret,
            timestamp_ms=int(self._clock() * 1000),
        )
        return {
            "X-Exness-Key": self._api_key,
            "X-Exness-Timestamp": ts,
            "X-Exness-Signature": signature,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "qna-exness-adapter/1",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: Optional[Dict[str, Any]] = None,
        host: Optional[str] = None,
        signed: bool = True,
        auth_required: bool = True,
    ) -> Any:
        if auth_required and not self.has_credentials:
            raise AuthenticationError("Exness credentials are not configured", exchange=NAME)
        base = host or self._host_cache or await self.discover_host()
        raw_body = b"" if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers = (
            self._signed_headers(method, path, raw_body)
            if signed else {"Accept": "application/json"}
        )
        status, _, response_body = await self._send(method, base + path, headers, raw_body)
        if status in (401, 403):
            # This is the negative control: a rejected signature/timestamp is an
            # authentication failure, never an empty success.
            raise AuthenticationError(
                f"Exness rejected the request (HTTP {status})", exchange=NAME,
            )
        if status == 429:
            raise RateLimitError("Exness rate limit", exchange=NAME)
        text = (response_body or b"").decode("utf-8", "replace")
        if status >= 400:
            if status == 402 or "insufficient" in text.lower():
                raise InsufficientFundsError(f"Exness HTTP {status}: {text[:200]}", exchange=NAME)
            raise ExchangeError(f"Exness HTTP {status} on {path}: {text[:300]}", exchange=NAME)
        if not text.strip():
            return {}
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ExchangeError(f"Exness returned non-JSON on {path}", exchange=NAME) from exc

    @staticmethod
    def _items(payload: Any, *keys: str) -> List[Dict[str, Any]]:
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        if isinstance(payload, dict):
            for key in keys:
                if key not in payload:
                    continue
                value = payload[key]
                if isinstance(value, list):
                    # An explicit empty collection is an empty result, not a
                    # wrapper object.
                    return [row for row in value if isinstance(row, dict)]
                if isinstance(value, dict):
                    return [value]
                return []
            # A single-object response.
            return [payload]
        raise MarketDataError("Exness response is not an object or list", exchange=NAME)

    # ----- account / discovery -----

    async def discover_accounts(self) -> List[Dict[str, Any]]:
        """Read-only account list.

        No credential pair at all → ``[]`` with no network (inert install).
        A half-configured client (key without secret, or vice versa) raises
        ``AuthenticationError``: silently reporting "no accounts" would hide a
        broken provisioning step.
        """
        if not self._api_key and not self._secret:
            return []
        if not self.has_credentials:
            raise AuthenticationError(
                "Exness key/secret pair is incomplete", exchange=NAME,
            )
        payload = await self._request("GET", ACCOUNTS_PATH)
        rows: List[Dict[str, Any]] = []
        for item in self._items(payload, "accounts", "data", "result"):
            login = item.get("login", item.get("account"))
            try:
                login_int = int(login)
            except (TypeError, ValueError):
                logger.warning("Exness discovery skipped an account without a numeric login")
                continue
            rows.append({
                "login": login_int,
                "server": str(item.get("server", "") or ""),
                "name": str(item.get("name", "") or ""),
                "currency": str(item.get("currency", "") or "") or None,
                "balance": _opt_float(item.get("balance")),
                "equity": _opt_float(item.get("equity")),
                # Discovery NEVER enables trading; the ledger keeps False.
                "tradable": False,
            })
        if rows:
            self._account_login = int(rows[0]["login"])
        return rows

    async def get_balance(self) -> Dict[str, float]:
        payload = await self._request("GET", BALANCE_PATH)
        items = self._items(payload, "balances", "data", "result")
        out: Dict[str, float] = {}
        for row in items:
            asset = str(row.get("currency", row.get("asset", "")) or "")
            amount = _opt_float(row.get("free", row.get("balance")))
            if asset and amount is not None:
                out[asset] = amount
        return out

    async def get_positions(self) -> List[Position]:
        payload = await self._request("GET", POSITIONS_PATH)
        out: List[Position] = []
        for row in self._items(payload, "positions", "data", "result"):
            try:
                out.append(_position_from_row(row))
            except (KeyError, TypeError, ValueError) as exc:
                raise MarketDataError(
                    f"Exness position payload malformed: {exc}", exchange=NAME,
                ) from exc
        return out

    async def get_portfolio(self) -> Portfolio:
        positions = await self.get_positions()
        balances = await self.get_balance()
        cash = float(sum(balances.values()))
        if cash <= 0:
            raise MarketDataError(
                "Exness portfolio has no positive cash balance; refusing to invent capital",
                exchange=NAME,
            )
        book: Dict[str, Position] = {}
        for pos in positions:
            key = pos.symbol if pos.symbol not in book else f"{pos.symbol}:{pos.ticket}"
            book[key] = pos
        realized = sum(p.realized_pnl for p in positions)
        unrealized = sum(p.unrealized_pnl for p in positions)
        return Portfolio(
            name=f"exness:{self._account_login or 'unknown'}",
            currency=next(iter(balances), "USD") if len(balances) == 1 else "USD",
            initial_capital=cash,
            cash=cash,
            positions=book,
            total_value=cash + unrealized,
            total_unrealized_pnl=unrealized,
            total_realized_pnl=realized,
        )

    # ----- trading -----

    async def place_order(
        self,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        client_order_id: Optional[str] = None,
        strategy_name: Optional[str] = None,
        agent_name: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Order:
        """Submit an order, but only after the capital/evidence gate allows it."""
        # Gate BEFORE any network call. There is no reduce-only escape hatch
        # here: this method opens risk, and closing paths are not exposed
        # through it yet. Unknown strategy => denied.
        enforce_trading_permission(strategy_name, risk_reducing=False, symbol=symbol)

        if order_type in (OrderType.LIMIT, OrderType.STOP_LIMIT) and price is None:
            raise OrderError("limit order requires a price", exchange=NAME)
        if order_type in (OrderType.STOP, OrderType.STOP_LIMIT) and stop_price is None:
            raise OrderError("stop order requires a stop_price", exchange=NAME)
        if not self.is_connected():
            raise OrderError("Exness broker is not connected", exchange=NAME)

        body = {
            "symbol": symbol,
            "side": side.value,
            "type": order_type.value,
            "volume": float(quantity),
        }
        if price is not None:
            body["price"] = float(price)
        if stop_price is not None:
            body["stop_price"] = float(stop_price)
        if client_order_id:
            body["client_order_id"] = client_order_id
        if strategy_name:
            body["strategy"] = strategy_name
        payload = await self._request("POST", ORDERS_PATH, body=body)
        item = self._items(payload, "order", "data", "result")[0]
        broker_id = item.get("id", item.get("ticket", item.get("order_id")))
        if broker_id is None:
            raise OrderError(
                "Exness order response carried no broker id; refusing to treat "
                "an unacknowledged submission as filled", exchange=NAME,
            )
        return Order(
            id=str(broker_id),
            broker_id=NAME,
            broker_order_id=str(broker_id),
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=float(quantity),
            price=price,
            stop_price=stop_price,
            status=OrderStatus(str(item.get("status", "submitted")).lower())
            if str(item.get("status", "submitted")).lower() in OrderStatus._value2member_map_
            else OrderStatus.SUBMITTED,
            filled_quantity=_opt_float(item.get("filled_volume", item.get("filled_quantity"))) or 0.0,
            average_fill_price=_opt_float(item.get("average_fill_price", item.get("avg_price"))),
            strategy_name=strategy_name,
            agent_name=agent_name,
            notes=notes,
        )

    async def cancel_order(self, order_id: str, symbol: Optional[str] = None) -> Order:
        payload = await self._request(
            "DELETE", f"{ORDERS_PATH}/{urllib.parse.quote(str(order_id))}",
        )
        item = self._items(payload, "order", "data", "result")[0]
        if symbol is None:
            symbol = str(item.get("symbol", "") or "")
        if not symbol:
            raise OrderError("cancel response did not identify the symbol", order_id=str(order_id), exchange=NAME)
        return _order_from_row(item, symbol=symbol, fallback_id=str(order_id))

    async def get_order(self, order_id: str, symbol: Optional[str] = None) -> Order:
        payload = await self._request(
            "GET", f"{ORDERS_PATH}/{urllib.parse.quote(str(order_id))}",
        )
        item = self._items(payload, "order", "data", "result")[0]
        if symbol is None:
            symbol = str(item.get("symbol", "") or "")
        if not symbol:
            raise OrderError("order response did not identify the symbol", order_id=str(order_id), exchange=NAME)
        return _order_from_row(item, symbol=symbol, fallback_id=str(order_id))

    # ----- market data -----

    async def get_markets(self) -> List[str]:
        payload = await self._request("GET", SYMBOLS_PATH)
        items = self._items(payload, "symbols", "data", "result")
        out: List[str] = []
        for row in items:
            sym = row.get("symbol", row.get("name"))
            if isinstance(sym, str) and sym:
                out.append(sym)
        return sorted(set(out))

    async def get_ohlcv(
        self,
        symbol: str,
        timeframe: TimeFrame = TimeFrame.D1,
        since: Optional[datetime] = None,
        limit: int = 500,
    ) -> List[OHLCV]:
        query = {"symbol": symbol, "timeframe": timeframe.value, "limit": int(limit)}
        if since is not None:
            query["since"] = int(since.timestamp())
        payload = await self._request("GET", CANDLES_PATH + "?" + urllib.parse.urlencode(query))
        out: List[OHLCV] = []
        for row in self._items(payload, "candles", "data", "result"):
            try:
                out.append(OHLCV(
                    symbol=symbol,
                    timestamp=_as_utc(row.get("time", row.get("timestamp"))),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row.get("volume", 0) or 0),
                ))
            except (KeyError, TypeError, ValueError) as exc:
                raise MarketDataError(f"Exness candle payload malformed: {exc}", exchange=NAME) from exc
        return out

    async def get_ticker(self, symbol: str) -> Ticker:
        payload = await self._request(
            "GET", TICKER_PATH + "?" + urllib.parse.urlencode({"symbol": symbol}),
        )
        item = self._items(payload, "ticker", "data", "result")[0]
        bid = _opt_float(item.get("bid"))
        ask = _opt_float(item.get("ask"))
        last = _opt_float(item.get("last", item.get("price"))) or bid or ask
        if last is None or last <= 0:
            raise MarketDataError("Exness ticker has no usable price", exchange=NAME)
        return Ticker(
            symbol=symbol,
            timestamp=_as_utc(item.get("time", item.get("timestamp"))),
            last_price=last,
            bid=bid,
            ask=ask,
            bid_volume=_opt_float(item.get("bid_volume")),
            ask_volume=_opt_float(item.get("ask_volume")),
            volume_24h=_opt_float(item.get("volume")),
        )

    async def get_orderbook(self, symbol: str, limit: int = 20) -> OrderBook:
        payload = await self._request(
            "GET", DEPTH_PATH + "?" + urllib.parse.urlencode({"symbol": symbol, "limit": int(limit)}),
        )
        item = self._items(payload, "orderbook", "data", "result")[0]
        bids = _levels(item.get("bids", []), "bid")
        asks = _levels(item.get("asks", []), "ask")
        best_bid = bids[0].price if bids else None
        best_ask = asks[0].price if asks else None
        spread = (best_ask - best_bid) if best_bid and best_ask else None
        mid = ((best_ask + best_bid) / 2) if best_bid and best_ask else None
        return OrderBook(
            symbol=symbol,
            timestamp=_as_utc(item.get("time", item.get("timestamp"))),
            bids=bids,
            asks=asks,
            spread=spread,
            mid_price=mid,
        )

    async def get_trades(
        self,
        symbol: str,
        since: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"symbol": symbol, "limit": int(limit)}
        if since is not None:
            query["since"] = int(since.timestamp())
        payload = await self._request("GET", TRADES_PATH + "?" + urllib.parse.urlencode(query))
        out: List[Dict[str, Any]] = []
        for row in self._items(payload, "trades", "data", "result"):
            out.append({
                "id": str(row.get("id", row.get("ticket", ""))),
                "price": _opt_float(row.get("price")),
                "amount": _opt_float(row.get("volume", row.get("amount"))),
                "side": str(row.get("side", "") or ""),
                "timestamp": row.get("time", row.get("timestamp")),
            })
        return out

    # ----- streaming: explicit capability boundary -----

    async def subscribe_ticker(self, symbol: str, callback: WebSocketCallback) -> None:
        raise ExchangeError("Exness adapter has no streaming transport; poll get_ticker", exchange=NAME)

    async def subscribe_orderbook(self, symbol: str, callback: WebSocketCallback) -> None:
        raise ExchangeError("Exness adapter has no streaming transport; poll get_orderbook", exchange=NAME)

    async def subscribe_trades(self, symbol: str, callback: WebSocketCallback) -> None:
        raise ExchangeError("Exness adapter has no streaming transport; poll get_trades", exchange=NAME)

    async def unsubscribe(self, symbol: str, channel: str) -> None:
        raise ExchangeError("Exness adapter has no streaming subscriptions", exchange=NAME)


# ---------------------------------------------------------------------------
# Mapping helpers
# ---------------------------------------------------------------------------

def _opt_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_utc(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        # Exness timestamps are seconds in REST; accept ms when obviously so.
        seconds = float(value) / 1000.0 if float(value) > 10_000_000_000 else float(value)
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _position_from_row(row: Dict[str, Any]) -> Position:
    side_raw = str(row.get("side", row.get("type", "long"))).lower()
    side = PositionSide.SHORT if side_raw in ("short", "sell", "1") else PositionSide.LONG
    volume = float(row["volume"])
    entry = float(row["price_open"] if "price_open" in row else row["entry_price"])
    current = float(row.get("price_current", row.get("current_price", entry)) or entry)
    if volume <= 0 or entry <= 0 or current <= 0:
        raise ValueError("position has non-positive volume/price")
    profit = _opt_float(row.get("profit")) or 0.0
    return Position(
        symbol=str(row["symbol"]),
        side=side,
        quantity=volume,
        entry_price=entry,
        current_price=current,
        unrealized_pnl=profit,
        cost_basis=entry * volume,
        market_value=current * volume,
        ticket=int(row["ticket"]) if row.get("ticket") is not None else None,
    )


def _order_from_row(row: Dict[str, Any], *, symbol: str, fallback_id: str) -> Order:
    side = OrderSide.SELL if str(row.get("side", "buy")).lower() in ("sell", "short") else OrderSide.BUY
    try:
        otype = OrderType(str(row.get("type", "market")).lower())
    except ValueError:
        otype = OrderType.MARKET
    status_raw = str(row.get("status", "submitted")).lower()
    status = OrderStatus(status_raw) if status_raw in OrderStatus._value2member_map_ else OrderStatus.SUBMITTED
    return Order(
        id=str(row.get("id", row.get("ticket", fallback_id))),
        broker_id=NAME,
        broker_order_id=str(row.get("id", row.get("ticket", fallback_id))),
        symbol=symbol,
        side=side,
        order_type=otype,
        quantity=max(_opt_float(row.get("volume")) or 0.0, 1e-12),
        price=_opt_float(row.get("price")),
        stop_price=_opt_float(row.get("stop_price")),
        status=status,
    )


def _levels(raw: Any, label: str) -> List[OrderBookLevel]:
    out: List[OrderBookLevel] = []
    if not isinstance(raw, list):
        return out
    for row in raw:
        try:
            if isinstance(row, dict):
                price, qty = float(row["price"]), float(row["volume"] if "volume" in row else row["quantity"])
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                price, qty = float(row[0]), float(row[1])
            else:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        if price > 0 and qty > 0:
            out.append(OrderBookLevel(price=price, quantity=qty))
    out.sort(key=lambda lvl: lvl.price, reverse=(label == "bid"))
    return out
