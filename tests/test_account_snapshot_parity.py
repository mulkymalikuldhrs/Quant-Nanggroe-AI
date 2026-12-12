"""Account-read parity across the MT5 and MT5X connector boundary.

The builder and adapter must never import ``MetaTrader5`` directly: the
connector owns the account read so the MT5X gateway stays the only broker
boundary. These tests fail if the raw import returns.
"""
from __future__ import annotations

import asyncio
import builtins
from types import SimpleNamespace

import pytest

from quant_nanggroe.connectors.mt5_broker import MT5Broker
from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker


class _SnapshotConnector:
    connected = True

    def account_snapshot(self):
        return {"balance": 1000.0, "equity": 1010.0, "free_margin": 900.0}

    def get_balance(self):
        return 1000.0

    def get_equity(self):
        return 1010.0


class _LegacyShapeConnector:
    """No account_snapshot: the adapter must use the connector accessors."""

    connected = True

    def get_balance(self):
        return 500.0

    def get_equity(self):
        return 505.0


def test_adapter_reads_account_from_connector_snapshot():
    account = asyncio.run(MT5ExecutionBroker(_SnapshotConnector()).get_account())
    assert account.balance == pytest.approx(1000.0)
    assert account.equity == pytest.approx(1010.0)
    assert account.margin_available == pytest.approx(900.0)


def test_adapter_falls_back_to_connector_accessors_without_raw_import():
    real_import = builtins.__import__

    def _forbid_mt5(name, *args, **kwargs):
        if name == "MetaTrader5":
            raise AssertionError("raw MetaTrader5 import on the connector path")
        return real_import(name, *args, **kwargs)

    builtins.__import__ = _forbid_mt5
    try:
        account = asyncio.run(MT5ExecutionBroker(_LegacyShapeConnector()).get_account())
    finally:
        builtins.__import__ = real_import
    assert account.balance == pytest.approx(500.0)
    assert account.equity == pytest.approx(505.0)


def test_mt5_connector_snapshot_matches_mt5x_shape():
    acc = SimpleNamespace(
        login=123,
        server="Demo",
        name="Operator",
        currency="USD",
        balance=1000.0,
        equity=1001.5,
        margin=10.0,
        margin_free=991.5,
        profit=1.5,
        margin_level=10015.0,
    )
    connector = MT5Broker.__new__(MT5Broker)
    connector.connected = True
    connector._mt5 = SimpleNamespace(account_info=lambda: acc)

    snapshot = connector.account_snapshot()
    assert snapshot["balance"] == pytest.approx(1000.0)
    assert snapshot["equity"] == pytest.approx(1001.5)
    assert snapshot["free_margin"] == pytest.approx(991.5)
    assert snapshot["login"] == 123


def test_mt5_connector_snapshot_fails_closed_when_disconnected():
    connector = MT5Broker.__new__(MT5Broker)
    connector.connected = False
    connector._mt5 = None
    with pytest.raises(RuntimeError):
        connector.account_snapshot()
