"""MT5 retcode classification: 10017 must be a distinct, non-retryable class.

Measured in `paper_state/execution_audit.jsonl`, all 733 retcode-bearing rows
carry the message shape of `connectors/mt5_broker.py::place_order`, and 36 of
them are retcode 10017 "Trade disabled". Before this module existed, 10017 was
unclassified: it was not in the connector's transient-retry set, so it broke
out of the loop on the first attempt and was raised as a bare
`RuntimeError("...retcode=10017...")` — indistinguishable, to any caller, from
a market closure that was worth retrying.

These tests pin the observable behaviour, not the implementation:

* 10017 classifies as TRADE_DISABLED, never MARKET_CLOSED;
* a 10017 order hits `order_send` exactly ONCE (no retry), while a 10018
  order hits it twice — the two policies are genuinely different;
* the operator message names the causes and leaks no credential/login/account/
  server/broker string;
* the refusal propagates to the caller as a classified exception;
* unknown codes fall back safely and are never reported as 10017.
"""
from __future__ import annotations

import re
import types

import pytest

from quant_nanggroe.engine.execution.brokers.retcodes import (
    MT5TradeRefused,
    TradeErrorClass,
    classify_retcode,
)


# ── fakes: a minimal stand-in for the MetaTrader5 module ──────────────────
class _Res:
    """Stand-in for an MT5 `MqlTradeResult`."""

    def __init__(self, retcode: int, retcode_name: str, comment: str = "", order: int = 0):
        self.retcode = retcode
        self.retcode_name = retcode_name
        self.comment = comment
        self.order = order


class _FakeMT5:
    """Records every order_send so a test can assert the exact call count."""

    TRADE_RETCODE_DONE = 10009
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2


    def __init__(self, results):
        self._results = list(results)
        self.calls: list[dict] = []
        self._account = types.SimpleNamespace(
            login=1234, server="Test-Demo", trade_mode=0,
            balance=10000.0, equity=10000.0, margin_free=10000.0,
        )

    def account_info(self):
        return self._account

    def symbol_select(self, symbol, add=True):
        return True

    def symbol_info(self, symbol):
        return types.SimpleNamespace(
            volume_min=0.01, volume_max=100.0, volume_step=0.01,
            volume_limit=0.0, digits=5, point=0.00001, filling_mode=1,
        )

    def symbol_info_tick(self, symbol):
        return types.SimpleNamespace(ask=1.5, bid=1.4)

    def order_send(self, req):
        self.calls.append(dict(req))
        if self._results:
            return self._results.pop(0)
        # Past the scripted results, keep answering the hard denial so a test
        # that under-scripts still sees a refusal rather than a fake success.
        return _Res(10017, "TRADE_RETCODE_TRADE_DISABLED", "Trade disabled")


def _broker(mt5, monkeypatch):
    """Build a connected MT5Broker around a fake terminal.

    The account-policy gate (an env-driven login allow-list) and the edge gate
    both sit ahead of `order_send` and are unrelated to retcode handling; each
    has its own coverage. This suite is about what the broker does with a
    refusal it actually received.
    """
    from quant_nanggroe.connectors import mt5_broker as mod
    from quant_nanggroe.engine.execution import account_policy

    monkeypatch.setattr(
        account_policy,
        "evaluate_account",
        # The third parameter is the MT5 account type, read from the live
        # session by the broker. This stub asserts the policy PASSES so the
        # retcode handling under test stays reachable; it accepts the new
        # argument and ignores it, which preserves that intent exactly.
        lambda login, server="", account_type=None: types.SimpleNamespace(
            may_trade=True, reason="test",
        ),
        raising=False,
    )
    # `place_order` imports the edge gate lazily from this module, so patching
    # the source (not the connector's namespace) is what actually takes effect.
    from quant_nanggroe.engine.risk import trading_permission

    monkeypatch.setattr(trading_permission, "enforce_trading_permission", lambda *a, **k: None)

    # The size gate resolves the sanctioned ExecutionManager's per-account
    # RiskManager. That wiring has its own coverage; here it only needs to
    # approve the probe size so retcode handling stays reachable.
    from quant_nanggroe.engine.execution import builder as builder_mod

    class _RiskManager:
        def check_trade(self, **_kwargs):
            return {"verdict": "APPROVED"}

    class _ExecutionManager:
        def get_risk_manager_for(self, _login):
            return _RiskManager()

    monkeypatch.setattr(
        builder_mod, "get_execution_manager_if_built", lambda: _ExecutionManager()
    )

    b = mod.MT5Broker(login=1234, server="Test-Demo")
    b._mt5 = mt5
    b.connected = True
    return b


