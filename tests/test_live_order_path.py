"""The live MT5 order path used to reject every order before `order_send`.

Chain, verified by reading before the fix:

    engine/execution/base.Order          has `metadata` (base.py:81)
      -> engine/execution/brokers/mt5_adapter.py:137
           built ConnOrder WITHOUT metadata  -> strategy + reduce_only dropped
      -> connectors/mt5_broker.py:251
           enforce_trading_permission(order.strategy or strat)
           `order.strategy` -> AttributeError (broker_base.Order has no such field)
      -> mt5_adapter.py:187 bare `except Exception`
           -> OrderStatus.REJECTED, error_code="EXCEPTION"

Net effect: no live order could ever reach the broker. The prior gate test
only asserted the *string* "enforce_trading_permission" appeared in the file,
so CI stayed green while every order was rejected.

The empty permission map must still deny every OPEN. These tests pin both
halves: the plumbing is correct, and the gate is still shut.
"""

from __future__ import annotations

import asyncio

import pytest

from quant_nanggroe.connectors.broker_base import Order as ConnOrder
from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderStatus, OrderType
from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker
from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermissionDenied,
    enforce_trading_permission,
    trading_permission,
)


@pytest.fixture(autouse=True)
def _tradable_fake_account(monkeypatch):
    """This module measures the edge gate, not account admission."""
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "1")
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_SERVERS", raising=False)


def _engine_order(**metadata) -> Order:
    return Order(
        id="test-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        metadata=dict(metadata),
    )


# ── the connector order carries strategy attribution ────────────────


def test_connector_order_exposes_strategy_from_metadata():
    assert ConnOrder("EURUSD", "buy", 0.01, "market",
                     metadata={"strategy": "aroon"}).strategy == "aroon"
    assert ConnOrder("EURUSD", "buy", 0.01, "market",
                     metadata={"strategy_name": "ensemble"}).strategy == "ensemble"


def test_connector_order_strategy_is_none_when_unattributed():
    """A genuinely unattributed order must report None, not invent an id."""
    assert ConnOrder("EURUSD", "buy", 0.01, "market").strategy is None
    assert ConnOrder("EURUSD", "buy", 0.01, "market", metadata={}).strategy is None


def test_connector_order_strategy_reads_the_field_that_used_to_not_exist():
    """Regression: `order.strategy` raised AttributeError, which the adapter
    swallowed as a silent REJECT. It must always resolve now."""
    for meta in ({}, {"strategy": "x"}, {"reduce_only": True}, {"junk": 1}):
        order = ConnOrder("EURUSD", "buy", 0.01, "market", metadata=meta)
        assert order.strategy is None or isinstance(order.strategy, str)


# ── the adapter forwards metadata into the connector ─────────────────


def test_adapter_forwards_metadata_into_the_connector_order():
    """Before the fix the strategy and reduce_only flags were dropped here,
    which is what made the downstream gate unreachable/incorrect."""
    captured = {}

    class _FakeMT5:
        def place_order(self, order):
            captured["order"] = order
            raise RuntimeError("stop here: we only care about the conversion")

    broker = MT5ExecutionBroker(_FakeMT5())
    asyncio.run(broker.submit_order(_engine_order(strategy="aroon", reduce_only=True)))

    conn = captured.get("order")
    assert conn is not None, "place_order was never reached"
    assert conn.metadata["strategy"] == "aroon"
    assert conn.metadata["reduce_only"] is True
    assert conn.strategy == "aroon"


def test_adapter_conversion_survives_an_order_with_no_metadata():
    """Must not raise on the way to a clean rejection."""
    captured = {}

    class _FakeMT5:
        def place_order(self, order):
            captured["order"] = order
            raise RuntimeError("stop here")

    broker = MT5ExecutionBroker(_FakeMT5())
    order = Order(
        id="t2", symbol="EURUSD", side=OrderSide.BUY,
        order_type=OrderType.MARKET, quantity=0.01,
    )
    result = asyncio.run(broker.submit_order(order))
    assert captured.get("order") is not None
    assert result.status is OrderStatus.REJECTED  # honest local rejection


# ── the gate is still shut for new risk ─────────────────────────────


def test_opening_a_position_is_still_denied_with_the_empty_map():
    """The safety property this whole fix must not break."""
    assert not trading_permission("aroon").allowed
    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission("aroon")


def test_an_unattributed_open_is_denied_not_defaulted():
    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission(None)


def test_a_closing_order_is_never_blocked_by_the_edge_gate():
    """risk_reducing bypasses the edge gate by design (trading_permission.py:162-165):
    refusing to exit would trap the system in open, losing positions."""
    perm = enforce_trading_permission("aroon", risk_reducing=True)
    assert perm.allowed
    assert perm.reason == "RISK_REDUCING_PERMITTED"


