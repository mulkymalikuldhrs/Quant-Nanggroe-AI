"""ML-augmented strategy runner for QNA.

Extends the QuantMuse runner with a dedicated path for ML strategies.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from quant_nanggroe.engine.strategies.ml.strategies import XGBoostAlphaMLStrategy
from quant_nanggroe.engine.strategies.ml.strategy_runner import MLStrategyRunner
from quant_nanggroe.engine.strategies.quantmuse.base import StrategyBase, StrategyResult
from quant_nanggroe.engine.strategies.quantmuse.registry import strategy_registry
from quant_nanggroe.engine.strategies.registry import StrategyRegistry as LiveStrategyRegistry

logger = logging.getLogger(__name__)


class MLQuantMuseRunner:
    """Thin adapter that routes ML strategies to ``MLStrategyRunner``."""

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.runner = MLStrategyRunner(model=None)
        self.execution_history: List[Dict[str, Any]] = []

    def run_strategy(self, strategy_name: str, factor_data: Any, price_data: Any, **kwargs) -> StrategyResult:
        start_time = datetime.now()
        strategy = LiveStrategyRegistry.create(strategy_name)
        if strategy is None or not isinstance(strategy, XGBoostAlphaMLStrategy):
            raise ValueError(f"MLQuantMuseRunner only supports registered ML strategies, got {strategy_name}")
        combined = {}
        if isinstance(factor_data, dict):
            combined.update(factor_data)
        if isinstance(price_data, dict):
            combined.update(price_data)
        asset_ids = [str(x) for x in range(len(next(iter(combined.values()), [])))]
        result = self.runner.run(combined, asset_ids=asset_ids, **kwargs)
        execution_time = datetime.now() - start_time
        self.logger.info("ML strategy %s executed in %s", strategy_name, execution_time)
        return StrategyResult(
            strategy_name=result.strategy_name,
            selected_stocks=result.selected_assets,
            weights=result.weights,
            parameters=result.signals,
            execution_time=result.execution_time,
            performance_metrics=result.performance_metrics,
            metadata=result.metadata,
        )

    def run_multiple_strategies(self, strategy_configs: List[Dict[str, Any]], factor_data: Any, price_data: Any) -> Dict[str, StrategyResult]:
        results = {}
        for config in strategy_configs:
            name = config["strategy_name"]
            results[name] = self.run_strategy(name, factor_data, price_data, **config.get("parameters", {}))
        return results