def _conn_order():
    from quant_nanggroe.connectors.broker_base import Order

    return Order(symbol="EURUSD", side="buy", quantity=0.01, order_type="market")


# ── classification ────────────────────────────────────────────────────────
def test_10017_classifies_as_trade_disabled():
    v = classify_retcode(10017, "TRADE_RETCODE_TRADE_DISABLED")
    assert v.error_class is TradeErrorClass.TRADE_DISABLED
    assert v.error_class is not TradeErrorClass.MARKET_CLOSED


def test_10017_classifies_by_number_without_a_name():
    """Some builds hand back a result with no retcode_name; the number stands alone."""
    v = classify_retcode(10017, None)
    assert v.error_class is TradeErrorClass.TRADE_DISABLED


def test_10018_classifies_as_market_closed():
    v = classify_retcode(10018, "TRADE_RETCODE_MARKET_CLOSED")
    assert v.error_class is TradeErrorClass.MARKET_CLOSED
    assert v.error_class is not TradeErrorClass.TRADE_DISABLED


def test_the_two_codes_are_different_classes():
    assert classify_retcode(10017, None).error_class != classify_retcode(10018, None).error_class


# ── retry policy: the observable difference ───────────────────────────────
def test_trade_disabled_is_not_retryable():
    assert classify_retcode(10017, "TRADE_RETCODE_TRADE_DISABLED").retryable is False


def test_market_closed_is_retryable():
    assert classify_retcode(10018, "TRADE_RETCODE_MARKET_CLOSED").retryable is True


def test_a_10017_order_is_sent_to_the_broker_exactly_once(monkeypatch):
    """The whole point: a hard denial must not be resubmitted."""
    mt5 = _FakeMT5([_Res(10017, "TRADE_RETCODE_TRADE_DISABLED", "Trade disabled")])
    b = _broker(mt5, monkeypatch)

    with pytest.raises(MT5TradeRefused):
        b.place_order(_conn_order())

    assert len(mt5.calls) == 1, f"10017 was sent {len(mt5.calls)} times; it must be sent once"


def test_a_10018_order_is_retried(monkeypatch):
    """Market closed is a timing condition, so the same order is resubmitted."""
    mt5 = _FakeMT5([
        _Res(10018, "TRADE_RETCODE_MARKET_CLOSED", "Market closed"),
        _Res(10009, "TRADE_RETCODE_DONE", order=555),
    ])
    b = _broker(mt5, monkeypatch)

    order_id = b.place_order(_conn_order())

    assert len(mt5.calls) == 2, "a market closure must be retried, not given up on"
    assert order_id == "555"


def test_a_repeated_10018_eventually_gives_up_rather_than_looping(monkeypatch):
    """Bounded: the retry budget is finite and the refusal still classifies."""
    mt5 = _FakeMT5([
        _Res(10018, "TRADE_RETCODE_MARKET_CLOSED"),
        _Res(10018, "TRADE_RETCODE_MARKET_CLOSED"),
    ])
    b = _broker(mt5, monkeypatch)

    with pytest.raises(MT5TradeRefused) as ei:
        b.place_order(_conn_order())

    assert len(mt5.calls) == 2, "retries must stay bounded"
    assert ei.value.error_class is TradeErrorClass.MARKET_CLOSED


def test_a_transient_fault_is_retried_then_can_succeed(monkeypatch):
    mt5 = _FakeMT5([
        _Res(10004, "TRADE_RETCODE_REQUOTE"),
        _Res(10009, "TRADE_RETCODE_DONE", order=777),
    ])
    b = _broker(mt5, monkeypatch)

    assert b.place_order(_conn_order()) == "777"
    assert len(mt5.calls) == 2


# ── propagation ───────────────────────────────────────────────────────────
def test_10017_propagates_as_a_classified_exception(monkeypatch):
    """Not downgraded to a generic error, and not logged-and-dropped."""
    mt5 = _FakeMT5([_Res(10017, "TRADE_RETCODE_TRADE_DISABLED", "Trade disabled")])
    b = _broker(mt5, monkeypatch)

    with pytest.raises(MT5TradeRefused) as ei:
        b.place_order(_conn_order())

    exc = ei.value
    assert exc.error_class is TradeErrorClass.TRADE_DISABLED
    assert exc.retcode == 10017
    assert exc.retcode_name == "TRADE_RETCODE_TRADE_DISABLED"
    assert exc.retryable is False
    # Still a RuntimeError so the adapter's existing handler still catches it.
    assert isinstance(exc, RuntimeError)


def test_the_refusal_message_does_not_leak_the_broker_comment(monkeypatch):
    """A broker comment can echo account-identifying detail; it is not propagated."""
    mt5 = _FakeMT5([
        _Res(10017, "TRADE_RETCODE_TRADE_DISABLED", "Trade disabled (acct 12345678)")
    ])
    b = _broker(mt5, monkeypatch)

    with pytest.raises(MT5TradeRefused) as ei:
        b.place_order(_conn_order())

    assert "12345678" not in str(ei.value)


# ── operator message ──────────────────────────────────────────────────────
def test_the_operator_message_names_the_likely_causes():
    msg = classify_retcode(10017, "TRADE_RETCODE_TRADE_DISABLED").message
    lowered = msg.lower()
    for cause in ("server-side", "expert trading", "account", "restriction"):
        assert cause in lowered, f"message never mentions {cause!r}: {msg}"


def test_the_operator_message_leaks_no_credentials():
    msg = classify_retcode(10017, "TRADE_RETCODE_TRADE_DISABLED").message

    # No MT5 login (long digit runs), no password, no login word, no server
    # string, no broker name. The retcode itself is a fixed public constant
    # and is stripped first, or it would trip any digit-run heuristic.
    msg_wo_code = msg.replace("10017", "").replace("10018", "")
    assert not re.search(r"\b\d{5,}\b", msg_wo_code), (
        f"long digit run looks like an account/login: {msg}"
    )
    assert "password" not in msg.lower()
    assert "login" not in msg.lower()
    for broker_word in ("valetax", "exness", "icmarkets", "ic markets", "mt5.com"):
        assert broker_word not in msg.lower(), f"broker identifier in message: {broker_word}"


# ── unknown codes fall back safely ────────────────────────────────────────
def test_an_unknown_code_is_not_misclassified_as_trade_disabled():
    v = classify_retcode(10099, "TRADE_RETCODE_SOMETHING_NEW")
    assert v.error_class is TradeErrorClass.UNKNOWN
    assert v.error_class is not TradeErrorClass.TRADE_DISABLED


def test_an_unknown_code_is_not_retried(monkeypatch):
    """We cannot claim a retry helps, so we must not spend one guessing."""
    mt5 = _FakeMT5([_Res(10099, "TRADE_RETCODE_SOMETHING_NEW")])
    b = _broker(mt5, monkeypatch)

    with pytest.raises(MT5TradeRefused) as ei:
        b.place_order(_conn_order())

    assert len(mt5.calls) == 1
    assert ei.value.error_class is TradeErrorClass.UNKNOWN


def test_a_result_with_no_retcode_at_all_does_not_raise_inside_classify():
    v = classify_retcode(None, None)
    assert v.error_class is TradeErrorClass.UNKNOWN
    assert v.retryable is False


# ── partial fill: 10010 is a position, not "nothing filled" ────────────────
def test_10010_is_partial_and_10009_is_complete():
    from quant_nanggroe.engine.execution.brokers.retcodes import (
        is_complete_fill,
        is_partial_fill,
    )

    assert is_partial_fill(10010, "TRADE_RETCODE_DONE_PARTIAL") is True
    assert is_partial_fill(10010, None) is True
    assert is_complete_fill(10010, None) is False
    assert is_complete_fill(10009, "TRADE_RETCODE_DONE") is True
    # Some gateways shorten the name to DONE; the numeric code still decides.
    assert is_complete_fill(10009, "DONE") is True
    # Negative control: a conflicting name must not turn 10009 into a fill.
    assert is_complete_fill(10009, "TRADE_RETCODE_REQUOTE") is False


def test_partial_fill_reaches_the_adapter_as_partially_filled():
    import asyncio

    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderStatus, OrderType
    from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker
    from quant_nanggroe.engine.execution.brokers.retcodes import MT5PartialFill

    class _PartialBroker:
        def place_order(self, _order):
            raise MT5PartialFill("777", requested_volume=0.10, filled_volume=0.05)

    broker = MT5ExecutionBroker(_PartialBroker())
    order = Order(
        id="o-partial",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.10,
    )

    result = asyncio.run(broker.submit_order(order))

    assert result.status is OrderStatus.PARTIALLY_FILLED
    assert result.metadata["error_code"] == "PARTIALLY_FILLED"
    assert result.metadata["broker_order_id"] == "777"
    assert result.metadata["requested_volume"] == 0.10
    assert result.metadata["filled_volume"] == 0.05
    assert broker._circuit_breaker.is_tripped is False
