"""CME price batch must ask the engine once, not once per symbol."""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.causal.cme_provider import CMEPriceProvider


class _Engine:
    def __init__(self) -> None:
        self.calls = 0
        self.snapshot = {"XAUUSD": 2400.0, "EURUSD": 1.08, "BTCUSD": 50000.0}

    def get_all_prices(self):
        self.calls += 1
        return dict(self.snapshot)


def test_batch_uses_one_engine_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = CMEPriceProvider()
    engine = _Engine()
    provider._engine_provider = engine

    monkeypatch.setattr(
        provider, "_fetch_yahoo_price", lambda sym: 123.0 if sym == "CL1!" else None
    )
    prices = provider.get_all_prices()

    assert engine.calls == 1
    assert prices["GC1!"] == 2400.0
    assert prices["6E1!"] == 1.08
    assert prices["BTC1!"] == 50000.0
    assert prices["CL1!"] == 123.0
    # A symbol neither source covers is absent, never zero-filled.
    assert "NG1!" not in prices
