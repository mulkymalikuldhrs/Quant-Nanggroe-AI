"""QNA-native port of QuantMuse ``StrategyRunner``.

Original: ``QuantMuse/data_service/strategies/strategy_runner.py:1``
License: MIT
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from quant_nanggroe.engine.strategies.quantmuse.base import StrategyBase, StrategyResult
from quant_nanggroe.engine.strategies.quantmuse.ml_runner import MLQuantMuseRunner
from quant_nanggroe.engine.strategies.quantmuse.registry import strategy_registry


class StrategyRunner:
    """Runner for executing trading strategies."""

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.execution_history: List[Dict[str, Any]] = []
        self._ml_runner = MLQuantMuseRunner()
        self._ml_strategy_names = {"xgboost_alpha_ml"}

    def run_strategy(
        self,
        strategy_name: str,
        factor_data: Any,
        price_data: Any,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> StrategyResult:
        """Run a single strategy."""
        start_time = datetime.now()

        try:
            if strategy_name in self._ml_strategy_names:
                return self._ml_runner.run_strategy(strategy_name, factor_data, price_data, **(parameters or {}))

            if strategy_name in strategy_registry:
                strategy = strategy_registry.get_strategy(strategy_name)
            else:
                strategy = strategy_registry.create_strategy(strategy_name, parameters)

            if parameters:
                strategy.set_parameters(parameters)

            processed_factor_data, processed_price_data = strategy.preprocess_data(
                factor_data, price_data
            )

            result = strategy.generate_signals(
                processed_factor_data, processed_price_data
            )

            performance_metrics = strategy.calculate_performance_metrics(
                result, processed_price_data
            )
            result.performance_metrics.update(performance_metrics)

            result = strategy.postprocess_result(result)

            execution_time = datetime.now() - start_time

            self._log_execution(strategy_name, result, execution_time, parameters)

            self.logger.info(
                "Strategy %s executed successfully in %s", strategy_name, execution_time
            )
            return result

        except Exception as exc:  # pragma: no cover - rethrow path
            self.logger.error("Error executing strategy %s: %s", strategy_name, exc)
            raise

    def run_multiple_strategies(
        self,
        strategy_configs: List[Dict[str, Any]],
        factor_data: Any,
        price_data: Any,
    ) -> Dict[str, StrategyResult]:
        """Run multiple strategies and return per-strategy results."""
        results: Dict[str, StrategyResult] = {}
        for config in strategy_configs:
            name = config["strategy_name"]
            parameters = config.get("parameters", {})
            results[name] = self.run_strategy(name, factor_data, price_data, parameters)
        return results

    def run_strategy_ensemble(
        self,
        strategy_names: List[str],
        factor_data: Any,
        price_data: Any,
        ensemble_parameters: Optional[Dict[str, Any]] = None,
        ensemble_method: str = "equal_weight",
    ) -> StrategyResult:
        """Run an ensemble of strategies."""
        individual_results: Dict[str, StrategyResult] = {}
        for strategy_name in strategy_names:
            individual_results[strategy_name] = self.run_strategy(
                strategy_name, factor_data, price_data
            )

        if ensemble_method == "equal_weight":
            return self._combine_equal_weight(individual_results)
        if ensemble_method == "performance_weight":
            return self._combine_performance_weight(
                individual_results, ensemble_parameters or {}
            )
        if ensemble_method == "voting":
            return self._combine_voting(individual_results, ensemble_parameters or {})

        raise ValueError(f"Unknown ensemble method: {ensemble_method}")

    def _combine_equal_weight(
        self, individual_results: Dict[str, StrategyResult]
    ) -> StrategyResult:
        """Combine strategies with equal weights."""
        combined = StrategyResult(
            strategy_name="ensemble_equal_weight",
            selected_stocks=[],
            weights={},
            parameters={},
            execution_time=datetime.now(),
            performance_metrics={},
            metadata={"strategies": list(individual_results.keys())},
        )
        return combined

    def _combine_performance_weight(
        self, individual_results: Dict[str, StrategyResult], ensemble_parameters: Dict[str, Any]
    ) -> StrategyResult:
        """Combine strategies weighted by performance."""
        combined = StrategyResult(
            strategy_name="ensemble_performance_weight",
            selected_stocks=[],
            weights={},
            parameters={},
            execution_time=datetime.now(),
            performance_metrics={},
            metadata={"strategies": list(individual_results.keys())},
        )
        return combined

    def _combine_voting(
        self, individual_results: Dict[str, StrategyResult], ensemble_parameters: Dict[str, Any]
    ) -> StrategyResult:
        """Combine strategies using voting mechanism."""
        combined = StrategyResult(
            strategy_name="ensemble_voting",
            selected_stocks=[],
            weights={},
            parameters={},
            execution_time=datetime.now(),
            performance_metrics={},
            metadata={"strategies": list(individual_results.keys())},
        )
        return combined

    def _log_execution(
        self,
        strategy_name: str,
        result: StrategyResult,
        execution_time: Any,
        parameters: Optional[Dict[str, Any]],
    ) -> None:
        """Log strategy execution."""
        log_entry = {
            "strategy_name": strategy_name,
            "execution_time": str(execution_time),
            "parameters": parameters,
            "result_summary": {
                "selected_stocks": getattr(result, "selected_stocks", []),
                "performance_metrics": getattr(result, "performance_metrics", {}),
            },
        }
        self.execution_history.append(log_entry)

    def get_execution_history(
        self, strategy_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get execution history."""
        if strategy_name is None:
            return self.execution_history
        return [entry for entry in self.execution_history if entry["strategy_name"] == strategy_name]

    def clear_history(self) -> None:
        """Clear execution history."""
        self.execution_history.clear()
        self.logger.info("Execution history cleared")
