"""Risk Parity Portfolio — native HRP + Equal Risk Contribution.

Allocates capital across strategies so each contributes EQUAL RISK,
not equal capital. Prevents one high-vol strategy from dominating PnL.

Algorithms:
    - HRP (Hierarchical Risk Parity): scipy clustering → quasi-diagonal →
      bisection. Correlation-aware.
    - ERC (Equal Risk Contribution): least-squares on wᵢ·(Σw)ᵢ against the
      portfolio's own volatility, solved by SLSQP. Needs the full covariance
      matrix.
    - `inv_vol_weights` (inverse-volatility): the cheap baseline, NOT ERC.

Reference: López de Prado (2016) "Building Diversified Portfolios that
Outperform Out-of-Sample"; Spinu (2013) for the ERC formulation.
"""
from __future__ import annotations

import logging
from typing import Dict, List

import numpy as np

logger = logging.getLogger("QNA.RiskParity")


def hrp_weights(returns: Dict[str, List[float]]) -> Dict[str, float]:
    """Hierarchical Risk Parity allocation.

    Args:
        returns: {strategy_name: list_of_periodic_returns}

    Returns:
        {strategy_name: weight (sums to 1.0)}
    """
    names = list(returns.keys())
    if len(names) < 2:
        return {names[0]: 1.0} if names else {}

    # Build return matrix
    min_len = min(len(v) for v in returns.values())
    if min_len < 5:
        logger.warning("Insufficient data for HRP (%d obs)", min_len)
        return {n: 1.0 / len(names) for n in names}

    rets = np.array([returns[n][:min_len] for n in names])
    corr = np.corrcoef(rets)

    # Handle NaN/inf
    corr = np.nan_to_num(corr, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(corr, 1.0)

    # Distance matrix
    dist = np.sqrt(np.clip((1 - corr) / 2, 0, 1))

    # Hierarchical clustering (scipy linkage)
    try:
        from scipy.cluster.hierarchy import linkage
        from scipy.spatial.distance import squareform

        condensed = squareform(dist, checks=False)
        link = linkage(condensed, method="single")
        sort_ix = _get_quasi_diag(link)
    except Exception:
        sort_ix = list(range(len(names)))

    sorted_names = [names[i] for i in sort_ix]

    # Recursive bisection
    sorted_rets = rets[sort_ix]
    weights = _recursive_bisection(sorted_rets)

    # Un-sort back to original order
    result: Dict[str, float] = {}
    for i, idx in enumerate(sort_ix):
        result[names[idx]] = round(float(weights[i]), 6)

    total = sum(result.values())
    if total > 0:
        result = {k: round(v / total, 6) for k, v in result.items()}

    logger.info("HRP weights: %s", result)
    return result


def _get_quasi_diag(link: np.ndarray) -> List[int]:
    """Get quasi-diagonal ordering from scipy linkage matrix."""
    import pandas as pd

    link_df = pd.DataFrame(link[:, :3].astype(int),
                           columns=["member_1", "member_2", "cluster"])
    n_items = link_df.shape[0] + 1
    items = []
    cluster_queue = [link_df.iloc[-1].name]
    while cluster_queue:
        cid = cluster_queue.pop(0)
        if cid < n_items:
            items.append(int(cid))
        else:
            row = link_df.loc[cid - n_items]
            cluster_queue.extend([int(row.member_2), int(row.member_1)])
    return items


def _recursive_bisection(rets: np.ndarray) -> np.ndarray:
    """Split portfolio into halves recursively, allocating inverse-vol."""
    n = rets.shape[0]
    weights = np.ones(n)

    clusters = [list(range(n))]
    while clusters:
        # Split each cluster into two halves
        new_clusters = []
        for cluster in clusters:
            if len(cluster) <= 1:
                continue
            mid = len(cluster) // 2
            left = cluster[:mid]
            right = cluster[mid:]

            # Compute cluster volatility (inverse of variance)
            left_vol = np.std(rets[left].sum(axis=0)) if len(left) > 1 else np.std(rets[left])
            right_vol = np.std(rets[right].sum(axis=0)) if len(right) > 1 else np.std(rets[right])

            left_var = max(left_vol ** 2, 1e-10)
            right_var = max(right_vol ** 2, 1e-10)

            alloc_factor = 1 - left_var / (left_var + right_var)
            weights[left] *= alloc_factor
            weights[right] *= (1 - alloc_factor)

            new_clusters.extend([left, right])
        clusters = new_clusters

    return weights / max(weights.sum(), 1e-10)


def inv_vol_weights(volatilities: Dict[str, float]) -> Dict[str, float]:
    """Inverse-volatility weighting — NOT equal risk contribution.

    Weight ∝ 1/volatility, normalized. This is *not* ERC: equal risk
    contribution requires solving w_i·(Σw)_i equalised across assets, which
    depends on the full covariance matrix, not on each asset's variance alone.
    With positively correlated assets this over-weights the low-volatility
    names, because every position carries some of the others' risk too.

    The previous name was ``erc_weights``, which asserted a property the body
    did not have — the same defect as the ``ensemble_trades`` key in
    `CANONICAL.md` §5.9. It had zero callers, so the rename costs nothing.

    Use `hrp_weights` when correlation matters; it does handle it.

    Args:
        volatilities: {strategy_name: annualized_volatility}

    Returns:
        Normalized weights summing to 1.0
    """
    inv_vols = {name: 1.0 / max(vol, 1e-10) for name, vol in volatilities.items()}
    total = sum(inv_vols.values())
    return {name: round(w / total, 6) for name, w in inv_vols.items()}


def erc_weights(cov_matrix: np.ndarray, names: List[str] | None = None) -> np.ndarray:
    """Equal Risk Contribution — every position carries the same risk.

    Solves for weights where each asset's marginal risk contribution
    ``rc_i = w_i · (Σw)_i`` equals ``σ_p / n``. Unlike `inv_vol_weights`, this
    uses the full covariance matrix, so it stays correct when assets are
    positively correlated — the regime that matters when every strategy trades
    the same macro factor.

    Long-only, weights sum to 1. The SLSQP constraint ``Σw = 1`` is what makes
    the solution unique; without it the objective has a flat direction.

    Args:
        cov_matrix: (n, n) covariance matrix, annualized, consistent units.
        names: optional labels, for the error message only.

    Returns:
        (n,) array of weights summing to 1.0. Empty input returns empty array.

    Raises:
        ValueError: if the matrix is not square and symmetric.
    """
    cov = np.asarray(cov_matrix, dtype=float)
    if cov.ndim != 2 or cov.shape[0] != cov.shape[1]:
        raise ValueError(f"cov_matrix must be square 2-D, got shape {cov.shape}")
    n = cov.shape[0]
    if n == 0:
        return np.array([], dtype=float)
    if not np.allclose(cov, cov.T, atol=1e-8):
        raise ValueError("cov_matrix must be symmetric")
    # A diagonal that is not positive-definite means the inputs carried no
    # variance; every solution would be arbitrary, so refuse instead of
    # returning weights that look meaningful.
    if np.any(np.diag(cov) <= 0):
        label = names[0] if names else "an asset"
        raise ValueError(
            f"cov_matrix has a non-positive variance for {label}; "
            "equal risk contribution is undefined for a zero-variance asset"
        )

    def portfolio_vol(w: np.ndarray) -> float:
        return float(np.sqrt(max(w @ cov @ w, 0.0)))

    def erc_objective(w: np.ndarray) -> float:
        vol = portfolio_vol(w)
        if vol < 1e-12:
            return 0.0
        marginal = cov @ w / vol
        contribution = w * marginal
        target = vol / n
        return float(np.sum((contribution - target) ** 2))

    # Start from inverse-volatility: it is a good warm start and, unlike
    # equal weight, already respects the scale differences in the diagonal.
    inv = 1.0 / np.sqrt(np.diag(cov))
    w0 = inv / inv.sum()

    try:
        from scipy.optimize import minimize
    except ImportError:  # pragma: no cover - scipy is a hard dependency
        logger.warning("scipy unavailable — falling back to inverse-volatility, "
                       "which is NOT equal risk contribution")
        return w0

    result = minimize(
        erc_objective,
        w0,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n,
        constraints=[{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}],
        options={"ftol": 1e-12, "maxiter": 2000},
    )
    if not getattr(result, "success", False):
        # Do not fail the caller: return the best point found rather than
        # raising, but say so, because a non-converged allocation is a
        # materially different object from a converged one.
        logger.warning(
            "ERC solver did not converge (%s); using best-found weights. "
            "These are NOT guaranteed equal-risk.",
            getattr(result, "message", "unknown"),
        )
    w = np.clip(np.asarray(result.x, dtype=float), 0.0, 1.0)
    total = w.sum()
    if total <= 1e-12:  # pragma: no cover - solver would have to return all-zero
        logger.warning("ERC produced a zero vector; falling back to inverse-volatility")
        return w0
    return w / total