# ── exchange/mt5_broker.place_order gates on the wrong argument ─────


class _FakeTick:
    ask = 1.08750
    bid = 1.08700


def _fake_mt5():
    """Enough of the MetaTrader5 surface for place_order to reach the gate."""
    from unittest.mock import MagicMock

    mt5 = MagicMock()
    mt5.symbol_info_tick.return_value = _FakeTick()
    mt5.TRADE_ACTION_DEAL = 1
    mt5.ORDER_TYPE_BUY = 0
    mt5.ORDER_FILLING_IOC = 1
    mt5.ORDER_TIME_GTC = 0
    mt5.account_info.return_value.balance = 10_000.0
    return mt5


class _GateReached(Exception):
    """Raised by the stand-in gate so 'did we reach the gate, and with what'
    is decided by the exception rather than by whatever the broker mock does next."""

    def __init__(self, strategy, risk_reducing):
        super().__init__(f"gate reached with strategy={strategy!r} "
                         f"risk_reducing={risk_reducing}")
        self.strategy = strategy
        self.risk_reducing = risk_reducing


def _fake_gate(monkeypatch, mod=None):
    """Intercept the edge gate through the sanctioned gateway.

    place_order now delegates kill switch, edge and size gates to
    ``send_order_request``. The kill switch and size gate are replaced with
    permissive stand-ins so these tests observe only what reaches the edge
    gate; the real switch file is never read.
    """
    from quant_nanggroe.engine.execution import order_gateway as gw
    from quant_nanggroe.engine.risk import trading_permission as tp

    class _OpenSwitch:
        def can_trade(self):
            return True

        def can_hold_positions(self):
            return True

    monkeypatch.setattr(gw, "_resolve_kill_switch", lambda ks=None: _OpenSwitch())
    monkeypatch.setattr(gw, "_gate_size", lambda *a, **k: None)
    # The admission ledger has its own cases in test_order_send_routing.py;
    # here it would refuse 'aroon' (still a CANDIDATE) before the edge gate
    # this test is observing.
    monkeypatch.setattr(gw, "_gate_admission", lambda *a, **k: None)

    def _record(strategy, *, risk_reducing=False, account_type=None, symbol=None):
        raise _GateReached(strategy, risk_reducing)

    monkeypatch.setattr(tp, "enforce_trading_permission", _record)


def _place_order(**kwargs):
    """Drive exchange/mt5_broker.place_order up to the edge gate."""
    from quant_nanggroe.exchange import mt5_broker as mod
    from quant_nanggroe.exchange.base import ExchangeState
    from quant_nanggroe.types.orders import OrderSide as S
    from quant_nanggroe.types.orders import OrderType as T

    broker = mod.MT5Broker.__new__(mod.MT5Broker)
    broker._mt5 = _fake_mt5()
    broker._state = ExchangeState.CONNECTED
    return mod, asyncio.run(broker.place_order(
        symbol="EURUSD", side=S.BUY, order_type=T.MARKET, quantity=0.01, **kwargs
    ))


def _gate_arg(**kwargs):
    """Return (strategy, risk_reducing) as the edge gate actually received them.

    place_order wraps every failure in OrderError, so the sentinel is read off
    the __cause__ chain rather than the raised type.
    """
    from quant_nanggroe.exchange.base import OrderError

    with pytest.raises((OrderError, _GateReached)) as exc:
        _place_order(**kwargs)
    seen = exc.value
    while seen is not None and not isinstance(seen, _GateReached):
        seen = seen.__cause__
    assert isinstance(seen, _GateReached), (
        f"edge gate was never reached; place_order failed earlier with "
        f"{type(exc.value).__name__}: {exc.value}"
    )
    return seen.strategy, seen.risk_reducing


def test_place_order_gates_on_strategy_name_not_the_free_text_comment(monkeypatch):
    """`notes` is the broker comment field. It was being passed to the strategy
    gate, so the gate was asked to validate a sentence instead of a strategy id.
    The gate must receive the strategy id."""
    from quant_nanggroe.exchange import mt5_broker as mod

    _fake_gate(monkeypatch, mod)

    strategy, _ = _gate_arg(strategy_name="aroon", notes="HFv3 buy")
    assert strategy == "aroon", (
        f"gate received {strategy!r} - expected the strategy id, not the "
        "order comment"
    )


def test_place_order_does_not_invent_a_strategy_from_a_comment(monkeypatch):
    """With no strategy supplied the gate must see None. A free-text comment
    must never be laundered into a strategy name."""
    from quant_nanggroe.exchange import mt5_broker as mod

    _fake_gate(monkeypatch, mod)

    strategy, _ = _gate_arg(notes="HFv3 buy")
    assert strategy is None, (
        f"a comment was promoted to a strategy id: {strategy!r}"
    )
