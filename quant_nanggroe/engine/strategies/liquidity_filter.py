"""Liquidity filter strategy — only trade when the book is liquid enough.

Combines relative volume, Amihud illiquidity and a spread proxy into a
liquidity score. Emits a directional signal only when liquidity clears the
thresholds; otherwise HOLD (fail-closed: thin books are not traded).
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
class LiquidityFilterStrategy(Strategy):
    """Liquidity-conditioned directional signal."""
    required_indicators = ["close", "volume"]

    name = "liquidity_filter"
    description = "Liquidity filter: trade only when relative volume high and illiquidity low"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 20))
        self.min_rel_volume: float = float(self._parameters.get("min_rel_volume", 1.2))
        self.max_illiq_pct: float = float(self._parameters.get("max_illiq_pct", 90))
        self.momentum_bars: int = int(self._parameters.get("momentum_bars", 5))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            need = {"close", "volume"}
            if not need.issubset(set(data.columns)):
                return self._hold("Missing close/volume columns")
            c = data["close"].astype(float)
            v = data["volume"].astype(float)
            if len(c) < self.lookback + self.momentum_bars + 2:
                return self._hold("Insufficient data")
            dollar_vol = (v * c).iloc[-self.lookback:]
            if float(dollar_vol.sum()) <= 0:
                return self._hold("Zero dollar volume")
            rets = c.pct_change()
            illiq = (rets.iloc[-self.lookback:].abs() / dollar_vol.replace(0, np.nan)).dropna()
            if len(illiq) < 5:
                return self._hold("Unmeasurable illiquidity")
            threshold = float(np.nanpercentile(illiq, self.max_illiq_pct))
            cur_illiq = float(illiq.iloc[-1])
            avg_vol = float(v.iloc[-self.lookback:-1].mean())
            cur_vol = float(v.iloc[-1])
            rel_vol = (cur_vol / avg_vol) if avg_vol > 0 else 0.0
            if not np.isfinite(cur_illiq) or not np.isfinite(rel_vol):
                return self._hold("Non-finite liquidity metrics")
            if cur_illiq > threshold:
                return self._hold(f"Illiquid: illiq {cur_illiq:.4g} > {threshold:.4g}")
            if rel_vol < self.min_rel_volume:
                return self._hold(f"Thin participation: rel_vol {rel_vol:.2f} < {self.min_rel_volume}")
            move = float(c.iloc[-1] / c.iloc[-1 - self.momentum_bars] - 1.0)
            price = float(c.iloc[-1])
            conf = min(abs(move) * 5.0 + (rel_vol - 1.0) * 0.2, 1.0)
            if move > 0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=round(conf, 4),
                    entry_price=round(price, 6),
                    reasoning=f"Liquid book (rel_vol {rel_vol:.2f}, illiq ok) + up momentum {move:.2%}",
                    indicators={"rel_vol": round(rel_vol, 4), "illiq": round(cur_illiq, 6), "move": round(move, 4)},
                )
            if move < 0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL,
                    confidence=round(conf, 4),
                    entry_price=round(price, 6),
                    reasoning=f"Liquid book (rel_vol {rel_vol:.2f}, illiq ok) + down momentum {move:.2%}",
                    indicators={"rel_vol": round(rel_vol, 4), "illiq": round(cur_illiq, 6), "move": round(move, 4)},
                )
            return self._hold("Liquid but no directional momentum")
        except Exception as exc:
            logger.error("LiquidityFilter error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )
