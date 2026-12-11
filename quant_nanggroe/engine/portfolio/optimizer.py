"""Portfolio optimization wrappers with graceful degradation.

Provides a thin adapter over PyPortfolioOpt when available, and returns
honest not-measured results when it is not installed or when the input
is insufficient.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Union

import numpy as np
import pandas as pd

try:
    from pypfopt import (
        CLA,
        BlackLittermanModel,
        EfficientCVaR,
        EfficientFrontier,
        HRPOpt,
        expected_returns,
        risk_models,
    )

    _PYPFOPT_AVAILABLE = True
except Exception:  # pragma: no cover - optional dep
    _PYPFOPT_AVAILABLE = False


class OptimizationError(Exception):
    """Raised when optimization cannot proceed."""


def optimize_portfolio(
    prices: Union[pd.DataFrame, pd.Series, np.ndarray],
    target_return: Optional[float] = None,
    method: str = "hrp",
    risk_free_rate: float = 0.0,
    constraints: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return weights and summary stats for a single-period portfolio build.

    Parameters
    ----------
    prices:
        Price history aligned by column = asset, index = timestamp.
    target_return:
        Required annualized return for methods that need it.
    method:
        One of hrp, ef, bl, cla, cvar.
    risk_free_rate:
        Annualized risk-free rate for Sharpe-based objectives.
    constraints:
        Reserved for sector/position bounds; no-op in this baseline.

    Returns
    -------
    Dict with weights and metadata, or raises OptimizationError.
    """
    if not _PYPFOPT_AVAILABLE:
        raise OptimizationError("pypfopt is not installed; install it to use optimization.")

    df = _to_dataframe(prices)
    if df.shape[1] < 2 or df.shape[0] < 20:
        raise OptimizationError("At least 2 assets and 20 price bars are required.")

    method = method.lower()
    if method == "hrp":
        weights = _hrp(df)
    elif method == "ef":
        if target_return is None:
            raise OptimizationError("target_return is required for EfficientFrontier.")
        weights = _efficient_frontier(df, target_return=target_return, risk_free_rate=risk_free_rate)
    elif method == "bl":
        weights = _black_litterman(df, risk_free_rate=risk_free_rate)
    elif method == "cla":
        weights = _cla(df, risk_free_rate=risk_free_rate)
    elif method == "cvar":
        weights = _efficient_cvar(df, target_return=target_return)
    else:
        raise OptimizationError(f"Unsupported method: {method!r}")

    return {
        "method": method,
        "assets": list(df.columns),
        "weights": {asset: float(weights.get(asset, 0.0)) for asset in df.columns},
        "risk_free_rate": risk_free_rate,
    }


def _to_dataframe(prices: Union[pd.DataFrame, pd.Series, np.ndarray]) -> pd.DataFrame:
    if isinstance(prices, pd.DataFrame):
        return prices.dropna()
    if isinstance(prices, pd.Series):
        return pd.DataFrame(prices.dropna())
    arr = np.asarray(prices, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)
    return pd.DataFrame(arr).dropna()


def _hrp(prices: pd.DataFrame) -> Dict[str, float]:
    S = risk_models.sample_cov(prices, frequency=252)
    hrp = HRPOpt(returns=prices, cov_matrix=S)
    try:
        raw = hrp.optimize()
    except AttributeError as exc:
        if "_LINKAGE_METHODS" in str(exc):
            raise OptimizationError(
                "HRPOpt is incompatible with the installed scipy/pypfopt versions."
            ) from exc
        raise
    return {asset: float(w) for asset, w in raw.items()}


def _efficient_frontier(
    prices: pd.DataFrame,
    target_return: float,
    risk_free_rate: float,
) -> Dict[str, float]:
    mu = expected_returns.mean_historical_return(prices)
    S = risk_models.sample_cov(prices, frequency=252)
    ef = EfficientFrontier(expected_returns=mu, cov_matrix=S, weight_bounds=(0, 1))
    ef.efficient_return(target_return=target_return, market_neutral=False)
    return {asset: float(w) for asset, w in ef.clean_weights().items()}


def _black_litterman(
    prices: pd.DataFrame,
    risk_free_rate: float,
) -> Dict[str, float]:
    mu = expected_returns.mean_historical_return(prices)
    S = risk_models.sample_cov(prices, frequency=252)
    model = BlackLittermanModel(cov_matrix=S, pi=mu, omega=np.diag(np.diag(S)))
    weights = model.bl_weights()
    return {asset: float(w) for asset, w in weights.items()}


def _cla(prices: pd.DataFrame, risk_free_rate: float = 0.0) -> Dict[str, float]:
    mu = expected_returns.mean_historical_return(prices)
    S = risk_models.sample_cov(prices, frequency=252)
    cla = CLA(expected_returns=mu, cov_matrix=S, weight_bounds=(0, 1))
    weights = cla.max_sharpe(risk_free_rate=risk_free_rate)
    return {asset: float(w) for asset, w in weights.items()}


def _efficient_cvar(
    prices: pd.DataFrame,
    target_return: Optional[float] = None,
) -> Dict[str, float]:
    mu = expected_returns.mean_historical_return(prices)
    ef = EfficientCVaR(expected_returns=mu, prices=prices)
    if target_return is not None:
        ef.efficient_return(target_return=target_return)
    else:
        ef.min_cvar()
    return {asset: float(w) for asset, w in ef.clean_weights().items()}
