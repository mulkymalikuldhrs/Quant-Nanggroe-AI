"""Expected returns estimation: mean historical, EWMA, and CAPM-style.

Provides three expected return estimators from a returns panel plus
optional market series.

Invariants:
- EWMA weights sum to 1 and put more weight on recent rows
- CAPM with beta=1 and equal returns equals the market return
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd


def mean_historical_return(returns: pd.DataFrame) -> pd.Series:
    """Compute mean historical returns for each asset.
    
    Args:
        returns: DataFrame of returns (rows=time, cols=assets)
        
    Returns:
        Series of mean returns indexed by asset
        
    Invariant: Simple arithmetic mean of each column.
    """
    if returns.empty:
        raise ValueError("Returns panel cannot be empty")
    return returns.mean()


def ewma_return(
    returns: pd.DataFrame,
    span: Optional[int] = None,
    halflife: Optional[float] = None,
    alpha: Optional[float] = None,
) -> pd.Series:
    """Exponentially Weighted Moving Average expected returns.
    
    More weight on recent observations. Exactly one of span, halflife, or alpha
    must be provided.
    
    Args:
        returns: DataFrame of returns (rows=time, cols=assets)
        span: Span for EWMA (converts to alpha = 2/(span+1))
        halflife: Half-life for EWMA
        alpha: Direct smoothing factor in (0, 1]
        
    Returns:
        Series of EWMA returns indexed by asset
        
    Invariants:
    - Weights sum to 1 (within numerical precision)
    - More recent rows get strictly more weight than older rows (for alpha > 0)
    """
    if returns.empty:
        raise ValueError("Returns panel cannot be empty")
    
    # Validate exactly one parameter provided
    params = [p for p in [span, halflife, alpha] if p is not None]
    if len(params) != 1:
        raise ValueError("Exactly one of span, halflife, or alpha must be provided")
    
    n = len(returns)
    
    if span is not None:
        if span <= 0:
            raise ValueError("span must be positive")
        alpha_val = 2.0 / (span + 1.0)
    elif halflife is not None:
        if halflife <= 0:
            raise ValueError("halflife must be positive")
        alpha_val = 1.0 - np.exp(np.log(0.5) / halflife)
    else:  # alpha is not None
        if not (0 < alpha <= 1):
            raise ValueError("alpha must be in (0, 1]")
        alpha_val = alpha
    
    # Compute EWMA weights (most recent gets highest weight)
    # pandas ewm uses adjust=True by default which normalizes weights
    ewm = returns.ewm(alpha=alpha_val, adjust=True)
    ewma_result = ewm.mean().iloc[-1]  # Last row has the final EWMA estimate
    
    return ewma_result


def ewma_weights(
    n: int,
    span: Optional[int] = None,
    halflife: Optional[float] = None,
    alpha: Optional[float] = None,
) -> np.ndarray:
    """Get the explicit EWMA weights for inspection/testing.
    
    Args:
        n: Number of observations
        span: Span for EWMA
        halflife: Half-life for EWMA
        alpha: Direct smoothing factor
        
    Returns:
        Array of weights (length n, sum to 1, increasing for recent)
    """
    params = [p for p in [span, halflife, alpha] if p is not None]
    if len(params) != 1:
        raise ValueError("Exactly one of span, halflife, or alpha must be provided")
    
    if span is not None:
        alpha_val = 2.0 / (span + 1.0)
    elif halflife is not None:
        alpha_val = 1.0 - np.exp(np.log(0.5) / halflife)
    else:
        alpha_val = alpha
    
    # Weights for adjust=True (normalized)
    # Weight for observation i (0=oldest, n-1=newest) is proportional to alpha*(1-alpha)^(n-1-i)
    raw_weights = np.array([alpha_val * (1 - alpha_val) ** (n - 1 - i) for i in range(n)])
    weights = raw_weights / raw_weights.sum()
    
    return weights


def capm_expected_return(
    returns: pd.DataFrame,
    market_returns: pd.Series,
    risk_free_rate: float = 0.0,
) -> pd.Series:
    """CAPM-style expected returns: Rf + beta * (Rm - Rf).
    
    Estimates beta for each asset via OLS regression against market returns.
    
    Args:
        returns: DataFrame of asset returns (rows=time, cols=assets)
        market_returns: Series of market returns (same index as returns)
        risk_free_rate: Risk-free rate (default 0.0)
        
    Returns:
        Series of CAPM expected returns indexed by asset
        
    Invariant: If beta=1 and asset returns equal market returns,
    then CAPM expected return = market return.
    """
    if returns.empty:
        raise ValueError("Returns panel cannot be empty")
    if market_returns.empty:
        raise ValueError("Market returns cannot be empty")
    
    # Align indices
    common_idx = returns.index.intersection(market_returns.index)
    if len(common_idx) < 2:
        raise ValueError("Need at least 2 common observations")
    
    returns_aligned = returns.loc[common_idx]
    market_aligned = market_returns.loc[common_idx]
    
    # Market excess return
    market_excess = market_aligned - risk_free_rate
    market_var = market_excess.var()
    
    if market_var <= 0:
        # Market has no variance, fall back to mean historical
        return mean_historical_return(returns)
    
    results = {}
    for asset in returns.columns:
        asset_excess = returns_aligned[asset] - risk_free_rate
        # Beta = Cov(asset, market) / Var(market)
        beta = asset_excess.cov(market_excess) / market_var
        # CAPM: Rf + beta * E[Rm - Rf]
        expected_market_excess = market_excess.mean()
        capm_return = risk_free_rate + beta * expected_market_excess
        results[asset] = capm_return
    
    return pd.Series(results, name="capm_expected_return")


def expected_returns_estimator(
    returns: pd.DataFrame,
    method: str = "mean_historical",
    market_returns: Optional[pd.Series] = None,
    risk_free_rate: float = 0.0,
    **kwargs,
) -> pd.Series:
    """Unified expected returns estimation entry point.
    
    Args:
        returns: Returns panel DataFrame
        method: One of "mean_historical", "ewma", "capm"
        market_returns: Required for "capm" method
        risk_free_rate: Risk-free rate for CAPM
        **kwargs: Additional args (span, halflife, alpha for EWMA)
        
    Returns:
        Series of expected returns indexed by asset
    """
    if method == "mean_historical":
        return mean_historical_return(returns)
    elif method == "ewma":
        return ewma_return(returns, **kwargs)
    elif method == "capm":
        if market_returns is None:
            raise ValueError("market_returns required for CAPM method")
        return capm_expected_return(returns, market_returns, risk_free_rate)
    else:
        raise ValueError(f"Unknown method: {method}")


__all__ = [
    "mean_historical_return",
    "ewma_return",
    "ewma_weights",
    "capm_expected_return",
    "expected_returns_estimator",
]