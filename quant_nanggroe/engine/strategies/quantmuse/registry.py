"""QNA-native port of QuantMuse ``StrategyRegistry``.

Original: ``QuantMuse/data_service/strategies/strategy_registry.py:1``
License: MIT
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Type

from quant_nanggroe.engine.strategies.quantmuse.base import StrategyBase


class StrategyRegistry:
    """Registry for managing trading strategies.

    Ported from QuantMuse ``StrategyRegistry`` in
    ``QuantMuse/data_service/strategies/strategy_registry.py:5``.
    """

    def __init__(self) -> None:
        self._strategies: Dict[str, Type[StrategyBase]] = {}
        self._instances: Dict[str, StrategyBase] = {}
        self.logger = logging.getLogger(__name__)

    def register_strategy(
        self, strategy_class: Type[StrategyBase], strategy_name: Optional[str] = None
    ) -> str:
        """Register a strategy class."""
        if not issubclass(strategy_class, StrategyBase):
            raise ValueError("Strategy class must inherit from StrategyBase")

        name = strategy_name or strategy_class.__name__

        if name in self._strategies:
            self.logger.warning("Strategy %s already registered, overwriting", name)

        self._strategies[name] = strategy_class
        self.logger.info("Strategy %s registered successfully", name)
        return name

    def register_instance(
        self, strategy_instance: StrategyBase, strategy_name: Optional[str] = None
    ) -> str:
        """Register a strategy instance."""
        if not isinstance(strategy_instance, StrategyBase):
            raise ValueError("Strategy instance must inherit from StrategyBase")

        name = strategy_name or strategy_instance.name

        if name in self._instances:
            self.logger.warning(
                "Strategy instance %s already registered, overwriting", name
            )

        self._instances[name] = strategy_instance
        self.logger.info("Strategy instance %s registered successfully", name)
        return name

    def create_strategy(
        self, strategy_name: str, parameters: Optional[Dict[str, Any]] = None
    ) -> StrategyBase:
        """Create a strategy instance from a registered strategy class."""
        if strategy_name not in self._strategies:
            raise ValueError(f"Strategy {strategy_name} not found")

        strategy_class = self._strategies[strategy_name]
        strategy_instance = strategy_class()
        if parameters:
            strategy_instance.set_parameters(parameters)
        return strategy_instance

    def get_strategy(self, strategy_name: str) -> StrategyBase:
        """Get a registered strategy instance by name."""
        if strategy_name in self._instances:
            return self._instances[strategy_name]
        if strategy_name in self._strategies:
            return self.create_strategy(strategy_name)
        raise ValueError(f"Strategy {strategy_name} not found")

    def list_strategies(self) -> List[str]:
        """List all registered strategy names."""
        return list(self._strategies.keys())

    def list_instances(self) -> List[str]:
        """List all registered strategy instance names."""
        return list(self._instances.keys())

    def get_strategy_info(self, strategy_name: str) -> Dict[str, Any]:
        """Get parameter info for a registered strategy."""
        if strategy_name in self._strategies:
            instance = self.create_strategy(strategy_name)
            return instance.get_parameter_info()
        if strategy_name in self._instances:
            return self._instances[strategy_name].get_parameter_info()
        raise ValueError(f"Strategy {strategy_name} not found")

    def remove_strategy(self, strategy_name: str) -> None:
        """Remove a strategy from registry."""
        removed = False
        if strategy_name in self._strategies:
            del self._strategies[strategy_name]
            removed = True
        if strategy_name in self._instances:
            del self._instances[strategy_name]
            removed = True
        if removed:
            self.logger.info("Strategy instance %s removed from registry", strategy_name)

    def clear(self) -> None:
        """Clear all registered strategies."""
        self._strategies.clear()
        self._instances.clear()
        self.logger.info("All strategies cleared from registry")

    def __contains__(self, strategy_name: str) -> bool:
        """Check if strategy is registered."""
        return strategy_name in self._strategies or strategy_name in self._instances

    def __len__(self) -> int:
        """Number of registered strategies."""
        return len(self._strategies) + len(self._instances)


# Global registry instance compatible with QuantMuse imports.
strategy_registry = StrategyRegistry()
