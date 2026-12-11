"""QNA-EXEC-001/002: account-bound routing and price-before-guards.

Two audited failures:
  1. A named account order reached whatever broker ``_route_order`` picked by
     symbol, and the /api/brokers/{name}/order bridge carried no login.
  2. MARKET orders reached MaxPositionGuard with ``price=None``; the guard
     reads that as zero notional and passes every notional limit.

These are regression tests for the fixed behaviour, including negative
controls that prove an unidentified account and an unquoted market order are
refused rather than routed or measured at zero.
"""
from __future__ import annotations

import asyncio
import types

import pytest

from quant_nanggroe.api.routes.trading import ensure_account_broker
from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.execution.manager import ExecutionManager
from quant_nanggroe.engine.risk.kill_switch import KillSwitch

ACCOUNT_B = 372044706


class _Exchange:
    def __init__(self, login):
        self.login = login


class _Registration:
    def __init__(self, name, login, connected=True):
        self.name = name
        self.exchange = _Exchange(login)
        self.connected = connected


class _ExchangeManager:
    def __init__(self, registrations):
        self._registrations = registrations


class _Broker:
    def __init__(self, price=1.2345, quote_error=None):
        self.name = "mt5-demo"
        self.login = 0
        self.is_connected = True
        self.price = price
        self.quote_error = quote_error
        self.submitted = []

    def get_current_price(self, symbol, side="buy"):
        if self.quote_error:
            raise self.quote_error
        return self.price

    async def get_positions(self, symbol=None):
        return []

    async def get_account(self):
        return types.SimpleNamespace(
            balance=10_000.0, equity=10_000.0,
            margin_available=10_000.0, buying_power=10_000.0,
        )

    def get_contract_size(self, symbol):
        return 100_000.0

    async def submit_order(self, order):
        self.submitted.append(order.id)
        from quant_nanggroe.engine.execution.base import OrderStatus
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    def __init__(self):
        self.state = types.SimpleNamespace(
            peak_equity=10_000.0, current_equity=10_000.0,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, positions, portfolio_value):
        return {"allowed": True, "reason": ""}


def _manager(broker):
    em = ExecutionManager()
    em._record_audit = lambda entry: None
    em.set_kill_switch(KillSwitch())
    em.set_risk_manager(_Risk())
    em.add_broker(broker, primary=True)
    return em


def _order(price=None, account_login=0, order_id="px-before-guards"):
    return Order(
        id=order_id,
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=price,
        account_login=account_login,
    )


def test_market_quote_is_resolved_before_the_guard_pipeline(monkeypatch):
    broker = _Broker(price=1.2345)
    em = _manager(broker)
    seen = []

    def _guards(order, **kwargs):
        seen.append(order.price)
        return types.SimpleNamespace(allowed=True, guard_name="none", reason="")

    em._run_guards = _guards

    fill = asyncio.run(em.execute_order(_order(price=None)))

    assert fill is not None
    assert seen == [1.2345], (
        "the guard measured the order before the broker quote was applied; "
        "MaxPositionGuard would have read None as zero notional"
    )
    assert broker.submitted, "the order never reached the broker"


def test_an_unquoted_market_order_is_refused_before_any_guard(monkeypatch):
    broker = _Broker(quote_error=RuntimeError("no tick"))
    em = _manager(broker)
    seen = []
    em._run_guards = lambda order, **kwargs: seen.append(order.price) or types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )

    fill = asyncio.run(em.execute_order(_order(price=None)))

    assert fill is None
    assert seen == [], "an unquoted order reached the guard pipeline"
    assert broker.submitted == []


def test_named_account_routes_to_its_own_bridge_and_nowhere_else():
    em = ExecutionManager()
    exchanges = _ExchangeManager({
        "account-b": _Registration("account-b", ACCOUNT_B),
        "account-a": _Registration("account-a", 214157),
    })
    ensure_account_broker(em, exchanges, "account-b", ACCOUNT_B)

    assert em._route_order(_order(account_login=ACCOUNT_B)) == "exchange_account:account-b"


def test_unknown_account_is_refused_not_failed_over():
    em = ExecutionManager()
    exchanges = _ExchangeManager({
        "account-a": _Registration("account-a", 214157),
    })
    ensure_account_broker(em, exchanges, "account-a", 214157)

    with pytest.raises(RuntimeError, match="No connected broker for account"):
        em._route_order(_order(account_login=ACCOUNT_B))
    assert set(em._brokers) == {"exchange_account:account-a"}


def test_named_account_without_its_own_risk_manager_is_refused():
    """NEGATIVE CONTROL: never fall back to the default account's risk book."""
    broker = _Broker()
    em = _manager(broker)
    # The bridge exists for B, but no scoped RiskManager was registered.
    em.add_broker(
        type(
            "_AccountBroker",
            (),
            {
                "name": "exchange_account:account-b",
                "login": ACCOUNT_B,
                "is_connected": True,
                "submitted": [],
            },
        )()
    )

    assert asyncio.run(em.execute_order(_order(account_login=ACCOUNT_B))) is None
    assert broker.submitted == [], "an unscoped account order reached a broker"


class _PlacingExchange:
    def __init__(self, name, fail=None):
        self.name = name
        self.fail = fail
        self.calls = []

    async def place_order(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise self.fail
        return types.SimpleNamespace(id="ok", status="filled")


def test_exchange_manager_sends_an_account_bound_order_only_to_that_account():
    from quant_nanggroe.exchange.manager import ExchangeManager
    from quant_nanggroe.types.orders import OrderSide as S
    from quant_nanggroe.types.orders import OrderType as T

    mgr = ExchangeManager()
    primary = _PlacingExchange("primary")
    target = _PlacingExchange("account-b")
    mgr.register("primary", primary, role="primary")
    mgr.register("account-b", target, role="failover")
    mgr._registrations["account-b"].connected = True

    asyncio.run(mgr.place_order(
        "EURUSD", S.BUY, T.MARKET, 0.01, account_name="account-b"
    ))

    assert len(target.calls) == 1
    assert primary.calls == [], "an account-bound order failed over to primary"


def test_exchange_manager_does_not_fail_over_an_account_bound_rejection():
    from quant_nanggroe.exchange.base import ExchangeError
    from quant_nanggroe.exchange.manager import ExchangeManager
    from quant_nanggroe.types.orders import OrderSide as S
    from quant_nanggroe.types.orders import OrderType as T

    mgr = ExchangeManager()
    primary = _PlacingExchange("primary")
    target = _PlacingExchange("account-b", fail=ExchangeError("denied"))
    mgr.register("primary", primary, role="primary")
    mgr.register("account-b", target, role="failover")
    mgr._registrations["account-b"].connected = True

    with pytest.raises(ExchangeError, match="denied"):
        asyncio.run(mgr.place_order(
            "EURUSD", S.BUY, T.MARKET, 0.01, account_name="account-b"
        ))

    assert primary.calls == [], "a rejected account order was rerouted to another book"
