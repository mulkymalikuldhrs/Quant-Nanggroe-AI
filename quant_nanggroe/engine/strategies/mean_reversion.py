"""Mean Reversion Strategy for QNA Hedge Fund."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import BaseStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


@StrategyRegistry.register
class MeanReversionStrategy(BaseStrategy, RiskMixin):
    name = "mean_reversion"
    version = "1.0.0"
    description = "Bollinger band mean reversion with RSI filter"
    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.period = 20
        self.std_dev = 2.0
        self.rsi_period = 14
        self.rsi_oversold = 30
        self.rsi_overbought = 70
        self.position_size = 0.02
        self.take_profit_pct = 2.5
        self.stop_loss_pct = 2.0
    def required_columns(self) -> list[str]:
        return ["close"]
    def warmup_period(self) -> int:
        return self.period
    def generate_signal(self, data: dict) -> dict:
        close = data.get("close", pd.Series())
        if len(close) < self.period:
            return {"signal": "NO_TRADE", "confidence": 0.0}
        sma = close.rolling(self.period).mean()
        std = close.rolling(self.period).std()
        upper = sma + self.std_dev * std
        lower = sma - self.std_dev * std
        current = close.iloc[-1]
        rsi = self._rsi(close)
        if current <= lower.iloc[-1] and rsi < self.rsi_oversold:
            return {"signal": "LONG_REVERT", "confidence": 0.8, "size": self.position_size}
        elif current >= upper.iloc[-1] and rsi > self.rsi_overbought:
            return {"signal": "SHORT_REVERT", "confidence": 0.8, "size": self.position_size}
        return {"signal": "HOLD", "confidence": 0.0}
    def _rsi(self, prices: pd.Series) -> float:
        delta = prices.diff()
        gain = delta.where(delta > 0, 0).rolling(self.rsi_period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(self.rsi_period).mean()
        rs = gain / loss if loss.iloc[-1] != 0 else 100
        return (100 - (100 / (1 + rs))).iloc[-1]
