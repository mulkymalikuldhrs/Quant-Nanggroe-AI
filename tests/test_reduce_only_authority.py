"""Negative controls for F-01: a reduce_only claim is not authority.

The gateway must prove a reduction from the broker's position book through the
Rust verifier. A caller-asserted flag with no opposite position, an oversize
"close", a same-direction order, an unreadable book, or an unavailable native
module is opening risk and must be refused while the switch is halted.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from quant_nanggroe.engine.execution.order_gateway import (
    OrderGatewayRefused,
    send_order_request,
)


class _Halt:
    """LEVEL_1/LEVEL_2: no new risk, holding/reducing still allowed."""

    def __init__(self, *, may_hold: bool = True) -> None:
        self.may_hold = may_hold

    def can_trade(self) -> bool:
        return False

    def can_hold_positions(self) -> bool:
        return self.may_hold


class _BookBroker:
    TRADE_RETCODE_DONE = 10009

    def __init__(self, positions=None, *, raises: bool = False) -> None:
        self._positions = positions or []
        self._raises = raises
        self.requests: list[dict] = []

    def get_positions(self):
        if self._raises:
            raise RuntimeError("book unreadable")
        return self._positions

    def order_send(self, request):
        self.requests.append(request)
        return SimpleNamespace(retcode=self.TRADE_RETCODE_DONE, comment="Done")


def _request(side: str, volume: float = 1.0) -> dict:
    return {
        "action": 1,
        "symbol": "EURUSD",
        "volume": volume,
        "type": 0 if side.upper() == "BUY" else 1,
    }


def _long(symbol: str = "EURUSD.vx", quantity: float = 1.0):
    return SimpleNamespace(symbol=symbol, side="buy", quantity=quantity)


def _position(ticket: int, side: str, sl: float, quantity: float = 1.0):
    return SimpleNamespace(
        ticket=ticket,
        symbol="EURUSD",
        side=side,
        quantity=quantity,
        sl=sl,
    )


def _send(broker, request, **kwargs):
    return send_order_request(
        broker,
        request,
        strategy="ensemble",
        risk_reducing=True,
        kill_switch=_Halt(),
        entry=1.10,
        stop_loss=None,
        account_balance=10_000.0,
        **kwargs,
    )


def test_claimed_reduction_with_empty_book_is_refused_under_halt():
    broker = _BookBroker([])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(broker, _request("BUY"))
    assert broker.requests == []


def test_same_direction_claim_is_refused_under_halt():
    broker = _BookBroker([_long()])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(broker, _request("BUY"))
    assert broker.requests == []


def test_oversize_close_claim_is_refused_under_halt():
    broker = _BookBroker([_long(quantity=1.0)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(broker, _request("SELL", volume=2.0))
    assert broker.requests == []


def test_unreadable_book_is_refused_under_halt():
    broker = _BookBroker([], raises=True)
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(broker, _request("SELL"))
    assert broker.requests == []


def test_genuine_close_is_allowed_under_level_1():
    broker = _BookBroker([_long(quantity=1.0)])
    result = _send(broker, _request("SELL", volume=1.0))
    assert result.retcode == broker.TRADE_RETCODE_DONE
    assert len(broker.requests) == 1


def test_genuine_close_is_refused_at_level_3():
    broker = _BookBroker([_long(quantity=1.0)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_FORBIDS_HOLDING"):
        send_order_request(
            broker,
            _request("SELL", volume=1.0),
            strategy="ensemble",
            risk_reducing=True,
            kill_switch=_Halt(may_hold=False),
            entry=1.10,
            account_balance=10_000.0,
        )
    assert broker.requests == []


def test_missing_native_module_forces_opening_risk(monkeypatch):
    import quant_nanggroe.engine.execution.risk_reduction as rr

    monkeypatch.setattr(rr, "_NATIVE", None)
    monkeypatch.setattr(rr, "_NATIVE_LOADED", True)
    broker = _BookBroker([_long(quantity=1.0)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(broker, _request("SELL", volume=1.0))
    assert broker.requests == []


def test_pending_cancel_survives_a_level_1_halt():
    """Removing a resting order cannot open exposure, so no book is needed.

    ``8`` is the real MetaTrader5 ``TRADE_ACTION_REMOVE``. The previous test
    pinned ``3``, which was not a valid MT5 action and hid a live defect: a
    genuine cancel was treated as opening risk and refused at the gateway.
    """
    broker = _BookBroker([])
    result = _send(broker, {"action": 8, "order": 42, "symbol": "EURUSD"})
    assert result.retcode == broker.TRADE_RETCODE_DONE
    assert broker.requests[0]["order"] == 42


def test_broker_action_constant_wins_over_the_mt5_default():
    """A non-MT5 adapter compares the request against its own enum."""
    broker = _BookBroker([])
    broker.TRADE_ACTION_REMOVE = 2
    result = _send(broker, {"action": 2, "order": 43, "symbol": "EURUSD"})
    assert result.retcode == broker.TRADE_RETCODE_DONE
    assert broker.requests[0]["order"] == 43


def test_stop_tighten_is_allowed_under_level_1():
    broker = _BookBroker([_position(7, "buy", sl=1.00)])
    result = _send(
        broker,
        {"action": 6, "position": 7, "symbol": "EURUSD", "sl": 1.05, "tp": 0.0},
    )
    assert result.retcode == broker.TRADE_RETCODE_DONE
    assert broker.requests[0]["sl"] == 1.05


def test_stop_widen_is_refused_under_level_1():
    broker = _BookBroker([_position(7, "buy", sl=1.05)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(
            broker,
            {"action": 6, "position": 7, "symbol": "EURUSD", "sl": 1.00, "tp": 0.0},
        )
    assert broker.requests == []


def test_stop_removal_is_refused_under_level_1():
    """SL=0 is MT5's 'no stop' sentinel: deleting protection is not a reduction."""
    broker = _BookBroker([_position(7, "buy", sl=1.05)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(
            broker,
            {"action": 6, "position": 7, "symbol": "EURUSD", "sl": 0.0, "tp": 0.0},
        )
    assert broker.requests == []


def test_short_stop_removal_is_refused_under_level_1():
    broker = _BookBroker([_position(7, "sell", sl=1.20)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(
            broker,
            {"action": 6, "position": 7, "symbol": "EURUSD", "sl": 0.0, "tp": 0.0},
        )
    assert broker.requests == []


def test_stop_on_a_missing_ticket_is_refused_under_level_1():
    broker = _BookBroker([_position(7, "buy", sl=1.05)])
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        _send(
            broker,
            {"action": 6, "position": 999, "symbol": "EURUSD", "sl": 1.10, "tp": 0.0},
        )
    assert broker.requests == []
