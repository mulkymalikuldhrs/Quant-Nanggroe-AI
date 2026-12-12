"""QNA-native port of QuantMuse ``StrategyBase``.

Original: ``QuantMuse/data_service/strategies/strategy_base.py:1``
License: MIT
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


@dataclass
class StrategyResult:
    """Strategy execution result container."""
    strategy_name: str
    selected_stocks: list[str] = field(default_factory=list)
    weights: Dict[str, float] = field(default_factory=dict)
    parameters: Dict[str, Any] = field(default_factory=dict)
    execution_time: Optional[datetime] = None
    performance_metrics: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class StrategyBase(ABC):
    """Abstract base class for trading strategies.

    Ported from QuantMuse ``StrategyBase`` in
    ``QuantMuse/data_service/strategies/strategy_base.py:19``.
    """

    def __init__(self, name: str, description: str = "") -> None:
        self.name = name
        self.description = description
        self.logger = logging.getLogger(f"strategy.{name}")
        self.parameters: Dict[str, Any] = {}
        self.metadata: Dict[str, Any] = {}

    @abstractmethod
    def generate_signals(
        self,
        factor_data: Any,
        price_data: Any,
        **kwargs: Any,
    ) -> StrategyResult:
        """Generate trading signals based on strategy logic."""
        raise NotImplementedError

    def validate_parameters(self, parameters: Dict[str, Any]) -> bool:
        """Validate strategy parameters."""
        return True

    def set_parameters(self, parameters: Dict[str, Any]) -> None:
        """Set strategy parameters."""
        if self.validate_parameters(parameters):
            self.parameters.update(parameters)
            self.logger.info("Parameters updated: %s", parameters)
        else:
            raise ValueError(f"Invalid parameters for strategy {self.name}")

    def get_parameter_info(self) -> Dict[str, Any]:
        """Get parameter information for the strategy."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "parameter_schema": self.get_parameter_schema(),
        }

    def get_parameter_schema(self) -> Dict[str, Any]:
        """Get parameter schema for validation."""
        return {}

    def preprocess_data(self, factor_data: Any, price_data: Any) -> tuple:
        """Preprocess data for strategy execution."""
        return factor_data, price_data

    def postprocess_result(self, result: StrategyResult) -> StrategyResult:
        """Postprocess strategy result."""
        return result

    def calculate_performance_metrics(
        self, result: StrategyResult, price_data: Any
    ) -> Dict[str, float]:
        """Calculate performance metrics for strategy result."""
        return {
            "num_stocks": len(result.selected_stocks),
            "total_weight": sum(result.weights.values()),
            "max_weight": max(result.weights.values()) if result.weights else 0.0,
            "min_weight": min(result.weights.values()) if result.weights else 0.0,
        }

    def __str__(self) -> str:
        return f"Strategy({self.name})"

    def __repr__(self) -> str:
        return f"Strategy({self.name}, params={self.parameters})"
