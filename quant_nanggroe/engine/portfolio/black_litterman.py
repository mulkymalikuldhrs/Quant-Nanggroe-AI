"""Black-Litterman view-strength estimator for a real multi-asset panel.

The study question (RISET 2610.31074) is whether a stronger directional view
moves the posterior allocation monotonically in the view's direction. This
module implements the standard Black-Litterman posterior:

    pi = delta * Sigma * w_market
    mu_bl = pi + tau*Sigma*P' (P*tau*Sigma*P' + Omega)^-1 (Q - P*pi)

``view_strength_sweep`` scales the view return ``Q`` by a strength, computes
the posterior spread between the favored and disfavored asset, and the Sharpe
of the corresponding dollar-neutral portfolio. The estimator is pure NumPy and
does not import broker, execution, permission, or kill-switch code.

Fail-closed rules:
- non-finite inputs, shape mismatches, and a singular covariance are errors;
- a zero/negative market weight vector is an error, not an equal-weight
  fallback;
- ``omega`` may be supplied, but a zero/negative diagonal is rejected.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np
import pandas as pd


class BlackLittermanError(ValueError):
    """Raised when the estimator cannot produce a finite posterior."""


@dataclass(frozen=True)
class ViewStrengthPoint:
    strength: float
    posterior_spread: float
    long_short_sharpe: float


def _as_covariance(cov: np.ndarray) -> np.ndarray:
    matrix = np.asarray(cov, dtype=float)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or matrix.shape[0] < 2:
        raise BlackLittermanError("covariance must be a square matrix of at least 2 assets")
    if not np.isfinite(matrix).all():
        raise BlackLittermanError("covariance contains a non-finite value")
    if not np.allclose(matrix, matrix.T, atol=1e-12):
        raise BlackLittermanError("covariance is not symmetric")
    if np.linalg.eigvalsh(matrix).min() <= 0:
        raise BlackLittermanError("covariance must be positive definite")
    return matrix


def _as_weights(weights: Sequence[float], n_assets: int) -> np.ndarray:
    vector = np.asarray(weights, dtype=float)
    if vector.shape != (n_assets,):
        raise BlackLittermanError(f"market weights must have {n_assets} entries")
    if not np.isfinite(vector).all():
        raise BlackLittermanError("market weights contain a non-finite value")
    if vector.sum() <= 0:
        raise BlackLittermanError("market weights must sum to a positive value")
    return vector / vector.sum()


def implied_equilibrium_returns(
    covariance: np.ndarray,
    market_weights: Sequence[float],
    risk_aversion: float = 2.5,
) -> np.ndarray:
    cov = _as_covariance(covariance)
    weights = _as_weights(market_weights, cov.shape[0])
    if not np.isfinite(risk_aversion) or risk_aversion <= 0:
        raise BlackLittermanError("risk_aversion must be finite and positive")
    return risk_aversion * cov @ weights


def posterior_returns(
    covariance: np.ndarray,
    market_weights: Sequence[float],
    view_matrix: np.ndarray,
    view_returns: Sequence[float],
    *,
    omega: np.ndarray | None = None,
    tau: float = 0.05,
    risk_aversion: float = 2.5,
) -> np.ndarray:
    """Return the Black-Litterman posterior expected-return vector."""
    cov = _as_covariance(covariance)
    n_assets = cov.shape[0]
    weights = _as_weights(market_weights, n_assets)
    if not np.isfinite(tau) or tau <= 0:
        raise BlackLittermanError("tau must be finite and positive")
    prior = implied_equilibrium_returns(cov, weights, risk_aversion)

    P = np.asarray(view_matrix, dtype=float)
    if P.ndim == 1:
        P = P.reshape(1, -1)
    if P.ndim != 2 or P.shape[1] != n_assets or P.shape[0] == 0:
        raise BlackLittermanError(f"view matrix must be k x {n_assets}")
    Q = np.asarray(view_returns, dtype=float).reshape(-1)
    if Q.shape[0] != P.shape[0]:
        raise BlackLittermanError("view_returns length must match view_matrix rows")
    if not np.isfinite(P).all() or not np.isfinite(Q).all():
        raise BlackLittermanError("views contain a non-finite value")

    scaled = tau * cov
    if omega is None:
        omega_matrix = np.diag(np.diag(P @ scaled @ P.T))
    else:
        omega_matrix = np.asarray(omega, dtype=float)
        if omega_matrix.shape != (P.shape[0], P.shape[0]):
            raise BlackLittermanError("omega must match the number of views")
        if not np.isfinite(omega_matrix).all():
            raise BlackLittermanError("omega contains a non-finite value")
        if np.any(np.diag(omega_matrix) <= 0):
            raise BlackLittermanError("omega diagonal must be positive")
    if np.any(np.diag(omega_matrix) <= 0):
        raise BlackLittermanError("view uncertainty must be positive")

    middle = P @ scaled @ P.T + omega_matrix
    try:
        adjustment = np.linalg.solve(middle, Q - P @ prior)
    except np.linalg.LinAlgError as exc:
        raise BlackLittermanError("view system is singular") from exc
    posterior = prior + scaled @ P.T @ adjustment
    if not np.isfinite(posterior).all():
        raise BlackLittermanError("posterior contains a non-finite value")
    return posterior


def long_short_sharpe(
    posterior: np.ndarray,
    covariance: np.ndarray,
    long_index: int,
    short_index: int,
) -> float:
    cov = _as_covariance(covariance)
    weights = np.zeros(cov.shape[0], dtype=float)
    weights[long_index] = 1.0
    weights[short_index] = -1.0
    expected = float(weights @ np.asarray(posterior, dtype=float))
    variance = float(weights @ cov @ weights)
    if variance <= 0:
        raise BlackLittermanError("long-short portfolio variance must be positive")
    return expected / np.sqrt(variance)


def view_strength_sweep(
    returns: pd.DataFrame,
    strengths: Iterable[float],
    *,
    long_asset: str,
    short_asset: str,
    market_weights: Sequence[float] | None = None,
    base_view: float | None = None,
    tau: float = 0.05,
    risk_aversion: float = 2.5,
    annualization: int = 252,
) -> list[ViewStrengthPoint]:
    """Measure posterior spread and long-short Sharpe as view strength grows.

    ``returns`` is a date-indexed frame of simple returns, one column per
    asset. The base view is the annualized mean return difference
    ``long_asset - short_asset``; strength scales that difference. A strength
    of zero is the prior (no view). ``base_view`` overrides the historical
    difference; it must be positive because the sweep treats ``long_asset`` as
    the favored side.
    """
    if not isinstance(returns, pd.DataFrame) or returns.shape[1] < 2:
        raise BlackLittermanError("returns must be a DataFrame with at least two assets")
    if long_asset not in returns.columns or short_asset not in returns.columns:
        raise BlackLittermanError("long_asset and short_asset must be columns of returns")
    if long_asset == short_asset:
        raise BlackLittermanError("long_asset and short_asset must differ")
    clean = returns.dropna()
    if len(clean) < 20:
        raise BlackLittermanError("need at least 20 complete return rows")
    if not np.isfinite(clean.to_numpy(dtype=float)).all():
        raise BlackLittermanError("returns contain a non-finite value")

    assets = list(clean.columns)
    cov = clean.cov().to_numpy(dtype=float) * annualization
    means = clean.mean().to_numpy(dtype=float) * annualization
    if market_weights is None:
        weights = np.full(len(assets), 1.0 / len(assets))
    else:
        weights = _as_weights(market_weights, len(assets))
    long_index = assets.index(long_asset)
    short_index = assets.index(short_asset)

    P = np.zeros((1, len(assets)), dtype=float)
    P[0, long_index] = 1.0
    P[0, short_index] = -1.0
    view_return = (
        float(base_view)
        if base_view is not None
        else float(means[long_index] - means[short_index])
    )
    if not np.isfinite(view_return) or view_return <= 0:
        raise BlackLittermanError(
            "base view must be positive; choose the favored asset as long_asset "
            "or pass base_view explicitly"
        )
    points: list[ViewStrengthPoint] = []
    for raw_strength in strengths:
        strength = float(raw_strength)
        if not np.isfinite(strength) or strength < 0:
            raise BlackLittermanError("strengths must be finite and non-negative")
        posterior = posterior_returns(
            cov,
            weights,
            P,
            [strength * view_return],
            tau=tau,
            risk_aversion=risk_aversion,
        )
        points.append(
            ViewStrengthPoint(
                strength=strength,
                posterior_spread=float(posterior[long_index] - posterior[short_index]),
                long_short_sharpe=long_short_sharpe(
                    posterior, cov, long_index, short_index
                ),
            )
        )
    return points


def monotonicity_violations(
    points: Sequence[ViewStrengthPoint],
    *,
    tolerance: float = 1e-12,
) -> list[str]:
    """Return every place the spread or Sharpe moves opposite to strength."""
    violations: list[str] = []
    for previous, current in zip(points, points[1:]):
        if current.strength <= previous.strength:
            violations.append(
                f"strength not increasing: {previous.strength} -> {current.strength}"
            )
        if current.posterior_spread + tolerance < previous.posterior_spread:
            violations.append(
                f"posterior spread fell at strength {current.strength}: "
                f"{previous.posterior_spread} -> {current.posterior_spread}"
            )
        if current.long_short_sharpe + tolerance < previous.long_short_sharpe:
            violations.append(
                f"long-short Sharpe fell at strength {current.strength}: "
                f"{previous.long_short_sharpe} -> {current.long_short_sharpe}"
            )
    return violations
