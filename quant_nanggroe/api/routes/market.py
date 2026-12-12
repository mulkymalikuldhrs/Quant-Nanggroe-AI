"""Market data API routes."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from quant_nanggroe.api.schemas import (
    MarketRegimeRequest,
    MarketRegimeResponse,
    OHLCVCandle,
    OHLCVRequest,
    OHLCVResponse,
    PriceResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _mt5_market_fallback_enabled() -> bool:
    """Raw MT5 fallback is opt-in; the default is MT5X/ExchangeManager only.

    A raw ``mt5.initialize(timeout=60000)`` on a host with no terminal made every
    market route wait ~7 s and, before the broker read calls were offloaded,
    wedged the whole event loop. Operators who really want the in-process
    terminal fallback set ``QNA_ENABLE_MT5_MARKET_FALLBACK=1``.
    """
    import os

    return os.environ.get("QNA_ENABLE_MT5_MARKET_FALLBACK", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


@router.get("/sentiment")
async def get_market_sentiment() -> dict[str, Any]:
    """Get overall market sentiment from Fear & Greed + macro weather."""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=5) as client:
            fg_resp = await client.get("https://api.alternative.me/fng/?limit=1")
            fg_resp.raise_for_status()
            fg_data = fg_resp.json()
            fgi = int(fg_data["data"][0]["value"])
    except Exception:
        fgi = None

    from quant_nanggroe.engine.causal.weather_matrix import MacroWeatherEngine
    weather = MacroWeatherEngine()
    weather_regime = weather.to_dict().get("current_regime", "UNKNOWN")

    return {
        "overall": "bullish" if fgi and fgi > 60 else "bearish" if fgi and fgi < 40 else "neutral",
        "fear_greed_index": fgi,
        "macro_weather": weather_regime,
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
    }


def _get_exchange_manager(http_request: Request):
    """Retrieve the singleton ExchangeManager from services."""
    from quant_nanggroe.services import get_exchange_manager
    return get_exchange_manager(http_request.app)


@router.get("/price/{symbol:path}", response_model=PriceResponse)
async def get_price(symbol: str, http_request: Request) -> PriceResponse:
    """Get latest price for a symbol.

    Fetches the current ticker from the best available exchange via the
    ExchangeManager failover chain.

    Args:
        symbol: Trading symbol (e.g., AAPL, BTC-USD).
        http_request: HTTP request for accessing app state.

    Returns:
        PriceResponse with current price data.
    """
    try:
        em = _get_exchange_manager(http_request)
        ticker = await em.get_ticker(symbol)
        if ticker.last_price is not None:
            return PriceResponse(
                symbol=symbol,
                price=ticker.last_price,
                timestamp=ticker.timestamp,
            )
        logger.warning("get_price_empty symbol=%s via ExchangeManager", symbol)
    except Exception as exc:
        logger.warning("get_price_failed symbol=%s error=%s", symbol, exc)
    # ponytail: MT5 terminal fallback (same suffix probe as candles)
    if not _mt5_market_fallback_enabled():
        return PriceResponse(symbol=symbol, price=None)
    try:
        from quant_nanggroe.exchange.base import ExchangeConfig
        from quant_nanggroe.exchange.mt5_broker import MT5Broker

        broker = MT5Broker(ExchangeConfig(exchange_id="mt5"))
        await broker.connect()
        try:
            t = await broker.get_ticker(symbol)
        finally:
            await broker.disconnect()
        if t.last_price is not None:
            return PriceResponse(symbol=symbol, price=t.last_price, timestamp=t.timestamp)
    except Exception as exc:
        logger.warning("get_price_mt5_failed symbol=%s error=%s", symbol, exc)
    return PriceResponse(symbol=symbol, price=None)


@router.post("/ohlcv", response_model=OHLCVResponse)
async def get_ohlcv(request: OHLCVRequest, http_request: Request) -> OHLCVResponse:
    """Get OHLCV candlestick data for a symbol.

    Fetches OHLCV data from the best available exchange via the
    ExchangeManager failover chain and converts the internal OHLCV
    model to the API response schema.

    Args:
        request: OHLCVRequest with symbol, timeframe, and limit.
        http_request: HTTP request for accessing app state.

    Returns:
        OHLCVResponse with candlestick data.
    """
    try:
        from quant_nanggroe.types.market import TimeFrame as TF

        em = _get_exchange_manager(http_request)

        # Map the string timeframe to the internal TimeFrame enum
        tf_map = {
            "1m": TF.M1, "5m": TF.M5, "15m": TF.M15, "30m": TF.M30,
            "1h": TF.H1, "4h": TF.H4, "1d": TF.D1, "1w": TF.W1, "1M": TF.MO1,
        }
        timeframe = tf_map.get(request.timeframe, TF.D1)

        candles = await em.get_ohlcv(
            symbol=request.symbol,
            timeframe=timeframe,
            limit=request.limit,
        )

        data = [
            OHLCVCandle(
                timestamp=c.timestamp,
                open=c.open,
                high=c.high,
                low=c.low,
                close=c.close,
                volume=c.volume,
            )
            for c in candles
        ]

        return OHLCVResponse(
            symbol=request.symbol,
            timeframe=request.timeframe,
            data=data,
            count=len(data),
        )
    except Exception as exc:
        logger.warning("get_ohlcv_failed symbol=%s error=%s", request.symbol, exc)
        return OHLCVResponse(
            symbol=request.symbol,
            timeframe=request.timeframe,
            data=[],
            count=0,
        )


@router.post("/regime", response_model=MarketRegimeResponse)
async def detect_regime(request: MarketRegimeRequest) -> MarketRegimeResponse:
    """Detect market regime for a symbol.

    Uses the MarketStateEngine to classify the current market regime
    based on ADX, RSI, price change, volume, and ATR.

    Args:
        request: MarketRegimeRequest with market indicators.

    Returns:
        MarketRegimeResponse with regime classification.
    """
    from quant_nanggroe.engine.market_state import MarketStateEngine

    engine = MarketStateEngine()
    result = engine.detect_regime(
        symbol=request.symbol,
        price_change_5d=request.price_change_5d,
        price_change_1d=request.price_change_1d,
        adx=request.adx,
        rsi=request.rsi,
        atr_pct=request.atr_pct,
        volume_ratio=request.volume_ratio,
        ema_trend=request.ema_trend,
    )

    return MarketRegimeResponse(
        symbol=result.symbol,
        regime=result.regime.value,
        base_regime=result.base_regime.value,
        volatility=result.volatility.value,
        liquidity=result.liquidity.value,
        no_trade_reasons=result.no_trade_reasons,
        trade_allowed=result.trade_allowed,
        inputs=result.inputs,
        timestamp=result.timestamp,
    )


@router.get("/pressure/{symbol:path}")
async def get_pressure(symbol: str, http_request: Request) -> dict[str, Any]:
    """Market pressure analysis via VolumeDelta / CVD strategy on real OHLCV data."""
    try:
        from quant_nanggroe.engine.strategies.volume_delta import VolumeDeltaStrategy
        from quant_nanggroe.types.market import TimeFrame as TF

        em = _get_exchange_manager(http_request)
        candles = await em.get_ohlcv(symbol=symbol, timeframe=TF.D1, limit=60)

        if not candles or len(candles) < 20:
            # No OHLCV is not a neutral market. Returning 0.5/0.5 is a
            # fabricated measurement: it reads as "balanced pressure", the
            # most confident-sounding answer available, when in fact nothing
            # was measured at all. Pressure is None — not measured — and the
            # verdict says why.
            logger.warning("pressure_no_data symbol=%s candles=%s", symbol, len(candles or []))
            return {
                "symbol": symbol,
                "buy_pressure": None,
                "sell_pressure": None,
                "verdict": "INSUFFICIENT_DATA",
                "status": "no_data",
                "detail": (
                    f"Pressure not measured for {symbol}: "
                    f"{len(candles or [])} candle(s) available, 20 required."
                ),
                "timestamp": datetime.now().isoformat(),
            }

        import pandas as pd
        df = pd.DataFrame([
            {"open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume}
            for c in candles
        ])

        strategy = VolumeDeltaStrategy()
        signal = strategy.generate_signal(df, symbol=symbol)

        # Extract pressure from the signal
        buy_pressure = float(signal.confidence) if hasattr(signal, "confidence") else 0.5
        sell_pressure = 1.0 - buy_pressure
        action = signal.action.value if hasattr(signal, "action") else "hold"
        verdict = "BUY" if "buy" in action.lower() else "SELL" if "sell" in action.lower() else "NEUTRAL"

        return {
            "symbol": symbol,
            "buy_pressure": round(buy_pressure, 4),
            "sell_pressure": round(sell_pressure, 4),
            "verdict": verdict,
            "confidence": round(float(getattr(signal, "confidence", 0.5)), 4),
            "status": "live",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as exc:
        # A crash is the least trustworthy moment possible to invent a number.
        # This handler previously returned a well-formed 0.5/0.5 with
        # verdict "ERROR" and HTTP 200 — the single most likely shape for a
        # caller to mistake for a real reading. Pressure stays None.
        logger.exception("market_pressure_failed symbol=%s", symbol)
        raise HTTPException(
            status_code=503,
            detail=f"Pressure unavailable for {symbol}: {exc}",
        )


@router.get("/signals")
async def get_signals() -> dict[str, Any]:
    """Market signals from the autonomous pipeline's last run result."""
    try:
        from quant_nanggroe.engine.agentic.autonomous import get_autonomous_pipeline
        pipeline = get_autonomous_pipeline()
        last = pipeline._last_result
        signals = []
        if last is not None and last.success:
            signals.append({
                "symbol": last.symbol,
                "signal": last.signal,
                "confidence": last.confidence,
                "reason": last.reason,
                "timestamp": last.timestamp,
            })
        return {"signals": signals, "status": "ok"}
    except Exception as exc:
        # This returned {"signals": [], "status": "ok"} on an exception — an
        # empty signal list reading as a healthy market. A caller cannot tell
        # "no signals fired" from "the pipeline is broken", and the honest
        # answer to the second is not an empty array.
        logger.exception("market_signals_failed")
        raise HTTPException(
            status_code=503,
            detail=f"Signals unavailable: {exc}",
        )


