"""Execution package: order-sizing, scheduling and cost models.

Public surface:
    * :class:`AlmgrenChriss`        – IS / TWAP / VWAP / adaptive execution
    * :class:`ExecutionParams`      – parameter bundle for one trade
    * :class:`ExecutionResult`      – scheduled-trade result
    * :class:`FundamentalSizer`     – fundamental gate over position size
    * :class:`TradeSchedule`       – immutable schedule container
    * :func:`populate_symbol_profile` / :class:`SymbolProfile`
    * :func:`build_universe` / :class:`Universe`

Fail-closed: every path that lacks data yields an UNKNOWN / zero result
rather than a fabricated number.
"""
from __future__ import annotations

from quant_nanggroe.engine.execution.almgren_chriss import (  # noqa: F401
    AdaptiveStrategy,
    AlmgrenChriss,
    ExecutionParams,
    ExecutionResult,
    FundamentalSizer,
    ISResult,
    TradeSchedule,
    TWAPStrategy,
    VWAPStrategy,
    compute_sl_tp,
    spread_aware_size,
)
from quant_nanggroe.engine.execution.symbol_profile import (  # noqa: F401
    SYMBOL_TRADE_MODE_CLOSE_ONLY,
    SYMBOL_TRADE_MODE_DISABLED,
    SYMBOL_TRADE_MODE_FULL,
    SYMBOL_TRADE_MODE_LONG_ONLY,
    SYMBOL_TRADE_MODE_SHORT_ONLY,
    SymbolProfile,
    get_symbol_spread,
    get_symbol_tick,
    populate_symbol_profile,
)
from quant_nanggroe.engine.execution.universe import (  # noqa: F401
    Universe,
    UniverseBuilder,
    build_universe,
)

__all__ = [
    # alg
    "AlmgrenChriss",
    "ExecutionParams",
    "ExecutionResult",
    "FundamentalSizer",
    "ISResult",
    "TradeSchedule",
    "TWAPStrategy",
    "VWAPStrategy",
    "AdaptiveStrategy",
    "spread_aware_size",
    "compute_sl_tp",
    # profiles
    "SymbolProfile",
    "populate_symbol_profile",
    "get_symbol_spread",
    "get_symbol_tick",
    "SYMBOL_TRADE_MODE_DISABLED",
    "SYMBOL_TRADE_MODE_LONG_ONLY",
    "SYMBOL_TRADE_MODE_SHORT_ONLY",
    "SYMBOL_TRADE_MODE_CLOSE_ONLY",
    "SYMBOL_TRADE_MODE_FULL",
    # universe
    "Universe",
    "UniverseBuilder",
    "build_universe",
]
