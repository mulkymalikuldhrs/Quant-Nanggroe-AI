"""Scalping Strategy for QNA Hedge Fund."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import BaseStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


@StrategyRegistry.register
class ScalpingStrategy(BaseStrategy, RiskMixin):
    name = "scalping"
    version = "1.0.0"
    description = "Fast EMA scalping with ATR stop management"
    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.fast_ema = 5
        self.slow_ema = 20
        self.atr_period = 14
        self.position_size = 0.01
        self.take_profit_pct = 0.5
        self.stop_loss_pct = 0.3
    def required_columns(self) -> list[str]:
        return ["close"]
    def warmup_period(self) -> int:
        return self.slow_ema
    def generate_signal(self, data: dict) -> dict:
        close = data.get("close", pd.Series())
        if len(close) < self.slow_ema:
            return {"signal": "NO_TRADE", "confidence": 0.0}
        ema_fast = close.ewm(span=self.fast_ema).mean().iloc[-1]
        ema_slow = close.ewm(span=self.slow_ema).mean().iloc[-1]
        atr = close.rolling(self.atr_period).std().iloc[-1]
        current = close.iloc[-1]
        if ema_fast > ema_slow:
            return {"signal": "LONG_SCALP", "confidence": 0.7, "size": self.position_size, "tp": current + atr * 1.5, "sl": current - atr * 1.0}
        elif ema_fast < ema_slow:
            return {"signal": "SHORT_SCALP", "confidence": 0.7, "size": self.position_size, "tp": current - atr * 1.5, "sl": current + atr * 1.0}
        return {"signal": "HOLD", "confidence": 0.0}
