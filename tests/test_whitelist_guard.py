"""Whitelist guard suffix normalization and forex-scope negative controls."""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.execution.guards.whitelist import WhitelistGuard


def _order(symbol: str) -> Order:
    return Order(
        id="test",
        symbol=symbol,
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
    )


@pytest.mark.parametrize(
    "broker_symbol",
    ["EURUSD.vx", "EURUSD.vcx", "EURUSD.VCX", "EURUSD.c", "EURUSD.dm", "EURUSDM", "EURUSDm2"],
)
def test_whitelist_strips_target_broker_suffixes(broker_symbol):
    guard = WhitelistGuard(allowed_symbols=["EURUSD"])
    result = guard.check(_order(broker_symbol))
    assert result["allowed"] is True, result["reason"]


def test_whitelist_strips_exness_uppercase_gold_suffix():
    guard = WhitelistGuard(allowed_symbols=["XAUUSD"])
    assert guard.check(_order("XAUUSDM"))["allowed"] is True


def test_whitelist_blocks_non_forex_even_when_whitelist_is_empty():
    # No whitelist means "all allowed"; the blocked list is the negative
    # control that proves the guard still refuses an explicit instrument.
    guard = WhitelistGuard(blocked_symbols=["BTCUSD", "US30"])
    assert guard.check(_order("BTCUSD"))["allowed"] is False
    assert guard.check(_order("US30"))["allowed"] is False
    assert guard.check(_order("EURUSD"))["allowed"] is True


def test_whitelist_does_not_strip_unknown_dot_segment():
    # ``BRK.B`` must not be truncated to ``BRK``: only known broker suffixes
    # are stripped.
    guard = WhitelistGuard(allowed_symbols=["BRK"])
    assert guard.check(_order("BRK.B"))["allowed"] is False


@pytest.mark.parametrize("symbol", ["EURUSD.XM", "EURUSD.XYZ", "EURUSD.PROM"])
def test_whitelist_refuses_unknown_dot_suffix_after_forex_pair(symbol):
    # An unrecognised extension must not be partially stripped to make the
    # underlying pair pass; otherwise a broker-specific non-target symbol
    # could silently inherit EURUSD's approval.
    guard = WhitelistGuard(allowed_symbols=["EURUSD"])
    assert guard.check(_order(symbol))["allowed"] is False
