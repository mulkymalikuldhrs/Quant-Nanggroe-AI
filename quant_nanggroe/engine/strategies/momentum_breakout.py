"""Momentum Breakout Strategy for QNA Hedge Fund."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import BaseStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


@StrategyRegistry.register
class MomentumBreakoutStrategy(BaseStrategy, RiskMixin):
    name = "momentum_breakout_strategy"
    version = "1.0.0"
    description = "Trend-following momentum with breakout detection"
    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.short_window = 20
        self.long_window = 50
        self.breakout_pct = 1.5
        self.position_size = 0.03
        self.take_profit_pct = 5.0
        self.stop_loss_pct = 2.0
    def required_columns(self) -> list[str]:
        return ["close"]
    def warmup_period(self) -> int:
        return self.long_window
    def generate_signal(self, data: dict) -> dict:
        close = data.get("close", pd.Series())
        if len(close) < self.long_window:
            return {"signal": "NO_TRADE", "confidence": 0.0}
        sma_s = close.rolling(self.short_window).mean().iloc[-1]
        sma_l = close.rolling(self.long_window).mean().iloc[-1]
        current = close.iloc[-1]
        momentum = (current - sma_s) / sma_s * 100
        trend = sma_s > sma_l
        if trend and momentum > self.breakout_pct:
            return {"signal": "LONG_BREAKOUT", "confidence": min(momentum/10, 1.0), "size": self.position_size}
        elif not trend and momentum < -self.breakout_pct:
            return {"signal": "SHORT_BREAKOUT", "confidence": min(abs(momentum)/10, 1.0), "size": self.position_size}
        return {"signal": "HOLD", "confidence": 0.0}
