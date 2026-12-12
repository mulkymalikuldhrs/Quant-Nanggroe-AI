"""Market Making Strategy for QNA Hedge Fund."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import BaseStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


@StrategyRegistry.register
class MarketMakingStrategy(BaseStrategy, RiskMixin):
    name = "market_maker"
    version = "1.0.0"
    description = "Liquidity provision with inventory management"
    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.spread_target = 0.1
        self.inventory_target = 0.0
        self.max_inventory = 0.1
        self.position_size = 0.005
        self.take_profit_pct = 0.05
        self.stop_loss_pct = 0.1
    def required_columns(self) -> list[str]:
        return ["mid_price", "bid_spread", "inventory"]
    def warmup_period(self) -> int:
        return 1
    def generate_signal(self, data: dict) -> dict:
        mid_price = data.get("mid_price", 0)
        bid_spread = data.get("bid_spread", self.spread_target)
        inventory = data.get("inventory", 0)
        if abs(inventory) > self.max_inventory:
            return {"signal": "REDUCE_INVENTORY", "confidence": 1.0, "size": abs(inventory) * 0.5}
        if bid_spread > self.spread_target:
            return {"signal": "WIDER_SPREAD", "confidence": 0.5, "size": self.position_size}
        return {"signal": "PROVIDE_LIQUIDITY", "confidence": 0.6, "size": self.position_size}
