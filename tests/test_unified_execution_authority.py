"""One execution-authority decision for live exposure.

Two audited holes this file pins shut:

1. ``POST /api/trading/cycle`` answered 501 but only after reaching into
   ``app.state.exchange_manager`` and lazily calling ``connect_all()``. A route
   that exists to say "not implemented" drove the process-global MT5 terminal
   on the way to its own refusal. The refusal must happen with no app-state
   access at all.

2. Live mode (``QNA_LIVE_TRADING=1``) was checked in the process builder, not
   at the API-to-broker choke point. An order that reached
   ``ExchangeBrokerAdapter.submit_order`` went to ``ExchangeManager.place_order``
   regardless. The gate now lives in the adapter, and it is one-way: it denies
   adding exposure, never risk-reducing actions (close/reduce/cancel/tighten
   stop), so a disabled live mode can never trap an operator inside a position.

3. A client-supplied ``reduce_only`` flag was trusted twice: by
   ``ExecutionManager`` to skip the kill switch and position guards, and by the
   exchange bridge as proof of a reduction. It is now verified against broker
   positions before the order is built, so a same-side or oversized order
   cannot buy itself out of the guards.

The negative control at the end proves the gate is an opt-in, not a permanent
block: with ``QNA_LIVE_TRADING=1`` the same order reaches the fake broker.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import brokers as brokers_routes
from quant_nanggroe.api.routes import trading as trading_routes
from quant_nanggroe.api.routes.trading import (
    ExchangeBrokerAdapter,
    LiveTradingDisabled,
    find_live_trading_refusal,
)
from quant_nanggroe.api.schemas import OrderRequest
from quant_nanggroe.engine.execution.base import (
    Order as ExecOrder,
)
from quant_nanggroe.engine.execution.base import (
    OrderSide as ExecSide,
)
from quant_nanggroe.engine.execution.base import (
    OrderStatus as ExecStatus,
)
from quant_nanggroe.engine.execution.base import (
    OrderType as ExecType,
)
from quant_nanggroe.types.orders import OrderStatus as ExchangeStatus


@pytest.fixture(autouse=True)
def _no_ambient_live_mode(monkeypatch):
    """Every test states its own live-mode posture; none inherits one."""
    monkeypatch.delenv("QNA_LIVE_TRADING", raising=False)


@pytest.fixture(autouse=True)
def _allow_any_role(monkeypatch):
    """Authorization is covered elsewhere; these tests are about execution."""
    monkeypatch.setattr(
        "quant_nanggroe.security.auth.require_role", lambda *a, **k: None
    )


def _exec_order(**over) -> ExecOrder:
    base = dict(
        id="order-1",
        symbol="EURUSD",
        side=ExecSide.BUY,
        order_type=ExecType.MARKET,
        quantity=0.01,
        price=1.1,
        metadata={},
    )
    base.update(over)
    return ExecOrder(**base)


class _Placed:
    def __init__(self):
        self.status = ExchangeStatus.FILLED
        self.metadata = {"broker_order_id": 42}

    def dict(self):
        return {"status": "filled", "broker_order_id": 42}


class _FakeExchangeManager:
    """Records every call that would have touched a real broker.

    ``positions`` is the book the adapter must check before it accepts an
    order as a reduction; ``raise_on_positions`` simulates an unreadable
    broker (the verification must then fail closed).
    """

    def __init__(self, positions=None, *, raise_on_positions=False):
        self.place_calls = []
        self.position_reads = 0
        self._positions = list(positions or [])
        self._raise_on_positions = raise_on_positions

    async def get_positions(self, account_name=None):
        self.position_reads += 1
        if self._raise_on_positions:
            raise RuntimeError("MT5 terminal unavailable")
        return list(self._positions)

    async def place_order(self, **kwargs):
        self.place_calls.append(kwargs)
        return _Placed()


def _position(symbol="EURUSD", side="long", quantity=1.0):
    return SimpleNamespace(symbol=symbol, side=side, quantity=quantity)


# ── /cycle must refuse before touching app state ─────────────────────


class _AppStateProbe:
    """Records app.state access; exposes a connect_all that would explode."""

    def __init__(self, em):
        self.em = em
        self.accessed = []

    def __getattr__(self, item):
        self.accessed.append(item)
        if item == "exchange_manager":
            return self.em
        raise AssertionError(
            f"/cycle accessed app.state.{item} before refusing; no "
            "ExchangeManager may be read or connected on this path"
        )


class _RequestProbe:
    def __init__(self, state):
        self.app = SimpleNamespace(state=state)


class _ConnectProbeEM:
    def __init__(self):
        self.connect_calls = 0
        self._registrations = {}

    async def connect_all(self):
        self.connect_calls += 1
        raise RuntimeError("connect_all must never be called by the 501 path")


async def test_cycle_returns_501_without_connecting():
    """/cycle is not implemented; its refusal must not connect a broker."""
    connect_probe = _ConnectProbeEM()
    state = _AppStateProbe(connect_probe)

    with pytest.raises(HTTPException) as exc:
        await trading_routes.trading_cycle(
            trading_routes.CycleRequest(), _RequestProbe(state)
        )

    assert exc.value.status_code == 501, (
        "the unimplemented cycle must be a plain 501, got "
        f"{exc.value.status_code}: {exc.value.detail!r}"
    )
    assert connect_probe.connect_calls == 0, (
        "the 501 path called connect_all() and only the lazy connect's own "
        "try/except hid it"
    )
    assert state.accessed == [], (
        f"the 501 path read app.state (accessed={state.accessed}); the refusal "
        "must not depend on any ExchangeManager"
    )


# ── adapter: the API-to-broker choke point ───────────────────────────


async def test_adapter_refuses_new_exposure_when_live_mode_is_off(monkeypatch):
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _FakeExchangeManager()
    adapter = ExchangeBrokerAdapter(em)

    with pytest.raises(LiveTradingDisabled):
        await adapter.submit_order(_exec_order())

    assert em.place_calls == [], (
        "a live-mode-off order reached ExchangeManager.place_order; the gate "
        "is not on the choke point"
    )


async def test_adapter_refuses_when_live_mode_is_unset(monkeypatch):
    monkeypatch.delenv("QNA_LIVE_TRADING", raising=False)
    em = _FakeExchangeManager()
    adapter = ExchangeBrokerAdapter(em)

    with pytest.raises(LiveTradingDisabled):
        await adapter.submit_order(_exec_order())

    assert em.place_calls == [], "unset live mode must fail closed"


async def test_adapter_allows_a_verified_close_when_live_mode_is_off(monkeypatch):
    """A verified close/reduce stays executable; the gate must not trap risk."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _FakeExchangeManager(positions=[_position("EURUSD", "long", 1.0)])
    adapter = ExchangeBrokerAdapter(em, account_name="mt5", account_login=111)

    order = await adapter.submit_order(
        _exec_order(
            side=ExecSide.SELL,
            quantity=0.5,
            metadata={"reduce_only": True},
        )
    )

    assert len(em.place_calls) == 1, (
        "a verified risk-reducing order was blocked by the live-mode gate"
    )
    assert em.place_calls[0]["risk_reducing"] is True, (
        "the adapter must pass the VERIFIED reduction, not the client flag"
    )
    assert order.status is ExecStatus.FILLED


