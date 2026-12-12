"""Statistical Arbitrage Strategy for QNA Hedge Fund."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import BaseStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


@StrategyRegistry.register
class StatArbitrageStrategy(BaseStrategy, RiskMixin):
    name = "stat_arb"
    version = "1.0.0"
    description = "Statistical arbitrage pairs trading with z-score"
    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.pair_threshold = 2.0
        self.half_life = 30
        self.position_size = 0.02
        self.take_profit_pct = 3.0
        self.stop_loss_pct = 1.5
    def required_columns(self) -> list[str]:
        return ["price_a", "price_b"]
    def warmup_period(self) -> int:
        return self.half_life
    def generate_signal(self, data: dict) -> dict:
        spread = self._calculate_spread(data)
        z_score = self._z_score(spread)
        if z_score > self.pair_threshold:
            return {"signal": "SHORT_SPREAD", "confidence": min(abs(z_score)/3, 1.0), "size": self.position_size}
        elif z_score < -self.pair_threshold:
            return {"signal": "LONG_SPREAD", "confidence": min(abs(z_score)/3, 1.0), "size": self.position_size}
        return {"signal": "NEUTRAL", "confidence": 0.0, "size": 0.0}
    def _calculate_spread(self, data: dict) -> pd.Series:
        a = data.get("price_a", pd.Series())
        b = data.get("price_b", pd.Series())
        hedge = self._hedge_ratio(a, b)
        return a - hedge * b
    def _z_score(self, spread: pd.Series) -> float:
        if len(spread) < self.half_life: return 0.0
        mean = spread.rolling(self.half_life).mean().iloc[-1]
        std = spread.rolling(self.half_life).std().iloc[-1]
        return (spread.iloc[-1] - mean) / std if std != 0 else 0.0
    def _hedge_ratio(self, a: pd.Series, b: pd.Series) -> float:
        if len(a) < 20: return 1.0
        cov = np.cov(a, b)[0, 1]
        var = np.var(b)
        return cov / var if var != 0 else 1.0
