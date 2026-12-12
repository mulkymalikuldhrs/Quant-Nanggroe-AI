"""An API that invents numbers is worse than one that admits ignorance.

Three endpoints in ``api/routes/market.py`` returned well-formed, HTTP-200,
confident-looking payloads when they had measured nothing:

1. ``GET /pressure/{symbol}`` with insufficient OHLCV returned
   ``buy_pressure: 0.5, sell_pressure: 0.5``. That is not "unknown" — it is
   "perfectly balanced pressure", the most confident reading available, invented
   from the absence of data.
2. ``GET /pressure/{symbol}`` on an exception returned the same 0.5/0.5 with
   ``verdict: "ERROR"``. A crash is the least trustworthy moment to invent a
   number, and this one produced the shape most likely to be mistaken for real.
3. ``GET /signals`` on an exception returned ``{"signals": [], "status": "ok"}`` —
   an empty signal list announcing a healthy market, indistinguishable from
   "no signals fired".

The correct pattern was already in the same file: ``get_candles`` at line ~342
raises ``HTTPException(503)`` when every live source fails, and documents that it
never mocks data. These tests pin the other three to that standard.

Note the asymmetry these tests protect. A *measured* zero must still be a zero —
the repo rule is that unmeasured renders as an explicit "not reported", never
coerced to 0. Here the rule bites in the other direction too: an unmeasured
pressure must not be coerced to 0.5 either.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import market


class _Candle:
    def __init__(self, close: float = 1.0, volume: float = 100.0):
        self.open = close
        self.high = close
        self.low = close
        self.close = close
        self.volume = volume
        self.timestamp = None


class _FakeExchangeManager:
    """Stands in for ExchangeManager. No broker is contacted."""

    def __init__(self, candles):
        self._candles = candles

    async def get_ohlcv(self, symbol, timeframe, limit):
        return self._candles


def _patch_exchange(monkeypatch, candles):
    monkeypatch.setattr(market, "_get_exchange_manager", lambda _req: _FakeExchangeManager(candles))


class _FakeRequest:
    pass


# ── pressure: insufficient data must not become a balanced reading ───


async def test_pressure_with_no_candles_does_not_invent_a_reading(monkeypatch):
    """The headline defect: 0.5/0.5 where nothing was measured."""
    _patch_exchange(monkeypatch, [])

    result = await market.get_pressure("XAUUSD.vx", _FakeRequest())

    assert result["buy_pressure"] is None, (
        f"buy_pressure was {result['buy_pressure']!r}; 0.5 reads as a measured "
        "'balanced pressure' when no candle was ever fetched"
    )
    assert result["sell_pressure"] is None
    assert result["verdict"] == "INSUFFICIENT_DATA"
    assert result["status"] == "no_data"
    assert "detail" in result, "an unmeasured answer must say why it is unmeasured"


async def test_pressure_with_too_few_candles_does_not_invent_a_reading(monkeypatch):
    """19 candles is one short of the 20 required — still not a measurement."""
    _patch_exchange(monkeypatch, [_Candle() for _ in range(19)])

    result = await market.get_pressure("BTCUSD.vx", _FakeRequest())

    assert result["buy_pressure"] is None
    assert result["sell_pressure"] is None
    assert result["verdict"] == "INSUFFICIENT_DATA"


async def test_pressure_detail_reports_the_actual_shortfall(monkeypatch):
    """The reason must be the real one, not a generic excuse."""
    _patch_exchange(monkeypatch, [_Candle() for _ in range(3)])

    result = await market.get_pressure("EURUSD", _FakeRequest())

    assert "3" in result["detail"]
    assert "20" in result["detail"]


# ── pressure: a crash must not return 200 ────────────────────────────


async def test_pressure_failure_raises_rather_than_inventing(monkeypatch):
    """Previously: HTTP 200 with 0.5/0.5 and verdict "ERROR"."""

    class _BrokenManager:
        async def get_ohlcv(self, symbol, timeframe, limit):
            raise RuntimeError("MT5 terminal unavailable")

    monkeypatch.setattr(market, "_get_exchange_manager", lambda _req: _BrokenManager())

    with pytest.raises(HTTPException) as excinfo:
        await market.get_pressure("XAUUSD.vx", _FakeRequest())

    assert excinfo.value.status_code == 503
    assert "MT5 terminal unavailable" in excinfo.value.detail, (
        "the underlying cause must survive to the caller"
    )


async def test_pressure_failure_body_contains_no_pressure_numbers(monkeypatch):
    """The decisive check: a fabricated reading must be unreachable on error."""

    class _BrokenManager:
        async def get_ohlcv(self, symbol, timeframe, limit):
            raise RuntimeError("boom")

    monkeypatch.setattr(market, "_get_exchange_manager", lambda _req: _BrokenManager())

    with pytest.raises(HTTPException) as excinfo:
        await market.get_pressure("XAUUSD.vx", _FakeRequest())

    detail = str(excinfo.value.detail)
    assert "buy_pressure" not in detail
    assert "0.5" not in detail


# ── signals: an empty list must not announce a healthy market ────────


async def test_signals_failure_raises_rather_than_reporting_ok(monkeypatch):
    """Previously: {"signals": [], "status": "ok"} with HTTP 200."""

    def _explode():
        raise RuntimeError("pipeline not initialised")

    monkeypatch.setattr(
        "quant_nanggroe.engine.agentic.autonomous.get_autonomous_pipeline", _explode
    )

    with pytest.raises(HTTPException) as excinfo:
        await market.get_signals()

    assert excinfo.value.status_code == 503
    assert "pipeline not initialised" in excinfo.value.detail


async def test_signals_failure_never_returns_status_ok(monkeypatch):
    """A regression guard on the exact shape that was wrong."""

    def _explode():
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "quant_nanggroe.engine.agentic.autonomous.get_autonomous_pipeline", _explode
    )

    try:
        result = await market.get_signals()
    except HTTPException:
        return  # raising is the correct behaviour

    pytest.fail(
        f"signals returned HTTP 200 on failure: {result!r} — "
        "an empty list announced a healthy market"
    )


async def test_signals_success_still_reports_ok(monkeypatch):
    """The fix must not break the honest empty case: no signal IS ok."""
    import types

    result_stub = types.SimpleNamespace(
        success=False, symbol=None, signal=None, confidence=None,
        reason=None, timestamp=None,
    )
    pipeline = types.SimpleNamespace(_last_result=result_stub)
    monkeypatch.setattr(
        "quant_nanggroe.engine.agentic.autonomous.get_autonomous_pipeline",
        lambda: pipeline,
    )

    result = await market.get_signals()

    assert result["status"] == "ok"
    assert result["signals"] == [], (
        "a pipeline that ran and produced no signal is a genuine empty list"
    )


# ── the module must contain no remaining 0.5 fabrications ────────────


def test_no_fabricated_neutral_pressure_remains_in_the_module():
    """Belt-and-braces: catch any site reintroduced without a test."""
    import inspect

    src = inspect.getsource(market)
    assert '"buy_pressure": 0.5' not in src
    assert '"sell_pressure": 0.5' not in src