async def test_adapter_refuses_a_claimed_close_that_is_actually_an_add(monkeypatch):
    """BUY reduce_only=true against a LONG position adds exposure: refuse."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _FakeExchangeManager(positions=[_position("EURUSD", "long", 1.0)])
    adapter = ExchangeBrokerAdapter(em, account_name="mt5", account_login=111)

    with pytest.raises(LiveTradingDisabled):
        await adapter.submit_order(
            _exec_order(
                side=ExecSide.BUY,
                quantity=0.5,
                metadata={"reduce_only": True},
            )
        )

    assert em.place_calls == [], (
        "a same-side order self-certified as reduce_only reached the broker"
    )


async def test_adapter_refuses_a_claimed_close_larger_than_the_position(monkeypatch):
    """Selling more than the position holds flips exposure: not a reduction."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _FakeExchangeManager(positions=[_position("EURUSD", "long", 1.0)])
    adapter = ExchangeBrokerAdapter(em, account_name="mt5", account_login=111)

    with pytest.raises(LiveTradingDisabled):
        await adapter.submit_order(
            _exec_order(
                side=ExecSide.SELL,
                quantity=2.0,
                metadata={"reduce_only": True},
            )
        )

    assert em.place_calls == [], "an oversized close reached the broker"


async def test_adapter_refuses_a_claimed_close_when_positions_cannot_be_read(
    monkeypatch,
):
    """Unverifiable exposure reduction fails closed."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _FakeExchangeManager(raise_on_positions=True)
    adapter = ExchangeBrokerAdapter(em, account_name="mt5", account_login=111)

    with pytest.raises(LiveTradingDisabled):
        await adapter.submit_order(
            _exec_order(
                side=ExecSide.SELL,
                quantity=0.5,
                metadata={"reduce_only": True},
            )
        )

    assert em.place_calls == [], "an unverifiable close reached the broker"


async def test_adapter_refuses_a_claimed_close_with_no_position(monkeypatch):
    """A raw client risk_reducing flag without a position proves nothing."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _FakeExchangeManager(positions=[])
    adapter = ExchangeBrokerAdapter(em, account_name="mt5", account_login=111)

    with pytest.raises(LiveTradingDisabled):
        await adapter.submit_order(
            _exec_order(
                side=ExecSide.SELL,
                quantity=0.5,
                metadata={"risk_reducing": True},
            )
        )

    assert em.place_calls == []


async def test_adapter_lets_a_new_order_through_when_live_mode_is_on(monkeypatch):
    """Negative control: the gate is an opt-in, not a permanent block."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "1")
    em = _FakeExchangeManager()
    adapter = ExchangeBrokerAdapter(em)

    await adapter.submit_order(_exec_order())

    assert len(em.place_calls) == 1, (
        "with QNA_LIVE_TRADING=1 the order still never reached the broker"
    )
    assert em.place_calls[0]["risk_reducing"] is False


# ── routes: LiveTradingDisabled is 403, never 502 ────────────────────


class _Exchange:
    def __init__(self, login=111):
        self.login = login


class _Registration:
    def __init__(self, name="mt5", login=111):
        self.name = name
        self.exchange = _Exchange(login)
        self.connected = True


class _RaisingExecutionManager:
    def __init__(self, exc):
        self._exc = exc
        self.calls = []
        self._registrations = {"mt5": _Registration()}
        self._brokers = {}

    def get_broker(self, name):
        return self._brokers.get(name)

    def add_broker(self, broker, primary=False):
        self._brokers[broker.name] = broker

    async def execute_order(self, order):
        self.calls.append(order)
        raise self._exc


class _DelegatingExecutionManager:
    """Routes to the registered bridge, swallowing refusals like the real one.

    ``ExecutionManager.execute_order`` catches a broker refusal, records it in
    the audit log, and returns ``None``; mirroring that keeps the route's
    recovery path honest.
    """

    def __init__(self, account="mt5"):
        self.account = account
        self._registrations = {account: _Registration(account)}
        self._brokers = {}
        self.calls = []
        self.audit = []

    def get_broker(self, name):
        return self._brokers.get(name)

    def add_broker(self, broker, primary=False):
        self._brokers[broker.name] = broker

    def get_audit_log(self):
        return self.audit

    async def execute_order(self, order):
        # Snapshot what the manager would read: the bridge overwrites
        # order.metadata with the broker's placement metadata on success.
        self.calls.append(
            SimpleNamespace(id=order.id, metadata=dict(order.metadata or {}))
        )
        adapter = self._brokers.get(f"exchange_account:{self.account}")
        assert adapter is not None, "ensure_account_broker did not register"
        try:
            await adapter.submit_order(order)
        except LiveTradingDisabled as exc:
            self.audit.append(
                {
                    "action": "EXECUTION_FAILED",
                    "order_id": order.id,
                    "error": str(exc),
                    "error_type": "LiveTradingDisabled",
                }
            )
            return None
        return _Placed()


class _BareRequest:
    def __init__(self):
        self.app = SimpleNamespace(state=SimpleNamespace(_services={}))


async def test_brokers_order_route_maps_live_disabled_to_403(monkeypatch):
    exc = LiveTradingDisabled("live mode off")
    em = _RaisingExecutionManager(exc)
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda _req: em)

    with pytest.raises(HTTPException) as raised:
        await brokers_routes.place_order(
            "mt5",
            {
                "symbol": "EURUSD",
                "side": "buy",
                "type": "market",
                "quantity": 0.01,
                "price": 1.1,
            },
            _BareRequest(),
        )

    assert raised.value.status_code == 403, (
        "a live-mode refusal must be 403 so the caller can tell it from a "
        f"broker fault; got {raised.value.status_code}"
    )
    assert "QNA_LIVE_TRADING" in raised.value.detail
    assert len(em.calls) == 1


async def test_brokers_route_reduce_only_without_a_position_is_403(monkeypatch):
    """End-to-end spoofing control: reduce_only alone proves nothing.

    The route must verify the claim against broker positions before building
    the order (the manager reads it to skip guards), find none, and fail the
    live-mode refusal through the route's swallow-recovery path.
    """
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    exchange = _FakeExchangeManager(positions=[])
    exchange._registrations = {"mt5": _Registration()}
    execution = _DelegatingExecutionManager()
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: exchange)
    monkeypatch.setattr(
        brokers_routes, "_get_execution_manager", lambda _req: execution
    )

    with pytest.raises(HTTPException) as raised:
        await brokers_routes.place_order(
            "mt5",
            {
                "symbol": "EURUSD",
                "side": "sell",
                "type": "market",
                "quantity": 0.01,
                "price": 1.1,
                "reduce_only": True,
            },
            _BareRequest(),
        )

    assert raised.value.status_code == 403, (
        "reduce_only with no position must not pass the live-mode gate; got "
        f"{raised.value.status_code}: {raised.value.detail!r}"
    )
    assert "QNA_LIVE_TRADING" in raised.value.detail
    assert exchange.place_calls == [], (
        "a self-certified reduce_only order reached the broker"
    )
    assert exchange.position_reads >= 1, (
        "the route never asked the broker whether the position exists"
    )
    assert execution.calls[0].metadata["reduce_only"] is False, (
        "the unverified client flag was forwarded into the guard-exempt field"
    )


async def test_brokers_route_verified_reduce_only_survives_live_mode_off(
    monkeypatch,
):
    """Positive control: a real reduction still closes while live is off."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    exchange = _FakeExchangeManager(positions=[_position("EURUSD", "long", 1.0)])
    exchange._registrations = {"mt5": _Registration()}
    execution = _DelegatingExecutionManager()
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: exchange)
    monkeypatch.setattr(
        brokers_routes, "_get_execution_manager", lambda _req: execution
    )

    result = await brokers_routes.place_order(
        "mt5",
        {
            "symbol": "EURUSD",
            "side": "sell",
            "type": "market",
            "quantity": 0.5,
            "price": 1.1,
            "reduce_only": True,
        },
        _BareRequest(),
    )

    assert result["status"] == "filled"
    assert execution.calls[0].metadata["reduce_only"] is True, (
        "a broker-verified reduction must reach the manager with the flag set"
    )
    assert len(exchange.place_calls) == 1, (
        "a verified close was blocked by the live-mode gate"
    )
    assert exchange.place_calls[0]["risk_reducing"] is True, (
        "the bridge re-verified the reduction and must mark it as such"
    )
    assert exchange.position_reads == 2, (
        "expected one route-side and one bridge-side verification"
    )


