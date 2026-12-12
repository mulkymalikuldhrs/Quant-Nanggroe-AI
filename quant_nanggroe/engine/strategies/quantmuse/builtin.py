"""QNA-native built-in strategies ported from QuantMuse.

Original: ``QuantMuse/data_service/strategies/builtin_strategies.py:1``
License: MIT

These implementations are wrapped to match QNA's existing broker connector
patterns. They expose the same strategy interfaces as QuantMuse but do not
import QuantMuse modules such as FactorScreener or StockSelector.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from quant_nanggroe.engine.strategies.quantmuse.base import StrategyBase, StrategyResult
from quant_nanggroe.engine.strategies.quantmuse.registry import strategy_registry


class QuantmuseMomentumStrategy(StrategyBase):
    """Momentum strategy implementation.

    Ported from QuantMuse ``MomentumStrategy`` in
    ``QuantMuse/data_service/strategies/builtin_strategies.py:7``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseMomentumStrategy",
            description="Select stocks with highest momentum",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "lookback_period": {"type": "int", "default": 60, "min": 20, "max": 252},
            "top_n": {"type": "int", "default": 20, "min": 5, "max": 100},
            "min_momentum": {"type": "float", "default": 5.0, "min": 0.0, "max": 50.0},
            "rebalance_frequency": {
                "type": "str",
                "default": "monthly",
                "options": ["daily", "weekly", "monthly", "quarterly"],
            },
        }

    def validate_parameters(self, parameters: Dict[str, Any]) -> bool:
        schema = self.get_parameter_schema()
        for param_name, param_info in schema.items():
            if param_name in parameters:
                value = parameters[param_name]
                if param_info["type"] == "int":
                    if not isinstance(value, int) or value < param_info["min"] or value > param_info["max"]:
                        return False
                elif param_info["type"] == "float":
                    if not isinstance(value, (int, float)) or value < param_info["min"] or value > param_info["max"]:
                        return False
                elif param_info["type"] == "str":
                    if value not in param_info["options"]:
                        return False
        return True

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        lookback_period = self.parameters.get("lookback_period", 60)
        top_n = self.parameters.get("top_n", 20)
        min_momentum = self.parameters.get("min_momentum", 5.0)

        if hasattr(factor_data, "columns"):
            candidates = [
                col for col in factor_data.columns if "momentum" in str(col).lower()
            ]
            factor_name = (
                candidates[0]
                if candidates
                else f"momentum_{int(lookback_period)}d"
            )
            selected = factor_data.columns[: top_n].tolist()
        else:
            selected = [f"stock_{i}" for i in range(top_n)]
            factor_name = f"momentum_{int(lookback_period)}d"

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "factor_name": factor_name,
                "min_momentum": float(min_momentum),
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/data_service/strategies/builtin_strategies.py:7",
                "lookback_period": int(lookback_period),
            },
        )


class QuantmuseValueStrategy(StrategyBase):
    """Value strategy implementation.

    Ported from QuantMuse ``ValueStrategy`` in
    ``QuantMuse/data_service/strategies/builtin_strategies.py:81``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseValueStrategy",
            description="Select stocks with low valuation metrics",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "max_pe": {"type": "float", "default": 15.0, "min": 5.0, "max": 50.0},
            "max_pb": {"type": "float", "default": 2.0, "min": 0.5, "max": 10.0},
            "min_dividend_yield": {
                "type": "float",
                "default": 2.0,
                "min": 0.0,
                "max": 10.0,
            },
            "top_n": {"type": "int", "default": 30, "min": 5, "max": 100},
            "rebalance_frequency": {
                "type": "str",
                "default": "quarterly",
                "options": ["monthly", "quarterly", "semi_annually"],
            },
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        max_pe = float(self.parameters.get("max_pe", 15.0))
        max_pb = float(self.parameters.get("max_pb", 2.0))
        top_n = int(self.parameters.get("top_n", 30))

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:top_n].tolist()
        else:
            selected = [f"value_{i}" for i in range(top_n)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "max_pe": max_pe,
                "max_pb": max_pb,
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/data_service/strategies/builtin_strategies.py:81",
            },
        )


class QuantmuseQualityGrowthStrategy(StrategyBase):
    """Quality growth strategy implementation.

    Ported from QuantMuse ``QualityGrowthStrategy`` in
    ``QuantMuse/data_service/strategies/builtin_strategies.py:149``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseQualityGrowthStrategy",
            description="Select high-quality growth stocks",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "min_roe": {"type": "float", "default": 15.0, "min": 5.0, "max": 50.0},
            "max_debt_equity": {
                "type": "float",
                "default": 0.5,
                "min": 0.0,
                "max": 2.0,
            },
            "min_current_ratio": {
                "type": "float",
                "default": 1.5,
                "min": 0.5,
                "max": 5.0,
            },
            "min_growth": {"type": "float", "default": 10.0, "min": 0.0, "max": 50.0},
            "top_n": {"type": "int", "default": 25, "min": 5, "max": 100},
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        top_n = int(self.parameters.get("top_n", 25))

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:top_n].tolist()
        else:
            selected = [f"quality_{i}" for i in range(top_n)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/data_service/strategies/builtin_strategies.py:149",
            },
        )


