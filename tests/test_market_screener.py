"""The screener is measured server-side, not in the browser.

The dashboard page used to fetch candles and re-implement RSI/ATR in
TypeScript. That left two indicator implementations that could disagree; this
test fails if the route disappears or stops returning the documented shape.
"""

from __future__ import annotations

import asyncio

import pytest


def _candles(n: int = 100, start: float = 100.0, high: float = 2.0):
    out = []
    for i in range(n):
        close = start + i
        out.append({
            "open": close - 0.5,
            "high": close + high,
            "low": close - high,
            "close": close,
            "volume": 1.0,
        })
    return out


def test_screener_returns_indicators_from_candles(monkeypatch):
    from quant_nanggroe.api.routes import market

    async def fake_candles(symbol, http_request, timeframe="1h", limit=100):
        return _candles()

    monkeypatch.setattr(market, "get_candles", fake_candles)

    rows = asyncio.run(market.get_screener(object(), symbols="BTC-USD,EURUSD"))

    assert [r["symbol"] for r in rows] == ["BTC-USD", "EURUSD"]
    row = rows[0]
    assert row["price"] == 199.0
    assert row["change"] == pytest.approx(((199.0 - 100.0) / 100.0) * 100)
    # Strictly rising closes -> no losses -> RSI 100.
    assert row["rsi"] == 100.0
    # Each bar spans 4.0 (close ±2), which dominates the 3.0 gap.
    assert row["atr"] == pytest.approx(4.0, abs=0.01)
    assert row["measured"] is True


def test_screener_per_symbol_failure_is_unmeasured_not_dropped(monkeypatch):
    from quant_nanggroe.api.routes import market

    async def fake_candles(symbol, http_request, timeframe="1h", limit=100):
        if symbol == "EURUSD":
            raise market.HTTPException(status_code=503, detail="no feed")
        return _candles()

    monkeypatch.setattr(market, "get_candles", fake_candles)

    rows = asyncio.run(market.get_screener(object(), symbols="EURUSD,BTC-USD"))

    assert len(rows) == 2
    bad, good = rows
    assert bad["symbol"] == "EURUSD"
    assert bad["measured"] is False
    assert bad["price"] is None and bad["rsi"] is None and bad["atr"] is None
    assert good["measured"] is True


def test_screener_refuses_when_no_symbol_is_measurable(monkeypatch):
    from quant_nanggroe.api.routes import market

    async def fake_candles(symbol, http_request, timeframe="1h", limit=100):
        raise market.HTTPException(status_code=503, detail="no feed")

    monkeypatch.setattr(market, "get_candles", fake_candles)

    with pytest.raises(market.HTTPException) as exc:
        asyncio.run(market.get_screener(object(), symbols="BTC-USD,ETH-USD"))
    assert exc.value.status_code == 503