async def test_brokers_route_spoofed_reduce_only_is_not_exempt_from_guards(
    monkeypatch,
):
    """BUY reduce_only=true against a LONG position adds exposure.

    Even with live mode on, the flag must reach the manager as False, or a
    client could skip the kill switch and the position-size guards.
    """
    monkeypatch.setenv("QNA_LIVE_TRADING", "1")
    exchange = _FakeExchangeManager(positions=[_position("EURUSD", "long", 1.0)])
    exchange._registrations = {"mt5": _Registration()}
    execution = _DelegatingExecutionManager()
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: exchange)
    monkeypatch.setattr(
        brokers_routes, "_get_execution_manager", lambda _req: execution
    )

    await brokers_routes.place_order(
        "mt5",
        {
            "symbol": "EURUSD",
            "side": "buy",
            "type": "market",
            "quantity": 0.5,
            "price": 1.1,
            "reduce_only": True,
        },
        _BareRequest(),
    )

    assert execution.calls[0].metadata["reduce_only"] is False, (
        "a same-side order self-certified as reduce_only reached the manager "
        "with the guard-exempt flag set"
    )
    assert len(exchange.place_calls) == 1
    assert exchange.place_calls[0]["risk_reducing"] is False


async def test_trading_order_route_maps_live_disabled_to_403(monkeypatch):
    exc = LiveTradingDisabled("live mode off")

    class _EM:
        async def execute_order(self, order):
            raise exc

    monkeypatch.setattr(trading_routes, "_get_execution_manager", lambda _req: _EM())

    with pytest.raises(HTTPException) as raised:
        await trading_routes.place_order(
            OrderRequest(
                symbol="EURUSD",
                direction="BUY",
                quantity=0.01,
                order_type="MARKET",
                price=1.1,
            ),
            _BareRequest(),
        )

    assert raised.value.status_code == 403, (
        "the trading route turned a live-mode refusal into "
        f"{raised.value.status_code}; it must be 403, not 502"
    )
    assert "QNA_LIVE_TRADING" in raised.value.detail


