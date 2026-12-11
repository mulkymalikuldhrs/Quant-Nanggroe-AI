"""X-Trend Few-Shot Regime Adaptation (simplified)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class XTrendFewShotStrategy(Strategy):
    required_indicators = ["close"]
    name = "x_trend_few_shot"
    description = "Regime-aware trend following with few-shot adaptation"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.context_window: int = int(self._parameters.get("context_window", 10))
        self.trend_lookback: int = int(self._parameters.get("trend_lookback", 20))
        self.regime_threshold: float = float(self._parameters.get("regime_threshold", 0.02))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if len(data) < self.trend_lookback + self.context_window:
                return self._hold("Insufficient data")
            close = data["close"].astype(float)
            # regime via vol clustering
            vol = close.pct_change().rolling(self.context_window).std()
            recent_vol = float(vol.iloc[-1])
            long_vol = float(vol.rolling(self.trend_lookback).mean().iloc[-1])
            regime_shift = abs(recent_vol - long_vol) / (long_vol + 1e-10)
            # few-shot adaptation: use recent context to scale trend params
            ctx = close.iloc[-self.context_window:]
            ctx_trend = float(ctx.iloc[-1] / ctx.iloc[0] - 1)
            # trend signal
            sma_fast = close.rolling(self.context_window).mean()
            sma_slow = close.rolling(self.trend_lookback).mean()
            trend = float(sma_fast.iloc[-1] - sma_slow.iloc[-1])
            price = float(close.iloc[-1])
            # regime-aware sizing
            size_mult = 1.0 if regime_shift < self.regime_threshold else 0.5
            if trend > 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""), direction=SignalDirection.BUY,
                                     confidence=min(0.9, 0.5 + abs(trend) / (price + 1e-10) * 100 * size_mult),
                                     entry_price=round(price, 6), reasoning=f"trend {trend:.4f} regime_shift {regime_shift:.3f}",
                                     indicators={"trend": round(trend, 4), "regime_shift": round(regime_shift, 4)})
            if trend < 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""), direction=SignalDirection.SELL,
                                     confidence=min(0.9, 0.5 + abs(trend) / (price + 1e-10) * 100 * size_mult),
                                     entry_price=round(price, 6), reasoning=f"trend {trend:.4f} regime_shift {regime_shift:.3f}",
                                     indicators={"trend": round(trend, 4), "regime_shift": round(regime_shift, 4)})
            return self._hold(f"trend {trend:.4f}")
        except Exception as exc:
            logger.error("XTrend error: %s", exc)
            return self._hold(f"Error: {exc}")

    def generate_signals(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        out = []
        for i in range(self.trend_lookback + self.context_window, len(df)):
            sig = self.generate_signal(df.iloc[: i + 1])
            out.append({"timestamp": str(df.index[i]), "signal": sig.direction.value, "confidence": sig.confidence, "price": float(df["close"].iloc[i])})
        return out

    def _hold(self, reason: str, indicators=None) -> StrategySignal:
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD, reasoning=reason, indicators=indicators or {})
