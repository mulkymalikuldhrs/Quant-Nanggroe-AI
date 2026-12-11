"""Probability of Backtest Overfitting (PBO) via CSCV.

Implements combinatorially symmetric cross-validation (Bailey, Borwein, López
de Prado & Zhu, 2017). The observation window is cut into an even number of
contiguous blocks; for every half-block combination the remaining half is the
out-of-sample set. In each split the configuration with the best in-sample
Sharpe is checked against its out-of-sample rank. PBO is the fraction of
splits where that in-sample winner lands in the bottom half out of sample.

A genuinely overfit search returns PBO near 1; a search with a real edge
returns a low PBO; an uninformative search sits near 0.5. PBO is a
multiple-testing diagnostic, not proof of alpha.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations

import numpy as np


@dataclass(frozen=True)
class PBOResult:
    pbo: float
    n_splits: int
    n_configs: int
    n_blocks: int
    rank_logits: tuple[float, ...]


def _sharpe(column: np.ndarray) -> float:
    if column.size < 2:
        return 0.0
    std = float(np.std(column, ddof=1))
    if not math.isfinite(std) or std == 0.0:
        return 0.0
    return float(np.mean(column)) / std


def compute_pbo(returns: np.ndarray, n_blocks: int = 8) -> PBOResult:
    """Compute PBO for a ``(observations, configurations)`` return matrix.

    Raises ``ValueError`` when the matrix cannot support a symmetric split:
    at least two configurations and an even block count of four or more are
    required. Failing closed here is deliberate — a fabricated PBO is worse
    than an absent one.
    """
    matrix = np.asarray(returns, dtype=float)
    if matrix.ndim != 2:
        raise ValueError("returns must be a 2-D (observations, configurations) matrix")
    n_obs, n_configs = matrix.shape
    if n_configs < 2:
        raise ValueError("PBO needs at least two configurations")
    if n_blocks < 4 or n_blocks % 2 != 0:
        raise ValueError("n_blocks must be even and >= 4")
    if n_obs < n_blocks:
        raise ValueError(f"need at least {n_blocks} observations, got {n_obs}")
    if not np.isfinite(matrix).all():
        raise ValueError("returns contain non-finite values")

    blocks = np.array_split(np.arange(n_obs), n_blocks)
    half = n_blocks // 2
    logits: list[float] = []
    for is_idx in combinations(range(n_blocks), half):
        is_set = set(is_idx)
        is_rows = np.concatenate([blocks[b] for b in is_idx])
        oos_rows = np.concatenate([blocks[b] for b in range(n_blocks) if b not in is_set])
        is_sr = np.array([_sharpe(matrix[is_rows, c]) for c in range(n_configs)])
        oos_sr = np.array([_sharpe(matrix[oos_rows, c]) for c in range(n_configs)])
        best = int(np.argmax(is_sr))
        # Average rank of the IS winner out of sample (1 = worst).
        rank = 1.0 + float(np.sum(oos_sr < oos_sr[best])) + 0.5 * float(np.sum(oos_sr == oos_sr[best]))
        logits.append(math.log(rank / (n_configs + 1.0 - rank)))

    pbo = sum(1 for v in logits if v <= 0.0) / len(logits)
    return PBOResult(
        pbo=float(pbo),
        n_splits=len(logits),
        n_configs=n_configs,
        n_blocks=n_blocks,
        rank_logits=tuple(round(v, 6) for v in logits),
    )
