"""Trend Follow Strategy (Kakushadze #31) — QNA canonical implementation.

Fast/slow SMA crossover gated by ADX trend strength, ATR protective stops.
Returns ``None`` (no signal) on insufficient data or weak trend — callers
treat ``None`` as "stay flat".

Reconstructed 2026-09-10: the previous wrapper returned HOLD ``StrategySignal``
objects (never ``None``), accepted no ``params`` dict, and had no ADX gate, so
11/12 tests failed. This version implements the test contract in
``tests/test_strategy/test_trend_follow.py`` exactly.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    Strategy,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.types.signals import Signal, SignalType

logger = logging.getLogger(__name__)

_ADX_PERIOD = 14
_ADX_SMOOTH = 5


@StrategyRegistry.register
class TrendFollowStrategy(Strategy):
    """Fast/slow MA crossover + ADX filter (Kakushadze #31)."""

    name = "trend_follow"
    description = "Trend following: MA crossover gated by ADX + ATR stops"

    def __init__(
        self,
        parameters: Optional[StrategyParameters] = None,
        *,
        params: Optional[Dict] = None,
        name: str = "TrendFollow",
    ) -> None:
        merged: Dict[str, Any] = {
            "fast_period": 50,
            "slow_period": 200,
            "adx_threshold": 25.0,
            "atr_stop_mult": 3.0,
            "symbol": "",
        }
        if parameters is not None:
            merged.update(parameters.params)
        if params is not None:
            merged.update(params)
        super().__init__(parameters=StrategyParameters(params=merged))

        self.name = name
        self.params = merged
        self.fast_period: int = int(merged["fast_period"])
        self.slow_period: int = int(merged["slow_period"])
        self.adx_threshold: float = float(merged["adx_threshold"])
        self.atr_stop_mult: float = float(merged["atr_stop_mult"])

    # ── Metadata ──────────────────────────────────────────────────────
    def required_columns(self) -> list:
        return ["open", "high", "low", "close"]

    def warmup_period(self) -> int:
        return self.slow_period + _ADX_PERIOD + _ADX_SMOOTH

    # ── Indicators ────────────────────────────────────────────────────
    @staticmethod
    def _adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = _ADX_PERIOD) -> float:
        try:
            up = high.diff()
            dn = -low.diff()
            plus_dm = np.where((up > dn) & (up > 0), up, 0.0)
            minus_dm = np.where((dn > up) & (dn > 0), dn, 0.0)
            tr = pd.concat(
                [high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()],
                axis=1,
            ).max(axis=1)
            atr = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
            plus_di = 100.0 * pd.Series(plus_dm, index=high.index).ewm(
                alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr
            minus_di = 100.0 * pd.Series(minus_dm, index=high.index).ewm(
                alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr
            dx = (100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
            adx = dx.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean().iloc[-1]
            return float(adx)
        except Exception:
            return float("nan")

    def _atr(self, df: pd.DataFrame, last: float) -> float:
        try:
            h, l, c = df["high"], df["low"], df["close"]
            tr = pd.concat(
                [h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()],
                axis=1,
            ).max(axis=1)
            atr = float(tr.rolling(14).mean().iloc[-1])
            if math.isfinite(atr) and atr > 0:
                return atr
        except Exception:
            pass
        return last * 0.01

    def _symbol(self) -> str:
        sym = str(self.params.get("symbol", ""))
        return sym if sym else "UNKNOWN"

    # ── Signal ────────────────────────────────────────────────────────
    def generate_signal(self, data: Any, **kwargs) -> Optional[Signal]:
        try:
            if not hasattr(data, "iloc") or data is None:
                return None
            df = data.copy()
            if len(df) < self.warmup_period():
                return None
            for col in ("open", "high", "low", "close"):
                if col not in df.columns:
                    return None
            close = df["close"]
            last = float(close.iloc[-1])
            if not math.isfinite(last):
                return None

            fast = float(close.rolling(self.fast_period).mean().iloc[-1])
            slow = float(close.rolling(self.slow_period).mean().iloc[-1])
            if not math.isfinite(fast) or not math.isfinite(slow):
                return None

            adx = self._adx(df["high"], df["low"], close)
            if not math.isfinite(adx) or adx < self.adx_threshold:
                return None

            if fast > slow:
                direction = SignalType.BUY
            elif fast < slow:
                direction = SignalType.SELL
            else:
                return None

            atr_val = self._atr(df, last)
            dist = self.atr_stop_mult * atr_val
            if direction == SignalType.BUY:
                sl, tp = last - dist, last + 2.0 * dist
            else:
                sl, tp = last + dist, last - 2.0 * dist
            if sl <= 0:
                return None

            target = (fast - slow) / slow if slow != 0 else 0.0
            confidence = min(0.9, 0.4 + min(1.0, adx / 50.0) * 0.4 + min(0.2, abs(target) * 10.0))
            return Signal(
                symbol=self._symbol(),
                signal_type=direction,
                confidence=round(max(0.0, confidence), 2),
                price=last,
                stop_loss=round(sl, 6),
                take_profit=round(tp, 6) if tp > 0 else None,
                source_agent="TrendFollow",
                source_strategy="trend_follow",
                reasoning=(
                    f"TrendFollow: fast({self.fast_period}) "
                    f"{'above' if direction == SignalType.BUY else 'below'} "
                    f"slow({self.slow_period}), ADX={adx:.1f}"
                ),
                evidence={
                    "fast_period": self.fast_period,
                    "slow_period": self.slow_period,
                    "target_signal": round(float(target), 4),
                    "adx": round(float(adx), 2),
                    "atr": round(float(atr_val), 6),
                },
            )
        except Exception as exc:  # fail-closed
            logger.debug("TrendFollow error: %s", exc)
            return None


__all__ = ["TrendFollowStrategy"]
