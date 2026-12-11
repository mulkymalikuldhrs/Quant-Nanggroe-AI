"""ML Signal Generator API routes — wired to real StrategyRegistry + signal engine."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
from fastapi import APIRouter, Query
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/signals", tags=["signals"])


class GenerateSignalRequest(BaseModel):
    strategy: str
    symbol: str
    timeframe: str = "1d"


_ACTIONABLE = ("BUY", "SELL")


def _extract_action(result: Any) -> tuple[str, float]:
    """Normalise a strategy result to (UPPERCASE action, confidence).

    Two facts this exists to enforce, both learned the hard way:

    1. `StrategySignal.direction` is an UPPERCASE str-enum ("BUY"/"SELL"/"HOLD").
       Comparing it against lowercase literals is permanently False, which
       silently dropped every real signal the system ever produced.
    2. A missing confidence is NOT 0.5. Inventing a mid confidence promotes a
       signal the strategy never expressed a conviction for. Missing -> 0.0,
       which the caller's threshold then rejects.
    """
    raw = getattr(result, "signal_type", None)
    if raw is None:
        raw = getattr(result, "direction", None)
    action = str(getattr(raw, "value", raw) or "HOLD").strip().upper()

    try:
        confidence = float(getattr(result, "confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    if not math.isfinite(confidence):
        confidence = 0.0
    return action, max(0.0, min(1.0, confidence))


def _generate_real_signals(symbol: str = "BTC-USD", max_signals: int = 20) -> list[dict[str, Any]]:
    """Generate real signals from StrategyRegistry strategies."""
    signals: list[dict[str, Any]] = []
    try:
        from quant_nanggroe.engine.strategies.registry import StrategyRegistry
        all_names = StrategyRegistry.list_strategies()
        if not all_names:
            return signals

        # Fetch data once
        import yfinance as yf
        ticker_map = {
            "BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD", "SOL-USD": "SOL-USD",
            "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
        }
        yf_sym = ticker_map.get(symbol, symbol)
        df = yf.Ticker(yf_sym).history(period="6mo")
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]
        if len(df) < 50:
            return signals

        # Diagnostic counters: a bare `except: continue` here previously turned
        # every failure mode into an indistinguishable "0 signals".
        scoped = all_names[:50]
        emitted = held = skipped = threw = 0
        first_error = ""

        for strat_name in scoped:
            try:
                strategy = StrategyRegistry.create(strat_name)
                if strategy is None:
                    skipped += 1
                    continue
                result = strategy.generate_signal(df)
                if result is None:
                    skipped += 1
                    continue

                signal_type, confidence = _extract_action(result)

                if signal_type in _ACTIONABLE and confidence > 0.1:
                    signals.append({
                        "strategy": strat_name,
                        "symbol": symbol,
                        "signal": signal_type,
                        "confidence": round(confidence, 3),
                        "generated": datetime.now(timezone.utc).isoformat(),
                    })
                    emitted += 1
                    if len(signals) >= max_signals:
                        break
                else:
                    held += 1
            except Exception as exc:
                threw += 1
                if not first_error:
                    first_error = f"{strat_name}: {type(exc).__name__}: {exc}"

        logger.info(
            "Real signals: %d emitted | %d strategies scanned | %d hold/low-conf | "
            "%d returned none | %d threw%s",
            emitted, len(scoped), held, skipped, threw,
            f" | first error: {first_error}" if first_error else "",
        )
    except Exception as exc:
        logger.warning("Real signal generation failed: %s", exc)
    return signals


# Wired to dashboard /signals (scan table).
@router.get("/list")
async def list_signals(
    symbol: str = Query("BTC-USD", description="Symbol to scan"),
    limit: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """Generate real signals from registered strategies."""
    signals = _generate_real_signals(symbol, max_signals=limit)
    return {
        "items": signals,
        "count": len(signals),
        "symbol": symbol,
        "module": "signals",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# Wired to dashboard /signals (Active Signals panel).
@router.get("/active")
async def active_signals(
    symbol: str = Query("BTC-USD", description="Symbol to scan"),
) -> dict[str, Any]:
    """Get active (non-hold) signals from real strategies."""
    signals = _generate_real_signals(symbol, max_signals=50)
    # Actions are normalised to UPPERCASE; comparing against a lowercase
    # "hold" would classify every BUY/SELL as "not hold" by accident.
    active = [s for s in signals if s["signal"].upper() in _ACTIONABLE]
    return {"items": active, "count": len(active)}


# Wired to dashboard /signals (confirmed single-strategy generate).
@router.post("/generate")
async def generate_signal(body: GenerateSignalRequest) -> dict[str, Any]:
    """Generate a real signal from a specific strategy using live market data."""
    try:
        from quant_nanggroe.engine.strategies import create_strategy
        strategy = create_strategy(body.strategy)

        import yfinance as yf
        ticker_map = {
            "BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD", "SOL-USD": "SOL-USD",
            "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
            "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X", "USDCHF": "USDCHF=X",
            "NZDUSD": "NZDUSD=X",
        }
        yf_sym = ticker_map.get(body.symbol, body.symbol)
        df = yf.Ticker(yf_sym).history(period="6mo")
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]

        if len(df) < 50:
            return {"strategy": body.strategy, "symbol": body.symbol, "signal": "hold", "confidence": 0.0, "reason": "insufficient data"}

        result = strategy.generate_signal(df)

        signal_type = "hold"
        confidence = 0.0
        if result is not None:
            if hasattr(result, "signal_type"):
                signal_type = result.signal_type.value if hasattr(result.signal_type, "value") else str(result.signal_type)
                # 0.0, not 0.5: this file's own _extract_action (line 35) states
                # "A missing confidence is NOT 0.5… Missing -> 0.0, which the
                # caller's threshold then rejects." /generate reimplemented the
                # logic inline and inverted that rule, promoting a signal the
                # strategy never expressed conviction for to 0.5 — above the
                # threshold its sibling endpoints apply.
                confidence = float(getattr(result, "confidence", 0.0))
            elif hasattr(result, "direction"):
                d = result.direction
                signal_type = d.value if hasattr(d, "value") else str(d)
                confidence = float(getattr(result, "confidence", 0.0))
            elif isinstance(result, pd.Series) and len(result) > 0:
                last = result.iloc[-1]
                if last > 0:
                    signal_type = "buy"
                elif last < 0:
                    signal_type = "sell"
                confidence = abs(float(last))

        return {
            "strategy": body.strategy,
            "symbol": body.symbol,
            "timeframe": body.timeframe,
            "signal": signal_type,
            "confidence": round(confidence, 3),
            "generated": datetime.now(timezone.utc).isoformat(),
            "data_bars": len(df),
        }
    except Exception as e:
        return {
            "strategy": body.strategy,
            "symbol": body.symbol,
            "signal": "error",
            "confidence": 0.0,
            "error": str(e),
            "generated": datetime.now(timezone.utc).isoformat(),
        }


# Wired to dashboard /signals (confirmed batch generate).
@router.post("/batch-generate")
async def batch_generate_signals(
    symbols: Optional[list[str]] = None,
    max_strategies: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """Generate signals for all strategies across multiple symbols."""
    if not symbols:
        symbols = ["BTC-USD", "ETH-USD", "EURUSD=X", "USDJPY=X", "AUDUSD=X"]

    from quant_nanggroe.engine.strategies.registry import StrategyRegistry
    all_names = StrategyRegistry.list_strategies()[:max_strategies]

    import yfinance as yf
    ticker_map = {
        "BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD", "SOL-USD": "SOL-USD",
        "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
        "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X", "USDCHF": "USDCHF=X",
        "NZDUSD": "NZDUSD=X",
    }

    data_cache: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        yf_sym = ticker_map.get(sym, sym)
        try:
            df = yf.Ticker(yf_sym).history(period="6mo")
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            df.columns = [c.lower() for c in df.columns]
            if len(df) >= 50:
                data_cache[sym] = df
        except Exception:
            continue

    all_signals: list[dict[str, Any]] = []
    for strat_name in all_names:
        try:
            strategy = StrategyRegistry.create(strat_name)
            if strategy is None:
                continue
            for sym, df in data_cache.items():
                try:
                    result = strategy.generate_signal(df)
                    if result is None:
                        continue
                    signal_type, confidence = _extract_action(result)
                    if signal_type in _ACTIONABLE and confidence > 0.1:
                        all_signals.append({
                            "strategy": strat_name,
                            "symbol": sym,
                            "signal": signal_type,
                            "confidence": round(confidence, 3),
                        })
                except Exception:
                    continue
        except Exception:
            continue

    return {
        "signals": all_signals,
        "total": len(all_signals),
        "buy_count": sum(1 for s in all_signals if s["signal"].upper() == "BUY"),
        "sell_count": sum(1 for s in all_signals if s["signal"].upper() == "SELL"),
        "symbols_scanned": len(data_cache),
        "strategies_scanned": len(all_names),
        "generated": datetime.now(timezone.utc).isoformat(),
    }
