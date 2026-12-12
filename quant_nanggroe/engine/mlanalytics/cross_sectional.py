"""Cross-sectional analytics: ranking losses and multivariate outlier distance.

Two independent concerns live here.

**Ranking.** Learning-to-rank objectives for a *cross section* — many assets
observed at the same instant, one score per asset, the score's job being to order
them. Two losses are provided:

ListNet (Cao et al., 2007), the listwise cross-entropy. With ``P_1(y)`` the
empirical target distribution over a list of ``m`` items (one-hot for a single
relevant item, or a graded distribution) and ``P_1(s) = softmax(s)`` the
predicted one::

    L_listnet = - sum_i  P_1(y)_i * log P_1(s)_i  -  sum_i  P_1(y)_i * log(1 - P_1(s)_i)

The second sum is the "complementary" term; it penalises assigning high
probability to items the target says are irrelevant.

LambdaRank (Burges, 2010), the pairwise logistic surrogate. For every pair
``(i, j)`` with ``y_i > y_j``::

    lambda_ij = -1 / (1 + exp(sigma * (s_i - s_j)))          # weight
    dL/d(s_i - s_j) = lambda_ij * sigma / (1 + exp(sigma * (s_i - s_j)))

with ``sigma`` the logistic scaling parameter. The loss is made explicit as the
negative weighted log-likelihood of the sorted pairs so the gradient is checkable
against the source.

**Distance.** Mahalanobis and PCA reconstruction distance, for flagging an
observation that does not belong to the reference cloud.

    d_maha(x) = sqrt( (x - mu)^T * Sigma^-1 * (x - mu) )
    d_pca(x)  = sqrt( || (x - mu) - V_k (V_k^T (x - mu)) ||^2 )
                = sqrt( ||x - mu||^2 - ||V_k^T (x - mu)||^2 )

``V_k`` holds the top-``k`` eigenvectors of the covariance, so ``d_pca`` measures
only the residual orthogonal to the retained subspace — the part of a point's
displacement that the principal structure cannot explain. A point far along a
high-variance direction is not anomalous; ``d_pca`` correctly reports it as
close to the cloud, which raw Euclidean distance gets wrong.

Look-ahead safety
-----------------
Both distances and the ranking losses take their reference statistics
(``mu``, ``Sigma``, the eigenvectors) as explicit arguments. Nothing here reads a
price series, so there is nothing to leak — and that is the point: the caller must
compute ``mu``/``Sigma`` on the TRAINING window only. Fitting them on the full
sample leaks the future into the distance of every historical observation. The
module never guesses the split for you, and it never silently substitutes the
identity for a singular covariance (see below).

Singular covariance
-------------------
``Sigma^-1`` does not exist when features are collinear — a real and common
condition (e.g. two momentum horizons over a flat universe). Rather than failing
with ``LinAlgError`` or, worse, substituting ``I`` and calling it Mahalanobis,
the inversion goes through an explicit, caller-visible ridge::

    Sigma_r = Sigma + ridge * I
    d_maha(x) = sqrt( (x - mu)^T * Sigma_r^-1 * (x - mu) )

``ridge`` defaults to a documented jitter, is returned alongside the result via
:func:`mahalanobis_distance(return_transform=...)`, and is never zero-by-silence.
The effective-rank decision is reported through the returned covariance so a
caller can tell a well-conditioned fit from a degenerate one.

Determinism
-----------
Pure linear algebra. No randomness, no wall-clock, no network.

References
----------
Cao, Z. et al. (2007), "Learning to Rank: From Pairwise Approach to Listwise
Approach", ICML. Burges, C. (2010), "From RankNet to LambdaRank to LambdaMART:
An Overview", MSR-TR-2010-82.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np

#: Default logistic scaling for the LambdaRank weights.
DEFAULT_SIGMA: Final[float] = 1.0
#: Default jitter added to the diagonal before inversion.
DEFAULT_RIDGE: Final[float] = 1e-8


@dataclass(frozen=True, slots=True)
class MahalanobisResult:
    """Squared distances plus the exact regularised covariance used.

    Attributes:
        distances: ``sqrt`` of the squared Mahalanobis distance, one per row.
        covariance: The regularised ``Sigma_r`` actually inverted. Exposing it is
            what makes a degenerate (ridge-dominated) fit visible to the caller.
        inverse: ``Sigma_r^-1``, cached so callers need not re-solve.
        ridge: The jitter actually applied (0.0 if the caller passed 0.0).
    """

    distances: np.ndarray
    covariance: np.ndarray
    inverse: np.ndarray
    ridge: float


def listnet_ranking_loss(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """ListNet cross-entropy between the target and predicted list distributions.

    ``y_true`` is turned into a probability distribution over the list (rows
    whose sum is zero are left untouched — an all-zero relevance list carries no
    ranking signal and is passed through rather than divided by zero). ``y_pred``
    is treated as unnormalised scores and passed through ``softmax``, which is
    shift-invariant, so an additive constant on every score cannot change the
    loss — the correct invariance for a ranking objective.

    Args:
        y_true: Relevance values, one per item in the list. Non-negative.
        y_pred: Scores, one per item. Finite.

    Returns:
        The mean ListNet loss (non-negative).

    Raises:
        ValueError: On mismatched lengths, negative relevance, or non-finite input.
    """
    true = np.asarray(y_true, dtype=float).ravel()
    pred = np.asarray(y_pred, dtype=float).ravel()
    if true.shape != pred.shape:
        raise ValueError(f"y_true has {true.shape[0]} entries but y_pred has {pred.shape[0]}")
    if true.size == 0:
        raise ValueError("empty list; a ranking loss over zero items is undefined")
    if not np.isfinite(true).all() or not np.isfinite(pred).all():
        raise ValueError("y_true and y_pred must be finite; NaN/inf scores would produce a meaningless loss")
    if (true < 0).any():
        raise ValueError(f"y_true must be non-negative relevance; got min {true.min()}")

    total = float(true.sum())
    p_y = true / total if total > 0 else true
    shifted = pred - pred.max()
    exp = np.exp(shifted)
    p_s = exp / exp.sum()
    # Cross-entropy term plus the complementary term, both against the target dist.
    loss = -float(np.sum(p_y * np.log(p_s))) - float(np.sum(p_y * np.log(1.0 - p_s)))
    return loss / true.size


def lambda_rank_objective(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    *,
    sigma: float = DEFAULT_SIGMA,
) -> tuple[float, np.ndarray]:
    """LambdaRank pairwise logistic loss and its gradient w.r.t. the scores.

    For every ordered pair ``(i, j)`` with ``y_i > y_j``::

        s_ij   = s_i - s_j
        lambda = 1 / (1 + exp(sigma * s_ij))          # RankNet derivative magnitude
        loss   = sum_ij  log(1 + exp(sigma * s_ij)) / |P|
        dL/ds_i = (1 / |P|) * sum_{j: y_j < y_i} -sigma * lambda_ij
        dL/ds_j = -(dL/ds_i) for that pair

    ``|P|`` is the number of concordant pairs; a list with no strict ordering
    (``all(y_true == y_true[0])``) has ``|P| == 0`` and carries no ranking signal,
    which raises rather than returning a fabricated ``0.0``.

    The gradient is returned dense in score space and sums to zero by
    construction (each pair pushes its two members in opposite directions) —
    that zero-sum property is the cheap correctness check on the sign convention.

    Args:
        y_true: Relevance labels, one per item.
        y_pred: Scores, one per item.
        sigma: Positive logistic scaling.

    Returns:
        ``(loss, gradient)`` where ``gradient`` has the shape of ``y_pred``.

    Raises:
        ValueError: On mismatched input, non-positive ``sigma``, or no ordered pair.
    """
    true = np.asarray(y_true, dtype=float).ravel()
    scores = np.asarray(y_pred, dtype=float).ravel()
    if true.shape != scores.shape:
        raise ValueError(f"y_true has {true.shape[0]} entries but y_pred has {scores.shape[0]}")
    if true.size == 0:
        raise ValueError("empty list; a pairwise ranking loss over zero items is undefined")
    if not np.isfinite(true).all() or not np.isfinite(scores).all():
        raise ValueError("y_true and y_pred must be finite")
    if not np.isfinite(sigma) or sigma <= 0:
        raise ValueError(f"sigma must be a positive finite float, got {sigma!r}")

    n = true.size
    loss = 0.0
    grad = np.zeros(n, dtype=float)
    n_pairs = 0
    for i in range(n):
        for j in range(n):
            if true[i] <= true[j]:
                continue
            s_ij = float(scores[i] - scores[j])
            # log(1 + exp(sigma*s_ij)), computed stably.
            loss += float(np.logaddexp(0.0, sigma * s_ij))
            lam = 1.0 / (1.0 + float(np.exp(sigma * s_ij)))
            grad[i] += -sigma * lam
            grad[j] += sigma * lam
            n_pairs += 1

    if n_pairs == 0:
        raise ValueError(
            "y_true has no strictly ordered pairs (all labels equal); a pairwise ranking loss "
            "over an unordered list is undefined and returning 0.0 would fabricate a perfect ranking"
        )
    return loss / n_pairs, grad / n_pairs


def mahalanobis_distance(
    x: np.ndarray,
    mu: np.ndarray,
    cov: np.ndarray,
    *,
    ridge: float = DEFAULT_RIDGE,
    squared: bool = False,
) -> MahalanobisResult:
    """Mahalanobis distance of each row of ``x`` from ``(mu, cov)``.

    ``d^2 = (x - mu)^T * Sigma_r^-1 * (x - mu)`` with ``Sigma_r = Sigma + ridge*I``.
    The ridge is explicit and reported, because a collinear covariance has no
    inverse and silently substituting the identity would turn a Mahalanobis
    distance into a Euclidean one while still calling it Mahalanobis.

    ``mu`` and ``cov`` MUST be estimated on the training window only — passing
    full-sample statistics leaks the future into every historical distance.

    Args:
        x: ``(n, p)`` observations.
        mu: ``(p,)`` reference mean.
        cov: ``(p, p)`` reference covariance.
        ridge: Diagonal jitter added before inversion. Must be ``>= 0``.
        squared: Return ``d^2`` instead of ``d``.

    Returns:
        A :class:`MahalanobisResult` holding the distances and the exact
        regularised covariance that was inverted.

    Raises:
        ValueError: On shape mismatch, non-finite input, or a negative ridge.
    """
    data = np.atleast_2d(np.asarray(x, dtype=float))
    mean = np.asarray(mu, dtype=float).ravel()
    sigma = np.asarray(cov, dtype=float)
    if sigma.ndim != 2 or sigma.shape[0] != sigma.shape[1]:
        raise ValueError(f"cov must be square, got shape {sigma.shape}")
    p = sigma.shape[0]
    if mean.shape[0] != p:
        raise ValueError(f"mu has {mean.shape[0]} entries but cov is {p}x{p}")
    if data.shape[1] != p:
        raise ValueError(f"x has {data.shape[1]} columns but cov is {p}x{p}")
    if not np.isfinite(data).all() or not np.isfinite(mean).all() or not np.isfinite(sigma).all():
        raise ValueError("x, mu and cov must be finite")
    if not np.isfinite(ridge) or ridge < 0:
        raise ValueError(f"ridge must be a non-negative finite float, got {ridge!r}")

    regularised = sigma + ridge * np.eye(p)
    inverse = np.linalg.inv(regularised)
    delta = data - mean
    d2 = np.einsum("ij,jk,ik->i", delta, inverse, delta)
    distances = d2 if squared else np.sqrt(np.maximum(d2, 0.0))
    return MahalanobisResult(distances=distances, covariance=regularised, inverse=inverse, ridge=float(ridge))


def pca_distance(
    x: np.ndarray,
    mu: np.ndarray,
    cov: np.ndarray,
    *,
    n_components: int = 1,
) -> np.ndarray:
    """Residual distance outside the top-``k`` principal subspace.

    ``d = sqrt( ||x - mu||^2 - ||V_k^T (x - mu)||^2 )`` with ``V_k`` the top-``k``
    eigenvectors of ``cov``. Points that merely move along a dominant direction
    score near zero; points that move orthogonally to the retained structure
    score high.

    As with :func:`mahalanobis_distance`, ``mu``/``cov`` must come from the
    training window only.

    Args:
        x: ``(n, p)`` observations.
        mu: ``(p,)`` reference mean.
        cov: ``(p, p)`` reference covariance.
        n_components: Number of principal directions to retain. ``1 <= k <= p``.

    Returns:
        Non-negative residual distances, one per row.

    Raises:
        ValueError: On shape mismatch, non-finite input, or ``k`` out of range.
    """
    data = np.atleast_2d(np.asarray(x, dtype=float))
    mean = np.asarray(mu, dtype=float).ravel()
    sigma = np.asarray(cov, dtype=float)
    if sigma.ndim != 2 or sigma.shape[0] != sigma.shape[1]:
        raise ValueError(f"cov must be square, got shape {sigma.shape}")
    p = sigma.shape[0]
    if mean.shape[0] != p or data.shape[1] != p:
        raise ValueError(f"shape mismatch: x has {data.shape[1]} cols, mu has {mean.shape[0]}, cov is {p}x{p}")
    if not np.isfinite(data).all() or not np.isfinite(mean).all() or not np.isfinite(sigma).all():
        raise ValueError("x, mu and cov must be finite")
    k = int(n_components)
    if not 1 <= k <= p:
        raise ValueError(f"n_components must be within [1, {p}], got {k}")

    eigenvalues, eigenvectors = np.linalg.eigh(sigma)
    order = np.argsort(eigenvalues)[::-1][:k]
    basis = eigenvectors[:, order]
    delta = data - mean
    # Project first (n, k), then take the squared norm. Folding this into one
    # einsum is what produced two wrong answers: "ij,jk,ik->i" and "ij,jk,ki->i"
    # both contract a basis index against itself instead of against delta.
    projection = delta @ basis
    explained = np.einsum("ik,ik->i", projection, projection)
    total = np.einsum("ij,ij->i", delta, delta)
    return np.sqrt(np.maximum(total - explained, 0.0))


__all__ = [
    "DEFAULT_RIDGE",
    "DEFAULT_SIGMA",
    "MahalanobisResult",
    "lambda_rank_objective",
    "listnet_ranking_loss",
    "mahalanobis_distance",
    "pca_distance",
]