async def test_trading_route_recovers_a_swallowed_live_refusal(monkeypatch):
    """ExecutionManager swallows submit_order exceptions into None + audit.

    Without reading the audit entry back, the route reported a generic
    "no fill produced" and the deployment-mode fact disappeared.
    """

    class _SwallowingEM:
        def __init__(self):
            self.order_ids = []

        async def execute_order(self, order):
            self.order_ids.append(order.id)
            return None

        def get_audit_log(self):
            return [
                {
                    "action": "EXECUTION_FAILED",
                    "order_id": self.order_ids[-1],
                    "error": "live trading disabled",
                    "error_type": "LiveTradingDisabled",
                }
            ]

    monkeypatch.setattr(
        trading_routes, "_get_execution_manager", lambda _req: _SwallowingEM()
    )

    with pytest.raises(HTTPException) as raised:
        await trading_routes.place_order(
            OrderRequest(
                symbol="EURUSD",
                direction="BUY",
                quantity=0.01,
                order_type="MARKET",
                price=1.1,
            ),
            _BareRequest(),
        )

    assert raised.value.status_code == 403
    assert "QNA_LIVE_TRADING" in raised.value.detail


def test_find_live_trading_refusal_ignores_other_failures():
    class _EM:
        def get_audit_log(self):
            return [
                {"order_id": "x", "error_type": "TradingPermissionDenied"},
                {"order_id": "y", "error_type": "LiveTradingDisabled"},
            ]

    assert find_live_trading_refusal(_EM(), "x") is None
    assert find_live_trading_refusal(_EM(), "y") is not None


# ── modify route: risk-increasing edits gated, risk-reducing allowed ──


class _ModifyExchange:
    def __init__(self):
        self.login = 111
        self.modify_calls = []

    async def modify_position(self, ticket, stop_loss=None, take_profit=None):
        self.modify_calls.append((ticket, stop_loss, take_profit))
        return {"success": True, "ticket": ticket}


class _ModifyEM:
    def __init__(self, position):
        self._position = position
        self._registrations = {"mt5": SimpleNamespace(exchange=_ModifyExchange())}

    async def get_positions(self, name):
        return [self._position]


def _long_position(stop_loss=1.1000):
    return SimpleNamespace(
        symbol="EURUSD", side="long", stop_loss=stop_loss, ticket=7
    )


async def test_modify_refuses_a_widened_stop_when_live_mode_is_off(monkeypatch):
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _ModifyEM(_long_position(stop_loss=1.1000))
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: em)

    def _must_not_be_queried(_req):
        raise AssertionError(
            "the live-mode gate must refuse before any RiskManager is queried"
        )

    monkeypatch.setattr(brokers_routes, "_get_execution_manager", _must_not_be_queried)

    with pytest.raises(HTTPException) as raised:
        await brokers_routes.modify_position(
            "mt5", {"ticket": 7, "stop_loss": 1.0500}, _BareRequest()
        )

    assert raised.value.status_code == 403
    assert "QNA_LIVE_TRADING" in raised.value.detail
    assert em._registrations["mt5"].exchange.modify_calls == [], (
        "a risk-increasing stop change reached the broker with live mode off"
    )


