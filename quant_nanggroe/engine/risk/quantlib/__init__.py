"""QNA-native wrappers around pure risk math imported from Vibe-Trading.

Provenance: ``Vibe-Trading/agent/src/quantlib/risk.py`` (MIT).
Only the pure-math functions are copied; no broker/connector/order_guard code.
"""

from __future__ import annotations

from quant_nanggroe.engine.risk.quantlib.drawdown import (
    drawdown_distribution_analysis,
    drawdown_series,
    max_drawdown_analysis,
    pain_index,
    ulcer_index,
)
from quant_nanggroe.engine.risk.quantlib.evt import fit_gpd_tail
from quant_nanggroe.engine.risk.quantlib.simulation import (
    analyze_mc_results,
    monte_carlo_gbm,
)
from quant_nanggroe.engine.risk.quantlib.var import (
    historical_cvar,
    historical_var,
    parametric_var,
)

__all__ = [
    "historical_var",
    "parametric_var",
    "historical_cvar",
    "drawdown_series",
    "max_drawdown_analysis",
    "drawdown_distribution_analysis",
    "ulcer_index",
    "pain_index",
    "monte_carlo_gbm",
    "analyze_mc_results",
    "fit_gpd_tail",
]
