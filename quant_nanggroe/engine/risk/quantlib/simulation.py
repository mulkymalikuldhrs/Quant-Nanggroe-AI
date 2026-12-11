"""QNA-native Monte Carlo simulation and result analysis.

Source: Vibe-Trading/agent/src/quantlib/risk.py:520-618
MIT License.
"""

from __future__ import annotations

import numpy as np

from quant_nanggroe.engine.risk.quantlib.var import (
    _validate_confidence,
    historical_cvar,
    historical_var,
)


def monte_carlo_gbm(
    s0: float,
    mu: float,
    sigma: float,
    n_steps: int = 252,
    n_paths: int = 10_000,
    *,
    seed: int | None = None,
    steps_per_year: int = 252,
) -> np.ndarray:
    """Simulate price paths under geometric Brownian motion.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:520-574

    Args:
        s0: Initial price, strictly positive.
        mu: Annualised drift of the arithmetic return.
        sigma: Annualised volatility, non-negative.
        n_steps: Number of simulated steps, at least 1.
        n_paths: Number of paths, at least 1.
        seed: Seed for numpy.random.default_rng. Keyword-only.
        steps_per_year: Steps per year, defaults to 252.

    Returns:
        Price matrix of shape ``(n_paths, n_steps + 1)``. Column 0 is exactly ``s0``.
    """
    if s0 <= 0.0:
        raise ValueError(f"s0 must be > 0, got {s0}")
    if sigma < 0.0:
        raise ValueError(f"sigma must be >= 0, got {sigma}")
    if n_steps < 1 or n_paths < 1:
        raise ValueError(f"n_steps and n_paths must be >= 1, got {n_steps} and {n_paths}")
    if steps_per_year < 1:
        raise ValueError(f"steps_per_year must be >= 1, got {steps_per_year}")

    dt = 1.0 / steps_per_year
    rng = np.random.default_rng(seed)
    shocks = rng.standard_normal((n_paths, n_steps))
    log_returns = (mu - 0.5 * sigma**2) * dt + sigma * np.sqrt(dt) * shocks
    paths = np.empty((n_paths, n_steps + 1), dtype=float)
    paths[:, 0] = s0
    paths[:, 1:] = s0 * np.exp(np.cumsum(log_returns, axis=1))
    return paths


def analyze_mc_results(paths: np.ndarray, confidence: float = 0.95) -> dict:
    """Summarise the terminal distribution of a simulated price matrix.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:577-618

    Args:
        paths: Price matrix of shape ``(n_paths, n_steps + 1)``.
        confidence: Confidence level for VaR/CVaR of the terminal return.

    Returns:
        dict with terminal return statistics.
    """
    _validate_confidence(confidence)
    matrix = np.asarray(paths, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] < 2:
        raise ValueError(f"paths must be 2-D with >= 2 columns, got shape {matrix.shape}")
    start = matrix[:, 0]
    if (start <= 0.0).any():
        raise ValueError("paths column 0 (the starting price) must be strictly positive")

    returns = matrix[:, -1] / start - 1.0
    return {
        "mean_return": float(np.mean(returns)),
        "median_return": float(np.median(returns)),
        "std_return": float(np.std(returns, ddof=1)) if returns.size > 1 else 0.0,
        "var": historical_var(returns, confidence),
        "cvar": historical_cvar(returns, confidence),
        "prob_loss": float(np.mean(returns < 0.0)),
        "worst_5pct_return": float(np.percentile(returns, 5.0)),
        "best_5pct_return": float(np.percentile(returns, 95.0)),
    }