async def test_modify_allows_a_tightened_stop_when_live_mode_is_off(monkeypatch):
    """Tightening a stop reduces risk; it must never be gated."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _ModifyEM(_long_position(stop_loss=1.1000))
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: em)

    result = await brokers_routes.modify_position(
        "mt5", {"ticket": 7, "stop_loss": 1.1500}, _BareRequest()
    )

    assert result["success"] is True
    assert em._registrations["mt5"].exchange.modify_calls == [(7, 1.1500, None)]


async def test_modify_allows_a_take_profit_only_edit_when_live_mode_is_off(
    monkeypatch,
):
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    em = _ModifyEM(_long_position(stop_loss=1.1000))
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: em)

    result = await brokers_routes.modify_position(
        "mt5", {"ticket": 7, "take_profit": 1.2000}, _BareRequest()
    )

    assert result["success"] is True
    assert em._registrations["mt5"].exchange.modify_calls == [(7, None, 1.2000)]


# ── close is never gated by live mode ────────────────────────────────


async def test_close_position_still_reaches_the_broker_when_live_mode_is_off(
    monkeypatch,
):
    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    exchange = _ModifyExchange()

    async def _close(ticket, volume=None):
        exchange.modify_calls.append(("close", ticket, volume))
        return {"success": True, "ticket": ticket}

    exchange.close_position = _close
    em = SimpleNamespace(_registrations={"mt5": SimpleNamespace(exchange=exchange)})
    monkeypatch.setattr(brokers_routes, "_get_em", lambda _req: em)

    result = await brokers_routes.close_position("mt5", 7, None, _BareRequest())

    assert result["success"] is True
    assert exchange.modify_calls == [("close", 7, None)]


# ── /api/orders: risk_reducing is verified, never trusted ────────────


class _GatewayBroker:
    """Broker fake with the two surfaces the proxy reads."""

    def __init__(self, positions=None, *, raise_on_positions=False):
        # Truthy so the route's "exposes order_send" probe selects it.
        self.order_send = lambda *a, **k: {"retcode": 10009, "order": 42}
        self._positions = list(positions or [])
        self._raise_on_positions = raise_on_positions
        self.position_reads = 0

    async def get_positions(self):
        self.position_reads += 1
        if self._raise_on_positions:
            raise RuntimeError("MT5 terminal unavailable")
        return list(self._positions)


class _GatewayExecutionManager:
    def __init__(self, broker):
        self._brokers = {"mt5": broker}


def _gateway_position(symbol="EURUSD", quantity=1.0, side=None):
    # Signed convention: positive long, negative short. ``side`` models the
    # other shape (types.Position: positive quantity plus explicit direction).
    position = SimpleNamespace(symbol=symbol, quantity=quantity)
    if side is not None:
        position.side = side
    return position


async def _run_gateway_order(monkeypatch, broker, *, side="SELL", quantity=0.5):
    from quant_nanggroe.api.routes import orders as orders_routes

    captured = {}

    def _capture(_broker, _request, **kwargs):
        captured.update(kwargs)
        return {"retcode": 10009, "order": 42}

    monkeypatch.setattr(orders_routes, "send_order_request", _capture)
    monkeypatch.setattr(
        "quant_nanggroe.services.get_execution_manager",
        lambda _app: _GatewayExecutionManager(broker),
    )
    await orders_routes.place_order(
        orders_routes.PlaceOrderRequest(
            symbol="EURUSD",
            side=side,
            quantity=quantity,
            risk_reducing=True,
        ),
        _BareRequest(),
    )
    return captured


async def test_orders_route_reduce_claim_without_a_position_is_not_forwarded(
    monkeypatch,
):
    broker = _GatewayBroker(positions=[])

    captured = await _run_gateway_order(monkeypatch, broker)

    assert captured["risk_reducing"] is False, (
        "a client-asserted risk_reducing=True reached the gateway without a "
        "position to reduce; that bypasses the kill switch and size gates"
    )
    assert broker.position_reads >= 1


async def test_orders_route_verified_close_keeps_reduce_exemption(monkeypatch):
    broker = _GatewayBroker(positions=[])
    # Plain list (synchronous get_positions) must work too: the helper accepts
    # either a coroutine or an already-materialized list.
    broker.get_positions = lambda: [_gateway_position("EURUSD.vx", 1.0)]

    captured = await _run_gateway_order(monkeypatch, broker, side="SELL", quantity=0.5)

    assert captured["risk_reducing"] is True, (
        "a real reduction lost its exemption and would be stopped by the "
        "kill switch it does not need"
    )


async def test_orders_route_same_side_claim_is_not_forwarded(monkeypatch):
    broker = _GatewayBroker(positions=[_gateway_position("EURUSD", 1.0)])

    captured = await _run_gateway_order(monkeypatch, broker, side="BUY", quantity=0.5)

    assert captured["risk_reducing"] is False, (
        "a BUY self-certified as reducing a LONG position reached the gateway "
        "with the guard exemption"
    )


async def test_orders_route_oversized_claim_is_not_forwarded(monkeypatch):
    broker = _GatewayBroker(positions=[_gateway_position("EURUSD", 1.0)])

    captured = await _run_gateway_order(monkeypatch, broker, side="SELL", quantity=1.5)

    assert captured["risk_reducing"] is False, (
        "a close larger than the position flips exposure but kept the exemption"
    )


async def test_orders_route_unreadable_positions_are_not_forwarded(monkeypatch):
    broker = _GatewayBroker(raise_on_positions=True)

    captured = await _run_gateway_order(monkeypatch, broker)

    assert captured["risk_reducing"] is False, (
        "an unverifiable reduction claim was forwarded; it must fail closed"
    )


async def test_orders_route_side_aware_short_position_allows_buy(monkeypatch):
    """A types.Position SHORT has positive quantity; BUY must still reduce."""
    broker = _GatewayBroker(
        positions=[_gateway_position("EURUSD", 1.0, side="short")]
    )

    captured = await _run_gateway_order(monkeypatch, broker, side="BUY", quantity=0.5)

    assert captured["risk_reducing"] is True, (
        "a side-aware SHORT position was read from its positive quantity and "
        "the genuine reduction lost its exemption"
    )


async def test_orders_route_side_aware_short_position_rejects_sell(monkeypatch):
    """SELL against a side-aware SHORT adds exposure; no exemption."""
    broker = _GatewayBroker(
        positions=[_gateway_position("EURUSD", 1.0, side="short")]
    )

    captured = await _run_gateway_order(monkeypatch, broker, side="SELL", quantity=0.5)

    assert captured["risk_reducing"] is False, (
        "a SELL self-certified as reducing a SHORT position kept the exemption"
    )


# ── /api/orders: the response reports the broker's real outcome ────────


def test_order_outcome_reports_a_fill_and_its_ticket():
    from quant_nanggroe.api.routes import orders as orders_routes

    body = orders_routes.PlaceOrderRequest(symbol="EURUSD", side="BUY", quantity=0.5)
    response = orders_routes._outcome_response(
        {"retcode": 10009, "order": 12345, "price": 1.1012, "volume": 0.5},
        body,
    )

    assert response.status == "FILLED"
    assert response.order_id == "12345"
    assert response.price == 1.1012


def test_order_outcome_keeps_a_partial_fill_distinct():
    from quant_nanggroe.api.routes import orders as orders_routes

    body = orders_routes.PlaceOrderRequest(symbol="EURUSD", side="BUY", quantity=1.0)
    response = orders_routes._outcome_response(
        {"retcode": 10010, "order": 7, "price": 1.10, "volume": 0.4}, body
    )

    assert response.status == "PARTIALLY_FILLED"
    assert response.quantity == 0.4


@pytest.mark.parametrize(
    "result",
    [
        {"retcode": 10018},          # market closed
        {"retcode": 10017},          # trade disabled
        {"retcode": 10006},          # broker rejection
        {},                          # no retcode at all
        None,                        # gateway returned nothing
    ],
)
def test_order_outcome_refuses_anything_that_is_not_a_fill(result):
    from quant_nanggroe.api.routes import orders as orders_routes

    body = orders_routes.PlaceOrderRequest(symbol="EURUSD", side="BUY", quantity=0.5)
    with pytest.raises(orders_routes.GatewayOutcomeRefused):
        orders_routes._outcome_response(result, body)


def test_builder_cannot_be_talked_into_live_wiring(monkeypatch):
    """`allow_live=True` is a request, not authority.

    The colony execution worker called the builder with an explicit True and
    therefore wired live MT5 while QNA_LIVE_TRADING was 0, bypassing every
    route-level gate. The builder must refuse before it imports MT5 or touches
    a terminal.
    """
    from quant_nanggroe.engine.execution import builder

    monkeypatch.setenv("QNA_LIVE_TRADING", "0")
    monkeypatch.delenv("QNA_MT5_LIVE", raising=False)
    monkeypatch.setattr(builder, "_em_singleton", None)

    with pytest.raises(RuntimeError, match="cannot override"):
        builder.build_execution_manager(allow_live=True)