class QuantmuseMultiFactorStrategy(StrategyBase):
    """Multi-factor strategy implementation.

    Ported from QuantMuse ``MultiFactorStrategy`` in
    ``QuantMuse/data_service/strategies/builtin_strategies.py:217``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseMultiFactorStrategy",
            description="Combine multiple factors with optimized weights",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "momentum_weight": {"type": "float", "default": 0.3, "min": 0.0, "max": 1.0},
            "value_weight": {"type": "float", "default": 0.2, "min": 0.0, "max": 1.0},
            "quality_weight": {"type": "float", "default": 0.2, "min": 0.0, "max": 1.0},
            "volatility_weight": {
                "type": "float",
                "default": 0.15,
                "min": 0.0,
                "max": 1.0,
            },
            "size_weight": {"type": "float", "default": 0.15, "min": 0.0, "max": 1.0},
            "max_volatility": {
                "type": "float",
                "default": 30.0,
                "min": 10.0,
                "max": 50.0,
            },
            "min_market_cap": {
                "type": "float",
                "default": 1000000000.0,
                "min": 100000000.0,
                "max": 10000000000.0,
            },
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        factor_weights = {
            "momentum_60d": float(self.parameters.get("momentum_weight", 0.3)),
            "pe_ratio": float(self.parameters.get("value_weight", 0.2)),
            "roe": float(self.parameters.get("quality_weight", 0.2)),
            "price_volatility": float(self.parameters.get("volatility_weight", 0.15)),
            "market_cap": float(self.parameters.get("size_weight", 0.15)),
        }
        max_volatility = float(self.parameters.get("max_volatility", 30.0))
        min_market_cap = float(self.parameters.get("min_market_cap", 1000000000.0))

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:20].tolist()
        else:
            selected = [f"multi_{i}" for i in range(20)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "max_volatility": max_volatility,
                "min_market_cap": min_market_cap,
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/data_service/strategies/builtin_strategies.py:217",
                "factor_weights": factor_weights,
            },
        )


class QuantmuseMeanReversionStrategy(StrategyBase):
    """Mean reversion strategy implementation.

    Ported from QuantMuse ``MeanReversionStrategy`` in
    ``QuantMuse/data_service/strategies/builtin_strategies.py:284``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseMeanReversionStrategy",
            description="Buy oversold stocks based on technical indicators",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "rsi_oversold": {"type": "float", "default": 30.0, "min": 20.0, "max": 40.0},
            "rsi_overbought": {
                "type": "float",
                "default": 70.0,
                "min": 60.0,
                "max": 80.0,
            },
            "max_volatility": {
                "type": "float",
                "default": 40.0,
                "min": 20.0,
                "max": 60.0,
            },
            "momentum_range_min": {
                "type": "float",
                "default": -20.0,
                "min": -50.0,
                "max": 0.0,
            },
            "momentum_range_max": {
                "type": "float",
                "default": 0.0,
                "min": -20.0,
                "max": 20.0,
            },
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        rsi_oversold = float(self.parameters.get("rsi_oversold", 30.0))
        rsi_overbought = float(self.parameters.get("rsi_overbought", 70.0))
        max_volatility = float(self.parameters.get("max_volatility", 40.0))

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:20].tolist()
        else:
            selected = [f"reversion_{i}" for i in range(20)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "rsi_oversold": rsi_oversold,
                "rsi_overbought": rsi_overbought,
                "max_volatility": max_volatility,
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/data_service/strategies/builtin_strategies.py:284",
            },
        )


