"""QuantMuse strategy framework import for QNA.

Provenance: imported from QuantMuse (`QuantMuse/data_service/strategies`)
License: MIT (permissive)
Original files:
- strategy_base.py:1
- strategy_registry.py:1
- strategy_runner.py:1
- builtin_strategies.py:1

This package ports the interface contracts into QNA-native wrappers so they
match QNA's ``@StrategyRegistry.register`` pattern without pulling in QuantMuse
dependencies such as FactorScreener/StockSelector.
"""
