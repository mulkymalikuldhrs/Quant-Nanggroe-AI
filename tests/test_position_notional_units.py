"""Position notional must include the broker contract size.

MT5 reports ``volume`` in LOTS. ``lots * price`` understates an FX/CFD
position by the contract size (100,000 for EURUSD), so a concentration gate
built on it would see 1/100,000 of the real exposure.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from quant_nanggroe.connectors.mt5_broker import MT5Broker


def _raw_position(volume: float = 1.0, price: float = 1.10):
    return SimpleNamespace(
        symbol="EURUSD",
        volume=volume,
        price_open=1.09,
        price_current=price,
        profit=10.0,
        ticket=7,
        type=0,
    )


def test_mt5_position_notional_includes_contract_size():
    broker = MT5Broker()
    broker.connected = True
    broker._mt5 = SimpleNamespace(positions_get=lambda: [_raw_position()])
    broker.get_contract_size = lambda symbol: 100_000.0

    (position,) = broker.get_positions()

    assert position.contract_size == 100_000.0
    assert position.market_value == pytest.approx(110_000.0)


def test_unknown_contract_size_leaves_notional_unmeasured(monkeypatch):
    broker = MT5Broker()
    broker.connected = True
    broker._mt5 = SimpleNamespace(positions_get=lambda: [_raw_position()])

    def _refuse(symbol):
        raise RuntimeError("symbol specifications unavailable")

    broker.get_contract_size = _refuse

    (position,) = broker.get_positions()

    assert position.contract_size is None
    assert position.market_value is None
