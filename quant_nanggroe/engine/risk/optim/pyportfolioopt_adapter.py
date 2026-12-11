"""PyPortfolioOpt adapter for QNA.

Wraps:
- EfficientFrontier
- HRPOpt
- BlackLittermanModel
- DiscreteAllocation

All public methods accept/return QNA-native shapes:
- expected_returns: pd.Series indexed by symbol
- cov_matrix: pd.DataFrame indexed by symbol
- weights: dict[symbol, float]
- prices: pd.DataFrame
"""

from __future__ import annotations

from typing import Dict

import pandas as pd

logger = __name__ + ".pyportfolioopt_adapter"


class PortfolioOptimizationError(Exception):
    """Raised when optimization cannot proceed."""


def _ensure_series(expected):
    if isinstance(expected, pd.DataFrame):
        if expected.shape[1] != 1:
            raise PortfolioOptimizationError("expected_returns must be a Series or single-column DataFrame")
        return expected.iloc[:, 0]
    return expected


def efficient_frontier(
    expected_returns,
    cov_matrix,
    weight_bounds=(0.0, 1.0),
):
    """Max-Sharpe efficient frontier weights."""
    try:
        from pypfopt import EfficientFrontier  # type: ignore
    except ImportError as exc:
        raise PortfolioOptimizationError("pypfopt is not installed") from exc

    er = _ensure_series(expected_returns)
    ef = EfficientFrontier(er, cov_matrix, weight_bounds=weight_bounds)
    raw_weights = ef.max_sharpe()
    return {k: float(v) for k, v in raw_weights.items()}


def hierarchical_risk_parity(cov_matrix):
    """Hierarchical Risk Parity weights."""
    try:
        from pypfopt import HRPOpt  # type: ignore
    except ImportError as exc:
        raise PortfolioOptimizationError("pypfopt is not installed") from exc

    hrp = HRPOpt(cov_matrix)
    raw_weights = hrp.optimize()
    return {k: float(v) for k, v in raw_weights.items()}


def discrete_allocation(
    weights,
    latest_prices,
    total_portfolio_value,
):
    """Allocate integer shares and leftover cash."""
    try:
        from pypfopt import DiscreteAllocation  # type: ignore
    except ImportError as exc:
        raise PortfolioOptimizationError("pypfopt is not installed") from exc

    da = DiscreteAllocation(weights, latest_prices.to_dict(), total_portfolio_value=total_portfolio_value)
    allocation, leftover = da.greedy_portfolio()
    return dict(allocation), {"leftover_cash": float(leftover)}


__all__ = [
    "PortfolioOptimizationError",
    "efficient_frontier",
    "hierarchical_risk_parity",
    "discrete_allocation",
]