@router.get("/candles/{symbol:path}")
async def get_candles(
    symbol: str,
    http_request: Request,
    timeframe: str = Query("1d", description="Candle timeframe: 1m,5m,15m,30m,1h,4h,1d,1w,1M"),
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """Candlestick data for charting — real OHLCV via ExchangeManager, MT5 fallback.

    Fail-closed: raises 503 when no live source returns data (never mock data).
    """
    from quant_nanggroe.types.market import TimeFrame as TF

    tf_map = {
        "1m": TF.M1, "5m": TF.M5, "15m": TF.M15, "30m": TF.M30,
        "1h": TF.H1, "4h": TF.H4, "1d": TF.D1, "1w": TF.W1, "1M": TF.MO1,
    }
    tf = tf_map.get(timeframe, TF.D1)

    def _serialize(candles: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for c in candles or []:
            ts = c.timestamp.isoformat() if hasattr(c.timestamp, "isoformat") else str(c.timestamp)
            out.append({
                "time": ts,
                "open": float(c.open),
                "high": float(c.high),
                "low": float(c.low),
                "close": float(c.close),
                "volume": float(getattr(c, "volume", 0.0) or 0.0),
            })
        return out

    try:
        em = _get_exchange_manager(http_request)
        candles = await em.get_ohlcv(symbol=symbol, timeframe=tf, limit=limit)
        data = _serialize(candles)
        if data:
            return data
        logger.warning("candles_empty symbol=%s timeframe=%s via ExchangeManager", symbol, timeframe)
    except Exception as exc:
        logger.warning("candles_exchange_failed symbol=%s error=%s", symbol, exc)

    if not _mt5_market_fallback_enabled():
        raise HTTPException(
            status_code=503,
            detail=f"Candles unavailable for {symbol}: raw MT5 fallback disabled",
        )
    try:
        from quant_nanggroe.exchange.base import ExchangeConfig
        from quant_nanggroe.exchange.mt5_broker import MT5Broker

        config = ExchangeConfig(exchange_id="mt5")
        broker = MT5Broker(config)
        await broker.connect()
        try:
            ohlcv = await broker.get_ohlcv(symbol, limit=limit)
        finally:
            await broker.disconnect()
        data = _serialize(ohlcv)
        if data:
            return data
    except ImportError:
        raise HTTPException(status_code=503, detail=f"Candles unavailable for {symbol}: MetaTrader5 not installed")
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("candles_mt5_failed symbol=%s error=%s", symbol, exc)

    raise HTTPException(
        status_code=503,
        detail=f"Candles unavailable for {symbol}: all live sources failed",
    )


@router.get("/screener")
async def get_screener(
    http_request: Request,
    symbols: str = Query(
        "BTC-USD,ETH-USD,SOL-USD,EURUSD,GBPUSD,USDJPY",
        description="Comma-separated symbols; each is measured on 1h candles.",
    ),
    timeframe: str = Query("1h", description="Candle timeframe used for the metrics"),
    limit: int = Query(100, ge=15, le=1000),
) -> list[dict[str, Any]]:
    """One indicator pass per symbol, server-side.

    The dashboard screener used to download 100 candles per symbol and
    re-implement RSI/ATR in TypeScript. Two implementations of an indicator is
    a defect waiting to disagree; this route uses the same Wilder helpers the
    agent tools use.

    Fail-closed per symbol: a symbol whose candles cannot be fetched is
    returned with null metrics (``measured: false``) rather than dropped. If no
    symbol is measurable at all the route raises 503 — an empty table must not
    read as a quiet market.
    """
    from quant_nanggroe.agents.tools.technical import _atr, _rsi

    wanted = [s.strip() for s in symbols.split(",") if s.strip()]
    if not wanted:
        raise HTTPException(status_code=422, detail="symbols must name at least one symbol")

    rows: list[dict[str, Any]] = []
    measured = 0
    # Sequential on purpose: the upstream feed is rate-limited and a burst of
    # six parallel candle requests is what the old client loop avoided.
    for symbol in wanted:
        try:
            candles = await get_candles(symbol, http_request, timeframe, limit)
        except HTTPException as exc:
            logger.warning("screener_symbol_unavailable symbol=%s detail=%s", symbol, exc.detail)
            rows.append({
                "symbol": symbol, "price": None, "change": None,
                "rsi": None, "atr": None, "measured": False,
            })
            continue
        except Exception as exc:
            logger.warning("screener_symbol_failed symbol=%s error=%s", symbol, exc)
            rows.append({
                "symbol": symbol, "price": None, "change": None,
                "rsi": None, "atr": None, "measured": False,
            })
            continue

        closes = [float(c["close"]) for c in candles]
        highs = [float(c["high"]) for c in candles]
        lows = [float(c["low"]) for c in candles]
        first, last = closes[0], closes[-1]
        rsi_values = _rsi(closes, 14)
        rows.append({
            "symbol": symbol,
            "price": last,
            "change": ((last - first) / first) * 100 if first else None,
            "rsi": rsi_values[-1] if rsi_values else None,
            "atr": _atr(highs, lows, closes, 14),
            "measured": True,
        })
        measured += 1

    if measured == 0:
        raise HTTPException(
            status_code=503,
            detail="Screener unavailable: no symbol returned live candles",
        )
    return rows


@router.get("/ticks/{symbol:path}")
async def get_ticks(
    symbol: str,
    http_request: Request,
    start_ts: float = Query(..., description="Window start (unix seconds)"),
    end_ts: float = Query(..., description="Window end (unix seconds)"),
    limit: int = Query(10000, ge=1, le=100000),
) -> list[dict[str, Any]]:
    """Tick tape replay (T1) — recorded by CandleScheduler into data/ticks.db.

    Fail-closed: empty list when the tape has no coverage (never mock ticks).
    """
    try:
        from quant_nanggroe.engine.data.tick_store import TickStore

        ticks = TickStore().replay(symbol, start_ts, end_ts, limit=limit)
        return [{"symbol": t.symbol, "bid": t.bid, "ask": t.ask,
                 "mid": t.mid, "ts": t.ts} for t in ticks]
    except Exception as exc:
        logger.warning("ticks_replay_failed symbol=%s error=%s", symbol, exc)
        return []


@router.get("/mt5/{symbol:path}")
async def mt5_market_data(symbol: str) -> dict[str, Any]:
    """Live market data from MT5 terminal — price, OHLCV, orderbook."""
    if not _mt5_market_fallback_enabled():
        return {
            "error": "raw MT5 market fallback disabled; set QNA_ENABLE_MT5_MARKET_FALLBACK=1",
            "source": "mt5",
        }
    try:
        from quant_nanggroe.exchange.base import ExchangeConfig
        from quant_nanggroe.exchange.mt5_broker import MT5Broker

        config = ExchangeConfig(exchange_id="mt5")
        broker = MT5Broker(config)
        await broker.connect()

        ticker = await broker.get_ticker(symbol)
        ohlcv = await broker.get_ohlcv(symbol, limit=5)
        ob = await broker.get_orderbook(symbol)
        await broker.disconnect()

        return {
            "symbol": symbol,
            "price": ticker.price,
            "bid": ticker.bid,
            "ask": ticker.ask,
            "candles": [{"t": c.timestamp.isoformat(), "o": c.open, "h": c.high, "l": c.low, "c": c.close, "v": c.volume} for c in ohlcv],
            "bids": [[p.price, p.size] for p in ob.bids[:5]],
            "asks": [[p.price, p.size] for p in ob.asks[:5]],
            "source": "mt5",
        }
    except ImportError:
        return {"error": "MetaTrader5 not installed", "source": "mt5"}
    except Exception as e:
        return {"error": str(e), "source": "mt5"}


@router.get("/correlation")
async def get_correlation(
    http_request: Request,
    symbols: str = Query(..., description="Comma-separated symbols, e.g. BTC-USD,ETH-USD,EURUSD"),
    timeframe: str = Query("1d", description="Candle timeframe: 1h,4h,1d,1w"),
    limit: int = Query(90, ge=10, le=500),
) -> dict[str, Any]:
    """Pearson correlation matrix over OHLCV close-to-close returns.

    Fail-closed: fewer than 2 resolvable series, or fewer than 10 aligned
    overlapping returns, raises 503 — an all-0.0 matrix would read as a
    healthy diversified book when nothing was measured.
    """
    sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()][:12]
    if len(sym_list) < 2:
        raise HTTPException(status_code=422, detail="Need at least 2 symbols")

    from quant_nanggroe.types.market import TimeFrame as TF

    tf_map = {"1h": TF.H1, "4h": TF.H4, "1d": TF.D1, "1w": TF.W1}
    tf = tf_map.get(timeframe)
    if tf is None:
        raise HTTPException(status_code=422, detail=f"Unsupported timeframe: {timeframe}")

    em = _get_exchange_manager(http_request)
    closes: dict[str, list[float]] = {}
    for sym in sym_list:
        try:
            candles = await em.get_ohlcv(symbol=sym, timeframe=tf, limit=limit)
            # keep insertion order newest→oldest unknown; align by count from end
            series = [float(c.close) for c in candles if c.close]
            if len(series) >= 11:
                closes[sym] = series
        except Exception as exc:
            logger.warning("correlation_fetch_failed symbol=%s error=%s", sym, exc)

    if len(closes) < 2:
        raise HTTPException(
            status_code=503,
            detail=f"Correlation unavailable: only {len(closes)} of {len(sym_list)} symbols returned usable OHLCV",
        )

    def _pearson(a: list[float], b: list[float]) -> float | None:
        n = min(len(a), len(b))
        if n < 10:
            return None
        ra = [a[i] / a[i - 1] - 1 for i in range(len(a) - n, len(a))]
        rb = [b[i] / b[i - 1] - 1 for i in range(len(b) - n, len(b))]
        ma = sum(ra) / n
        mb = sum(rb) / n
        cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
        va = sum((x - ma) ** 2 for x in ra)
        vb = sum((y - mb) ** 2 for y in rb)
        if va <= 0 or vb <= 0:
            return None
        return round(cov / ((va ** 0.5) * (vb ** 0.5)), 4)

    names = list(closes)
    matrix: dict[str, dict[str, float | None]] = {}
    for a in names:
        row: dict[str, float | None] = {}
        for b in names:
            row[b] = 1.0 if a == b else _pearson(closes[a], closes[b])
        matrix[a] = row

    return {
        "symbols": names,
        "timeframe": timeframe,
        "limit": limit,
        "matrix": matrix,
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
    }
