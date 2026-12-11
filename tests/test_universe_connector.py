"""Universe/profile regression tests for connector-shaped market data.

The MT5X connector returns ``(bid, ask, last, volume)`` ticks and
``SimpleNamespace`` symbol info with no ``spread`` attribute. The legacy MT5
connector returns the same tuple shape. These tests lock in both shapes and
the fail-closed skips (missing quote, zero point, disabled symbol).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from quant_nanggroe.engine.execution.symbol_profile import (
    build_symbol_profile,
    populate_symbol_profile,
)
from quant_nanggroe.engine.execution.universe import UniverseBuilder


def _info(name: str, *, point: float = 0.00001, trade_mode: int = 4, spread: int = 0):
    return SimpleNamespace(
        name=name,
        digits=5,
        point=point,
        tick_size=point,
        tick_value=1.0,
        volume_min=0.01,
        volume_max=100.0,
        volume_step=0.01,
        trade_mode=trade_mode,
        spread=spread,
        visible=True,
    )


class _FakeConnector:
    def __init__(self) -> None:
        self.connected = True
        self._available_symbols = {
            "eurusd": ("EURUSD", 4),
            "xauusd": ("XAUUSD", 4),
            "disabled": ("DISABLED", 0),
            "zero_point": ("ZEROPOINT", 4),
            "btcusd": ("BTCUSD", 4),
            "us30": ("US30", 4),
        }
        self._infos = {
            "EURUSD": _info("EURUSD"),
            "XAUUSD": _info("XAUUSD"),
            "DISABLED": _info("DISABLED", trade_mode=0),
            "ZEROPOINT": _info("ZEROPOINT", point=0.0),
            "BTCUSD": _info("BTCUSD"),
            "US30": _info("US30"),
        }
        self._ticks = {
            "EURUSD": (1.10000, 1.10002, 1.10001, 10.0),
            "XAUUSD": None,
            "DISABLED": (1.0, 1.1, 1.0, 1.0),
            "ZEROPOINT": (1.0, 1.1, 1.0, 1.0),
            "BTCUSD": (60000.0, 60001.0, 60000.0, 1.0),
            "US30": (35000.0, 35001.0, 35000.0, 1.0),
        }

    def connect(self) -> bool:
        return True

    def resolve_symbol(self, qna_symbol: str) -> str:
        return str(qna_symbol).replace("-", "")

    def symbol_info(self, name: str):
        return self._infos.get(str(name).upper())

    def symbol_info_tick(self, name: str):
        return self._ticks.get(str(name).upper())


def test_available_pairs_excludes_disabled_and_keeps_tradeable():
    universe = UniverseBuilder(_FakeConnector())
    pairs = universe.available_pairs()
    assert "EURUSD" in pairs
    assert "XAUUSD" in pairs
    assert "DISABLED" not in pairs


def test_available_pairs_excludes_non_forex_instruments():
    universe = UniverseBuilder(_FakeConnector())
    pairs = universe.available_pairs()
    # Negative control: tradeable crypto/index symbols must not leak into the
    # forex-only universe, even though their trade_mode is FULL.
    assert "BTCUSD" not in pairs
    assert "US30" not in pairs
    assert universe.spread_map(["BTCUSD", "US30"]) == {}


def test_spread_map_skips_missing_tick_and_zero_point():
    universe = UniverseBuilder(_FakeConnector())
    spreads = universe.spread_map()
    # (1.10002 - 1.10000) / 0.00001 == 2 points
    assert spreads == {"EURUSD": pytest.approx(2.0)}


def test_spread_map_symbol_filter_quotes_only_requested_names():
    universe = UniverseBuilder(_FakeConnector())
    assert set(universe.spread_map(["EURUSD"])) == {"EURUSD"}
    assert universe.spread_map(["NOPE"]) == {}


def test_build_symbol_profile_accepts_connector_tuple_tick():
    profile = build_symbol_profile(_FakeConnector(), "EURUSD")
    assert profile.is_valid is True
    assert profile.bid == pytest.approx(1.1)
    assert profile.ask == pytest.approx(1.10002)
    assert profile.spread == pytest.approx(2.0)
    assert profile.spread_pct > 0


def test_build_symbol_profile_accepts_named_tick_object():
    class _ObjectTickConnector(_FakeConnector):
        def symbol_info_tick(self, name: str):
            return SimpleNamespace(bid=1.2, ask=1.2001, last=1.2)

    profile = build_symbol_profile(_ObjectTickConnector(), "EURUSD")
    assert profile.bid == pytest.approx(1.2)
    assert profile.ask == pytest.approx(1.2001)


def test_populate_symbol_profile_uses_public_connector_api():
    # Regression: this used to require the legacy ``_mt5`` module handle and
    # returned an invalid profile for MT5X even though the connector could
    # serve the same data.
    profile = populate_symbol_profile(_FakeConnector(), "EUR-USD")
    assert profile.is_valid is True
    assert profile.name == "EUR-USD"
    assert profile.broker_symbol == "EURUSD"
