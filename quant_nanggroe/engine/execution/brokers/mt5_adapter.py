"""Async adapter: MT5Broker (BrokerConnector, sync) -> engine.execution.base.Broker (async).

ponytail: two ABCs existed (engine base.Broker vs connectors broker_base.BrokerConnector);
MT5Broker implemented the wrong one, so it never reached ExecutionManager. This thin
adapter bridges them. No new broker logic — only sync->async + type mapping.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from quant_nanggroe.connectors.broker_base import Order as ConnOrder
from quant_nanggroe.connectors.mt5_broker import MT5Broker
from quant_nanggroe.connectors.mt5x_broker import MT5XRefused
from quant_nanggroe.engine.execution.base import (
    AccountInfo,
    Broker,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionInfo,
)
from quant_nanggroe.engine.execution.brokers.retcodes import (
    MT5PartialFill,
    MT5TradeRefused,
    TradeErrorClass,
)
from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied

logger = logging.getLogger(__name__)

# MT5 TRADE_RETCODE values that warrant a single retry (stale price / slow server)
_MT5_REQUOTE = 10004
_MT5_TIMEOUT = 10013

#: error_code stamped when the constitutional permission gate refused the order.
#: Distinct from every broker retcode and from the adapter's own codes so an
#: operator reading rejections can tell "the constitution said no" apart from
#: "the broker said no". Never reuse a broker-looking value here.
PERMISSION_DENIED_ERROR_CODE = "TRADING_PERMISSION_DENIED"


_SIDE_MAP = {"BUY": "buy", "SELL": "sell"}
_REV_SIDE = {"buy": OrderSide.BUY, "sell": OrderSide.SELL}

#: MT5 timeframe enum for M15. Kept local so ``get_rates`` does not need the
#: raw MetaTrader5 package just to resolve a default.
_DEFAULT_TIMEFRAME = 16385


class CircuitBreaker:
    """Simple circuit breaker for broker adapter.

    Trips after `threshold` consecutive failures within `window_seconds`.
    Once tripped, all operations are blocked for `recovery_seconds`.
    """

    def __init__(self, threshold: int = 5, window_seconds: float = 60.0, recovery_seconds: float = 300.0) -> None:
        self._threshold = threshold
        self._window_seconds = window_seconds
        self._recovery_seconds = recovery_seconds
        self._failures: list[float] = []
        self._tripped_at: Optional[float] = None

    @property
    def is_tripped(self) -> bool:
        if self._tripped_at is None:
            return False
        if time.monotonic() - self._tripped_at > self._recovery_seconds:
            self._tripped_at = None
            self._failures.clear()
            logger.info("Circuit breaker reset after recovery window")
            return False
        return True

    def record_success(self) -> None:
        self._failures.clear()

    def record_failure(self) -> None:
        now = time.monotonic()
        # Prune failures outside the window
        self._failures = [t for t in self._failures if now - t <= self._window_seconds]
        self._failures.append(now)
        if len(self._failures) >= self._threshold:
            self._tripped_at = now
            logger.critical(
                "Circuit breaker TRIPPED: %d failures in %.0fs — blocking orders for %.0fs",
                self._threshold, self._window_seconds, self._recovery_seconds,
            )


class MT5ExecutionBroker(Broker):
    """Wraps a connected MT5Broker into the async execution-engine Broker ABC."""

    def __init__(self, mt5: MT5Broker) -> None:
        self._mt5 = mt5
        self._circuit_breaker = CircuitBreaker()

    @property
    def name(self) -> str:
        # Multi-terminal copytrade: each MT5Broker has its own terminal_path
        # and active account. Make the name unique so ExecutionManager._brokers
        # does not overwrite one broker with another under the same "mt5" key.
        login = getattr(self._mt5, "login", None)
        if login and login > 0:
            return f"mt5-{login}"
        tp = getattr(self._mt5, "terminal_path", "")
        if tp:
            return f"mt5-{'terminal'}-{abs(hash(tp)) % 100000}"
        return "mt5"

    @property
    def is_connected(self) -> bool:
        return self._mt5.connected

    @property
    def login(self) -> int:
        """MT5 login this adapter trades, or 0 before the terminal reports one.

        Execution routing keys on this: an order tagged with a login must only
        reach the adapter that owns it.
        """
        try:
            return int(getattr(self._mt5, "login", 0) or 0)
        except (TypeError, ValueError):
            return 0

    def get_contract_size(self, symbol: str) -> float:
        """Return the live MT5 contract size for risk-notional calculations."""
        return self._mt5.get_contract_size(symbol)

    def get_current_price(self, symbol: str, side: str) -> float:
        """Return the current executable ask/bid used by pre-trade risk checks."""
        return self._mt5.get_current_price(symbol, side)

    def _record_refusal(self, order: Order, exc: "MT5TradeRefused") -> None:
        """Stamp a classified broker refusal onto the order.

        ``error_code`` is the error CLASS, not a broker number: the audit log
        already groups rejections by ``error_code``, so keying it on the class
        is what makes 10017 visible as its own category instead of being
        counted among every other broker failure. The raw retcode is kept
        beside it as metadata, and ``retryable`` records the policy the
        connector applied, so an operator can see that a hard denial was not
        silently resubmitted.
        """
        order.status = OrderStatus.REJECTED
        order.metadata["reason"] = str(exc)
        order.metadata["error_code"] = exc.error_class.value
        order.metadata["retcode"] = exc.retcode
        order.metadata["retcode_name"] = exc.retcode_name
        order.metadata["retryable"] = exc.retryable
        log = logger.critical if exc.error_class is TradeErrorClass.TRADE_DISABLED else logger.warning
        log(
            "Order %s REFUSED by broker (%s retcode=%s retryable=%s): %s",
            order.id, exc.error_class.value, exc.retcode, exc.retryable, exc,
        )

    async def connect(self) -> bool:
        # P0 fix: MT5Broker.connect() already called mt5.initialize() in the
        # builder's live-wiring loop. Calling it again here double-inits the
        # same MT5 terminal in one process -> IPC timeout. Skip if already up.
        if self._mt5.connected:
            return True
        return self._mt5.connect()

    async def disconnect(self) -> None:
        self._mt5.disconnect()

    async def get_account(self) -> AccountInfo:
        # P0 fix: read REAL equity/balance from MT5, not assume equity==balance.
        # Phantom equity fed the risk veto with wrong numbers.
        try:
            snapshot = None
            if hasattr(self._mt5, "account_snapshot"):
                # Both connectors own the account read; no raw MetaTrader5
                # import happens on this path.
                snapshot = self._mt5.account_snapshot()
            if snapshot:
                balance = float(snapshot.get("balance") or 0)
                equity = float(snapshot.get("equity") or balance)
                margin_free = float(snapshot.get("free_margin") or 0)
                return AccountInfo(
                    balance=balance,
                    equity=equity,
                    margin_available=margin_free,
                    buying_power=margin_free,
                )
        except Exception as e:
            logger.warning("MT5 get_account failed: %s", e)
        bal = self._mt5.get_balance()
        try:
            eq = float(self._mt5.get_equity())
        except Exception:
            eq = bal
        return AccountInfo(balance=bal, equity=eq, margin_available=bal, buying_power=bal)

    async def submit_order(self, order: Order) -> Order:
        # Circuit breaker gate — fail-fast if tripped
        if self._circuit_breaker.is_tripped:
            order.status = OrderStatus.REJECTED
            order.metadata["reason"] = "Circuit breaker tripped — MT5 unavailable"
            order.metadata["error_code"] = "CIRCUIT_BREAKER"
            logger.critical("Order %s rejected: circuit breaker tripped", order.id)
            return order

        # A market-order submission is not idempotent.  Once ``place_order``
        # returns, the broker may already have filled it even when a following
        # quote lookup fails or the client sees a transient error.  Retrying
        # here used to submit the same live order up to three times.  Treat all
        # ambiguous outcomes as rejected locally and let broker reconciliation
        # establish the actual position before any later order is considered.
        try:
            conn_order = ConnOrder(
                symbol=order.symbol,
                side=_SIDE_MAP.get(order.side.value, "buy"),
                quantity=order.quantity,
                order_type=order.order_type.value.lower(),
                price=order.price,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                # Carry strategy attribution and reduce_only into the connector.
                # The edge gate reads the strategy from here, and without this
                # dict the order was rejected before reaching order_send.
                metadata=dict(order.metadata or {}),
            )
            result = self._mt5.place_order(conn_order)
            if not result:
                self._circuit_breaker.record_failure()
                order.status = OrderStatus.REJECTED
                order.metadata["reason"] = "MT5 order rejected"
                order.metadata["error_code"] = "REJECTED"
                return order

            price = await self.get_price(order.symbol)
            if price <= 0:
                self._circuit_breaker.record_failure()
                # NOT a rejection: `place_order` already returned, so the
                # broker may hold a live order while this process cannot price
                # it. REJECTED made the status contradict the error code and
                # invited a retry that could double-submit.
                order.status = OrderStatus.UNKNOWN
                order.metadata["reason"] = "MT5 submission outcome requires broker reconciliation: quote unavailable"
                order.metadata["error_code"] = "AMBIGUOUS_SUBMISSION"
                order.metadata["broker_order_id"] = result
                logger.critical(
                    "Order %s submitted but fill cannot be verified for %s; "
                    "blocking retries until broker reconciliation",
                    order.id, order.symbol,
                )
                return order

            # Success — reset circuit breaker
            self._circuit_breaker.record_success()
            order.status = OrderStatus.FILLED
            order.metadata["fill_price"] = price
            order.metadata["broker_order_id"] = result
            order.metadata["error_code"] = "OK"
            return order

        except MT5XRefused as exc:
            # MT5X answered with a definite refusal (permission_denied,
            # order_rejected, emergency stop). Nothing filled, so this is not
            # an ambiguous submission and must not trip the circuit breaker.
            order.status = OrderStatus.REJECTED
            order.metadata["reason"] = str(exc)
            order.metadata["error_code"] = str(getattr(exc, "code", None) or "BROKER_REFUSED").upper()
            order.metadata["broker_retcode"] = getattr(exc, "retcode", None)
            order.metadata["mt5x_exit_code"] = getattr(exc, "exit_code", None)
            logger.critical(
                "Order %s REFUSED by MT5X gateway (code=%s retcode=%s) — nothing filled",
                order.id, getattr(exc, "code", None), getattr(exc, "retcode", None),
            )
            return order

        except MT5PartialFill as exc:
            # The broker filled part of the requested volume. This is neither a
            # refusal nor a complete fill, and it must not be retried: the
            # filled leg is already a live position. Preserve the state so
            # reconciliation can close the residue instead of the ledger
            # recording "nothing filled" or "all filled".
            order.status = OrderStatus.PARTIALLY_FILLED
            order.metadata["reason"] = str(exc)
            order.metadata["error_code"] = "PARTIALLY_FILLED"
            order.metadata["broker_order_id"] = exc.order_id
            order.metadata["requested_volume"] = exc.requested_volume
            order.metadata["filled_volume"] = exc.filled_volume
            logger.critical(
                "Order %s PARTIALLY FILLED by broker (order=%s requested=%s filled=%s) "
                "— no retry; reconcile the residual volume",
                order.id, exc.order_id, exc.requested_volume, exc.filled_volume,
            )
            return order

        except MT5TradeRefused as exc:
            # A classified broker refusal. "Trade disabled" (10017) and
            # "market closed" (10018) arrive here as distinct classes and are
            # stamped as distinct audit categories, because an operator
            # reading a run of rejections must be able to tell "the market is
            # shut, resubmit later" from "this account cannot trade at all,
            # stop".
            #
            # It is NOT an ambiguous submission: the broker answered with a
            # definite refusal, so nothing is at risk of having filled. The
            # circuit breaker records nothing either — a hard denial would
            # otherwise trip the breaker and block unrelated legitimate orders.
            self._record_refusal(order, exc)
            return order

        except TradingPermissionDenied as exc:
            # The constitutional permission gate refused the trade.
            # `TradingPermissionDenied` is a `PermissionError`, so the bare
            # `except Exception` below used to swallow it into a plain
            # REJECTED with error_code="EXCEPTION" — indistinguishable from the
            # broker turning an order down. An operator reviewing rejections
            # must be able to tell "the repo's central safety mechanism said no"
            # from "the broker said no"; conflating them is how a system trades
            # a permanently shut gate while every log reads like bad luck.
            #
            # It is NOT a broker failure and not an ambiguous submission: the
            # order never reached MT5, so the circuit breaker records nothing
            # (a recorded failure here would trip the breaker and block
            # unrelated, legitimate orders). Re-raise after stamping the
            # dedicated code so no caller can mistake it for a broker reject.
            order.status = OrderStatus.REJECTED
            order.metadata["reason"] = str(exc)
            order.metadata["error_code"] = PERMISSION_DENIED_ERROR_CODE
            order.metadata["permission_reason"] = getattr(exc, "reason", None)
            order.metadata["permission_strategy"] = getattr(exc, "strategy", None)
            logger.critical(
                "Order %s REFUSED by the constitutional permission gate "
                "(strategy=%s reason=%s) — never reached the broker",
                order.id, getattr(exc, "strategy", None), getattr(exc, "reason", exc),
            )
            raise

        except Exception as e:
            self._circuit_breaker.record_failure()
            order.status = OrderStatus.REJECTED
            order.metadata["reason"] = str(e)
            order.metadata["error_code"] = "EXCEPTION"
            logger.error("MT5 submit_order exception: %s", e, exc_info=True)
            return order

    async def cancel_order(self, order_id: str) -> bool:
        # ponytail: MT5Broker has no cancel API surface; market orders fill instantly.
        logger.warning("MT5 cancel not supported for order %s", order_id)
        return False

    async def get_order(self, order_id: str) -> Optional[Order]:
        if hasattr(self._mt5, "get_order"):
            try:
                return self._mt5.get_order(int(order_id))
            except Exception:
                return None
        if hasattr(self._mt5, "account_snapshot"):
            # MT5X gateway exposes no single-order query; unknown stays unknown.
            return None
        try:
            import MetaTrader5 as mt5
            orders = mt5.orders_get(ticket=int(order_id))
            if orders:
                o = orders[0]
                return Order(
                    id=str(o.ticket),
                    symbol=o.symbol,
                    side=OrderSide.BUY if o.type == 0 else OrderSide.SELL,
                    order_type=OrderType.MARKET,
                    quantity=o.volume_current,
                    price=o.price_open,
                    status=OrderStatus.FILLED,
                )
        except Exception:
            pass
        return None

    async def get_positions(self) -> List[PositionInfo]:
        out: List[PositionInfo] = []
        for p in self._mt5.get_positions():
            # The connector measures notional with the broker contract size.
            # An unmeasured value becomes NaN, not lots*price: the downstream
            # book check treats non-finite as UNMEASURABLE and blocks.
            _mv = getattr(p, "market_value", None)
            out.append(PositionInfo(
                symbol=p.symbol, quantity=p.quantity,
                avg_entry_price=p.entry_price, current_price=p.current_price,
                unrealized_pnl=p.pnl,
                market_value=float(_mv) if _mv is not None else float("nan"),
                ticket=getattr(p, "ticket", None),
                stop_loss=getattr(p, "stop_loss", None),
                take_profit=getattr(p, "take_profit", None),
            ))
        return out

    async def modify_position(
        self, ticket: int, stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Modify a live position's SL/TP via the wrapped MT5Broker connector."""
        if hasattr(self._mt5, "modify_position"):
            return await self._mt5.modify_position(ticket, stop_loss, take_profit)
        return {"success": False, "error": "underlying broker has no modify_position"}

    async def close_position(
        self, ticket: int, volume: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Close a live position (full or partial) via the wrapped MT5Broker."""
        if hasattr(self._mt5, "close_position"):
            return await self._mt5.close_position(ticket, volume)
        return {"success": False, "error": "underlying broker has no close_position"}

    async def get_price(self, symbol: str) -> float:
        """Fetch the current ask price via the selected connector.

        Both connectors expose ``resolve_symbol`` and ``symbol_info_tick``;
        the raw ``MetaTrader5`` module is never imported on this path, so an
        MT5X-only host cannot fall back to a second terminal handle. No tick
        means 0.0, which the caller must treat as unpriceable.
        """
        resolved = self._mt5.resolve_symbol(symbol)
        tick = self._mt5.symbol_info_tick(resolved)
        if tick is None:
            return 0.0
        ask = tick[1] if isinstance(tick, (tuple, list)) else getattr(tick, "ask", None)
        try:
            price = float(ask)
        except (TypeError, ValueError):
            return 0.0
        return price if price > 0 else 0.0

    def get_rates(self, symbol: str, timeframe=None, count: int = 200):
        """Fetch OHLCV via the wrapped connector (owns the live session).

        Routes through the connector to avoid the MetaTrader5
        'copy_rates_from_pos returned exception set' C-API corruption that
        occurs when a second bare `mt5` module handle is used after the
        broker already initialized the terminal in this process.
        """
        tf = timeframe if timeframe is not None else _DEFAULT_TIMEFRAME
        return self._mt5.get_rates(symbol, tf, count)
