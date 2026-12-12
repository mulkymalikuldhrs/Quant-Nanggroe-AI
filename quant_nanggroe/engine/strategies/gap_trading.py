"""Gap trading strategy — overnight gap follow/fade with volume confirmation.

Fail-closed: requires OHLCV; emits HOLD on missing data, illiquid gaps, or
missing volume confirmation.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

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
class GapTradingStrategy(Strategy):
    """Overnight gap trading with volume confirmation."""
    required_indicators = ["open", "high", "low", "close", "volume"]

    name = "gap_trading"
    description = "Gap trading: follow breakaway gaps with volume confirmation, fade small gaps"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 20))
        self.min_gap_pct: float = float(self._parameters.get("min_gap_pct", 0.5))  # percent
        self.max_gap_pct: float = float(self._parameters.get("max_gap_pct", 5.0))
        self.vol_mult: float = float(self._parameters.get("vol_mult", 1.5))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            need = {"open", "high", "low", "close", "volume"}
            if not need.issubset(set(data.columns)):
                return self._hold("Missing OHLCV columns")
            o = data["open"].astype(float)
            c = data["close"].astype(float)
            v = data["volume"].astype(float)
            if len(c) < self.lookback + 2:
                return self._hold("Insufficient data")
            prev_close = float(c.iloc[-2])
            cur_open = float(o.iloc[-1])
            if prev_close <= 0:
                return self._hold("Invalid prev close")
            gap_pct = (cur_open / prev_close - 1.0) * 100.0
            if not np.isfinite(gap_pct):
                return self._hold("Non-finite gap")
            if abs(gap_pct) < self.min_gap_pct:
                return self._hold(f"Gap {gap_pct:.2f}% below min {self.min_gap_pct}%")
            if abs(gap_pct) > self.max_gap_pct:
                return self._hold(f"Gap {gap_pct:.2f}% exceeds max {self.max_gap_pct}%")
            avg_vol = float(v.iloc[-self.lookback:-1].mean())
            cur_vol = float(v.iloc[-1])
            rel_vol = (cur_vol / avg_vol) if avg_vol > 0 else 0.0
            if rel_vol < self.vol_mult:
                return self._hold(f"Insufficient volume confirmation: rel_vol {rel_vol:.2f} < {self.vol_mult}")
            price = float(c.iloc[-1])
            conf = min(abs(gap_pct) / 5.0 + (rel_vol - 1.0) * 0.1, 1.0)
            if gap_pct > 0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=round(conf, 4),
                    entry_price=round(price, 6),
                    reasoning=f"Gap up {gap_pct:.2f}% with volume confirmation (rel_vol {rel_vol:.2f})",
                    indicators={"gap_pct": round(gap_pct, 4), "rel_vol": round(rel_vol, 4)},
                )
            return StrategySignal(
                strategy_name=self.name,
                symbol=kwargs.get("symbol", ""),
                direction=SignalDirection.SELL,
                confidence=round(conf, 4),
                entry_price=round(price, 6),
                reasoning=f"Gap down {gap_pct:.2f}% with volume confirmation (rel_vol {rel_vol:.2f})",
                indicators={"gap_pct": round(gap_pct, 4), "rel_vol": round(rel_vol, 4)},
            )
        except Exception as exc:
            logger.error("GapTrading error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )
