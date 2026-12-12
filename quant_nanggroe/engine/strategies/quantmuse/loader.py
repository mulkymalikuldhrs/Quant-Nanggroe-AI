"""QuantMuse strategy loader for QNA.

Original: ``QuantMuse/data_service/strategies/loader.py:1``
License: MIT

This loader wires QNA-native QuantMuse ports into the live registry without
importing QuantMuse modules directly. It also preserves compatibility imports
for code that expects ``quant_nanggroe.engine.strategies.quantmuse.loader``
to expose ``load_quantmuse_strategies``.
"""
from __future__ import annotations

from typing import List

from quant_nanggroe.engine.strategies.quantmuse.builtin import register_builtin_strategies
from quant_nanggroe.engine.strategies.quantmuse.registry import strategy_registry


def load_quantmuse_strategies() -> List[str]:
    """Load QNA-native QuantMuse strategies into the global registry.

    Returns:
        Sorted list of registered strategy names.
    """
    register_builtin_strategies()
    return strategy_registry.list_strategies()
