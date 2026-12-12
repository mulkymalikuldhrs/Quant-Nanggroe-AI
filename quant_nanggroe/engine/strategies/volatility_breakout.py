"""Volatility Breakout Strategy for QNA Hedge Fund."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import BaseStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


@StrategyRegistry.register
class VolatilityBreakoutStrategy(BaseStrategy, RiskMixin):
    name = "volatility_breakout"
    version = "1.0.0"
    description = "ATR-based volatility breakout detection"
    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.atr_period = 14
        self.breakout_multiplier = 2.0
        self.position_size = 0.025
        self.take_profit_pct = 3.0
        self.stop_loss_pct = 1.5
    def required_columns(self) -> list[str]:
        return ["close", "high", "low"]
    def warmup_period(self) -> int:
        return self.atr_period
    def generate_signal(self, data: dict) -> dict:
        close = data.get("close", pd.Series())
        high = data.get("high", pd.Series())
        low = data.get("low", pd.Series())
        if len(close) < self.atr_period:
            return {"signal": "NO_TRADE", "confidence": 0.0}
        atr = close.rolling(self.atr_period).std().iloc[-1]
        prev_high = high.iloc[-2]
        prev_low = low.iloc[-2]
        current = close.iloc[-1]
        if current > prev_high + atr * self.breakout_multiplier:
            return {"signal": "LONG_BREAKOUT", "confidence": 0.85, "size": self.position_size}
        elif current < prev_low - atr * self.breakout_multiplier:
            return {"signal": "SHORT_BREAKOUT", "confidence": 0.85, "size": self.position_size}
        return {"signal": "HOLD", "confidence": 0.0}
