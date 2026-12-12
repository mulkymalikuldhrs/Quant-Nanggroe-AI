"""The MT5 connector must refuse orders while the kill switch is active.

The connector is constructible by any caller, not only `order_gateway`, so a
halt enforced only at the gateway would be bypassed by a direct call. These
tests drive `place_order` and assert the switch is the reason for refusal.
"""
from __future__ import annotations

import pytest

from quant_nanggroe.connectors.mt5_broker import MT5Broker


class _Order:
    def __init__(self, reduce_only: bool = False):
        self.metadata = {"reduce_only": True} if reduce_only else {}
        self.side = "sell"
        self.quantity = 1.0
        self.symbol = "EURUSD"


def _long_eurusd():
    from types import SimpleNamespace

    return [SimpleNamespace(symbol="EURUSD.vx", side="buy", quantity=1.0)]


class _Switch:
    def __init__(self, trade: bool, hold: bool):
        self._trade = trade
        self._hold = hold

    def can_trade(self) -> bool:
        return self._trade

    def can_hold_positions(self) -> bool:
        return self._hold


@pytest.fixture()
def broker():
    b = MT5Broker()
    b.connected = True  # the gate must run before any terminal call
    return b


def test_new_risk_refused_when_halted(broker, monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.connectors.mt5_broker.configure_kill_switch_file",
        lambda *a, **k: None,
        raising=False,
    )
    broker.kill_switch = _Switch(trade=False, hold=True)
    with pytest.raises(RuntimeError, match="KILL_SWITCH_ACTIVE"):
        broker.place_order(_Order())


def test_reduce_only_uses_can_hold_positions(broker):
    broker.kill_switch = _Switch(trade=False, hold=True)
    broker.get_positions = _long_eurusd
    with pytest.raises(RuntimeError) as exc:
        broker.place_order(_Order(reduce_only=True))
    assert "KILL_SWITCH" not in str(exc.value).split(":")[0]
    # It passed the switch and failed later: there is no connected terminal.
    assert "ACCOUNT_IDENTITY_UNAVAILABLE" in str(exc.value)


def test_level3_forbids_even_reducing(broker):
    broker.kill_switch = _Switch(trade=False, hold=False)
    broker.get_positions = _long_eurusd
    with pytest.raises(RuntimeError, match="KILL_SWITCH_FORBIDS_HOLDING"):
        broker.place_order(_Order(reduce_only=True))


def test_unreadable_switch_fails_closed(broker):
    class _Broken:
        def can_trade(self):
            raise OSError("state file unreadable")

    broker.kill_switch = _Broken()
    with pytest.raises(RuntimeError, match="KILL_SWITCH_UNREADABLE"):
        broker.place_order(_Order())
