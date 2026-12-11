"""MT5X close/modify must obey the kill switch.

Close is risk-reducing (allowed under LEVEL_1/2, refused at the hold-forbidden
level). Modify can widen or remove a protective stop, so it is refused while
trading is halted.
"""
from __future__ import annotations

import pytest

from quant_nanggroe.connectors.mt5x_broker import MT5XBroker, MT5XError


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
    b = MT5XBroker()
    b._call = lambda *a, **k: pytest.fail("subprocess called past the gate")
    return b


def test_close_allowed_when_only_holding_permitted(broker):
    broker.kill_switch = _Switch(trade=False, hold=True)
    broker._call = lambda *a, **k: {}
    assert broker.close_position(1) == {}


def test_close_refused_when_holding_forbidden(broker):
    broker.kill_switch = _Switch(trade=False, hold=False)
    with pytest.raises(MT5XError, match="KILL_SWITCH_FORBIDS_HOLDING"):
        broker.close_position(1)


def test_modify_refused_while_trading_halted(broker):
    broker.kill_switch = _Switch(trade=False, hold=True)
    with pytest.raises(MT5XError, match="KILL_SWITCH_ACTIVE"):
        broker.modify_position(1, stop_loss=1.0)


def test_modify_allowed_when_trading(broker):
    broker.kill_switch = _Switch(trade=True, hold=True)
    broker._call = lambda *a, **k: {}
    assert broker.modify_position(1, stop_loss=1.0) == {}


def test_unreadable_switch_fails_closed(broker):
    class _Broken:
        def can_trade(self):
            raise OSError("unreadable")

    broker.kill_switch = _Broken()
    with pytest.raises(MT5XError, match="KILL_SWITCH_UNREADABLE"):
        broker.modify_position(1, take_profit=2.0)