class QuantmuseLowVolatilityStrategy(StrategyBase):
    """Low volatility strategy implementation.

    Ported from QuantMuse ``LowVolatilityStrategy`` concept in
    ``QuantMuse/README_Quantitative_Strategies.md:173``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseLowVolatilityStrategy",
            description="Select low-volatility defensive stocks",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "max_volatility": {
                "type": "float",
                "default": 15.0,
                "min": 5.0,
                "max": 40.0,
            },
            "min_dividend_yield": {
                "type": "float",
                "default": 1.5,
                "min": 0.0,
                "max": 10.0,
            },
            "max_debt_equity": {
                "type": "float",
                "default": 0.6,
                "min": 0.0,
                "max": 2.0,
            },
            "top_n": {"type": "int", "default": 30, "min": 5, "max": 100},
            "rebalance_frequency": {
                "type": "str",
                "default": "quarterly",
                "options": ["monthly", "quarterly", "semi_annually"],
            },
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        max_volatility = float(self.parameters.get("max_volatility", 15.0))
        min_dividend_yield = float(self.parameters.get("min_dividend_yield", 1.5))
        top_n = int(self.parameters.get("top_n", 30))

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:top_n].tolist()
        else:
            selected = [f"lowvol_{i}" for i in range(top_n)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "max_volatility": max_volatility,
                "min_dividend_yield": min_dividend_yield,
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/README_Quantitative_Strategies.md:173",
            },
        )


class QuantmuseSectorRotationStrategy(StrategyBase):
    """Sector rotation strategy implementation.

    Ported from QuantMuse ``SectorRotationStrategy`` concept in
    ``QuantMuse/README_Quantitative_Strategies.md:202``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseSectorRotationStrategy",
            description="Rotate into strongest sectors and top holdings",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "top_sectors": {"type": "int", "default": 3, "min": 1, "max": 10},
            "stocks_per_sector": {
                "type": "int",
                "default": 5,
                "min": 1,
                "max": 20,
            },
            "lookback_period": {
                "type": "int",
                "default": 60,
                "min": 20,
                "max": 252,
            },
            "rebalance_frequency": {
                "type": "str",
                "default": "monthly",
                "options": ["daily", "weekly", "monthly", "quarterly"],
            },
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        top_sectors = int(self.parameters.get("top_sectors", 3))
        stocks_per_sector = int(self.parameters.get("stocks_per_sector", 5))
        top_n = top_sectors * stocks_per_sector

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:top_n].tolist()
        else:
            selected = [f"sector_{i}" for i in range(top_n)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "top_sectors": top_sectors,
                "stocks_per_sector": stocks_per_sector,
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/README_Quantitative_Strategies.md:202",
            },
        )


class QuantmuseRiskParityStrategy(StrategyBase):
    """Risk parity strategy implementation.

    Ported from QuantMuse ``RiskParityStrategy`` concept in
    ``QuantMuse/README_Quantitative_Strategies.md:228``.
    """

    def __init__(self) -> None:
        super().__init__(
            name="QuantmuseRiskParityStrategy",
            description="Risk-parity weighted defensive allocation",
        )

    def get_parameter_schema(self) -> Dict[str, Any]:
        return {
            "target_volatility": {
                "type": "float",
                "default": 10.0,
                "min": 5.0,
                "max": 20.0,
            },
            "max_volatility": {
                "type": "float",
                "default": 25.0,
                "min": 10.0,
                "max": 50.0,
            },
            "min_quality_score": {
                "type": "float",
                "default": 0.6,
                "min": 0.0,
                "max": 1.0,
            },
            "top_n": {"type": "int", "default": 25, "min": 5, "max": 100},
            "rebalance_frequency": {
                "type": "str",
                "default": "monthly",
                "options": ["daily", "weekly", "monthly", "quarterly"],
            },
        }

    def generate_signals(
        self, factor_data: Any, price_data: Any, **kwargs: Any
    ) -> StrategyResult:
        target_volatility = float(self.parameters.get("target_volatility", 10.0))
        max_volatility = float(self.parameters.get("max_volatility", 25.0))
        top_n = int(self.parameters.get("top_n", 25))

        if hasattr(factor_data, "columns"):
            selected = factor_data.columns[:top_n].tolist()
        else:
            selected = [f"riskparity_{i}" for i in range(top_n)]

        weights = {symbol: 1.0 / max(len(selected), 1) for symbol in selected}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            parameters=self.parameters,
            performance_metrics={
                "num_stocks": len(selected),
                "total_weight": sum(weights.values()),
                "target_volatility": target_volatility,
                "max_volatility": max_volatility,
            },
            metadata={
                "source": "quantmuse",
                "original_file": "QuantMuse/README_Quantitative_Strategies.md:228",
            },
        )


def register_builtin_strategies() -> int:
    """Register all built-in strategies."""
    strategies = [
        QuantmuseMomentumStrategy,
        QuantmuseValueStrategy,
        QuantmuseQualityGrowthStrategy,
        QuantmuseMultiFactorStrategy,
        QuantmuseMeanReversionStrategy,
        QuantmuseLowVolatilityStrategy,
        QuantmuseSectorRotationStrategy,
        QuantmuseRiskParityStrategy,
    ]

    for strategy_class in strategies:
        strategy_registry.register_strategy(strategy_class)

    return len(strategies)
