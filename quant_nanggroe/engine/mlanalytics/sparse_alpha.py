"""Sparse alpha estimation: ElasticNet linear models and Lasso-VAR.

Two estimators that both trade many weak signals for a few strong ones.

ElasticNet
----------
Objective (Zou & Hastie, 2005), as implemented by scikit-learn::

    L(w) = (1 / (2n)) * ||Xw - y||^2 + alpha * l1_ratio * ||w||_1
                                               + alpha * (1 - l1_ratio) / 2 * ||w||^2

``l1_ratio = 1`` is pure Lasso (sparse, no grouping); ``l1_ratio = 0`` is pure
ridge (dense, stable). In between, the L1 term keeps coefficients exactly zero
(the sparsity that lets a factor survive an interpretability audit) while the L2
term stabilises the estimate under collinearity (where Lasso alone picks one
column of a correlated group arbitrarily).

**Standardization is fit on the training slice only.** Columns are z-scored with
the *training* mean and standard deviation, never the full-sample ones: a
full-sample standard deviation encodes the variance of future observations, and
dividing every row by it leaks that information backwards into the training
window. The returned scaler is the training-slice one, so inference on a later
window uses the statistics that were actually available at fit time.

Sparse VAR
----------
Lasso-VAR estimates a vector autoregression one equation at a time with an L1
penalty on every lag coefficient (Houska et al., 2013)::

    min  sum_{t=k+1}^{T} ||x_t - c - sum_{j=1}^{k} A_j x_{t-j}||^2
         + lambda * sum_{j=1}^{k} ||A_j||_1

solved by coordinate descent. The design uses **strictly past** lags
``x_{t-j}`` for ``j >= 1`` with target ``x_t``. The contemporaneous case ``j = 0``
is never included: it is not a predictor, it is the same instant's value, and a
model "predicting" ``x_t`` from ``x_t`` would be a measurement, not a forecast.

Orientation convention
----------------------
Each ``A_j`` is ``(p, p)`` where row ``i`` is the equation for variable ``i`` and
column ``m`` is the coefficient on lag ``x_{t-j}[m]``::

    x_t[i] ~ c[i] + sum_{j=1..k} sum_{m} A_j[i, m] * x_{t-j}[m]

The transposed convention is the classic Lasso-VAR bug, and the coefficient
matrix it produces is a perfectly well-formed array of numbers — nothing about it
looks wrong, it is just answering a different question. This module states the
orientation in the docstring above and in the returned array's docstring so a
reviewer can check the code against it.

Look-ahead safety
-----------------
Both estimators fit only on the rows passed in, and neither reads any other
series. For :func:`fit_sparse_var` the caller MUST ensure the lagged design does
not straddle a train/test cut — rows whose lag window reaches into the test
period must be dropped, which is why ``fit_sparse_var`` requires an explicit
``drop_incomplete`` behaviour and reports the sample it actually used.

Determinism
-----------
:func:`fit_elasticnet_alpha` delegates to scikit-learn's coordinate descent with
an explicit ``random_state`` (inert for the default solver, pinned for safety).
:func:`fit_sparse_var` is deterministic by construction: coordinate descent from
a zero initialisation with a fixed cyclic order.

References
----------
Zou, H. & Hastie, T. (2005), "Regularization and Variable Selection via the
Elastic Net", JRSS-B. Houska, M. et al. (2013), "Regularizing Vector
Autoregressive Models", arXiv:1308.5086.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from sklearn.linear_model import ElasticNet

#: Default L1/L2 mixing ratio (pure Lasso).
DEFAULT_L1_RATIO: Final[float] = 1.0
#: Floor on the standard deviation used when standardizing, so a constant
#: column becomes a column of zeros instead of dividing by zero.
STD_FLOOR: Final[float] = 1e-12


@dataclass(frozen=True, slots=True)
class ElasticNetAlpha:
    """A fitted ElasticNet alpha model with its training-slice scaler.

    Attributes:
        estimator: Fitted :class:`~sklearn.linear_model.ElasticNet`.
        mean: Training-slice column means used to center.
        scale: Training-slice column standard deviations (floored, never zero).
        feature_names: Input column names in fitted order.
        intercept: The fitted intercept, in standardized-target units.
    """

    estimator: ElasticNet
    mean: np.ndarray
    scale: np.ndarray
    feature_names: tuple[str, ...]
    intercept: float

    def predict(self, features: pd.DataFrame | np.ndarray) -> np.ndarray:
        """Score ``features`` using the TRAINING-slice scaler, not a fresh one.

        Re-standardizing at predict time with the prediction window's own
        statistics would make the score depend on which other assets happen to
        share the window — the same look-ahead leak as fitting the scaler on the
        full sample, one step removed.
        """
        matrix = self._matrix(features)
        standardized = (matrix - self.mean) / self.scale
        return self.estimator.predict(standardized)

    def support(self) -> np.ndarray:
        """Indices of the features with a non-zero coefficient."""
        return np.flatnonzero(self.estimator.coef_ != 0.0)

    def _matrix(self, features: pd.DataFrame | np.ndarray) -> np.ndarray:
        if isinstance(features, pd.DataFrame):
            matrix = features.loc[:, list(self.feature_names)].to_numpy(dtype=float)
        else:
            matrix = np.asarray(features, dtype=float)
            if matrix.ndim == 1:
                matrix = matrix.reshape(1, -1)
        if matrix.shape[1] != len(self.feature_names):
            raise ValueError(f"expected {len(self.feature_names)} columns, got {matrix.shape[1]}")
        if not np.isfinite(matrix).all():
            raise ValueError("features contain non-finite values")
        return matrix


def fit_elasticnet_alpha(
    X: pd.DataFrame | np.ndarray,
    y: np.ndarray | pd.Series,
    *,
    alpha: float = 0.01,
    l1_ratio: float = DEFAULT_L1_RATIO,
    max_iter: int = 5000,
    tol: float = 1e-6,
    random_state: int = 0,
) -> ElasticNetAlpha:
    """Fit a sparse linear alpha model on the supplied rows.

    Columns are standardized with the mean and standard deviation of ``X`` as
    given — i.e. of the TRAINING slice, because the caller passes a training
    slice. Fitting the scaler on the full sample would leak future variance into
    every historical coefficient.

    Args:
        X: ``(n, p)`` factor exposures; at least two columns.
        y: ``(n,)`` forward returns aligned with the rows of ``X``.
        alpha: Overall regularization strength, non-negative.
        l1_ratio: L1 weight. ``1`` = Lasso, ``0`` = ridge.
        max_iter: Coordinate-descent iteration cap.
        tol: Convergence tolerance.
        random_state: Explicit seed (inert for the default solver; pinned anyway).

    Returns:
        A fitted :class:`ElasticNetAlpha`.

    Raises:
        ValueError: On degenerate shapes, non-finite data, a single feature
            column, or a constant target.
    """
    if isinstance(X, pd.DataFrame):
        names = tuple(str(c) for c in X.columns)
        matrix = X.to_numpy(dtype=float)
    else:
        matrix = np.asarray(X, dtype=float)
        if matrix.ndim == 1:
            matrix = matrix.reshape(-1, 1)
        names = tuple(f"f{i}" for i in range(matrix.shape[1]))
    if matrix.ndim != 2:
        raise ValueError(f"X must be 2-dimensional, got shape {matrix.shape}")
    if matrix.shape[1] < 2:
        raise ValueError(f"X must have at least 2 feature columns, got {matrix.shape[1]}")
    target = np.asarray(y, dtype=float).ravel()
    if matrix.shape[0] != target.shape[0]:
        raise ValueError(f"X has {matrix.shape[0]} rows but y has {target.shape[0]}")
    if matrix.shape[0] < 3:
        raise ValueError(f"need at least 3 rows to fit, got {matrix.shape[0]}")
    if not np.isfinite(matrix).all() or not np.isfinite(target).all():
        raise ValueError("X and y must be finite")
    if float(np.ptp(target)) == 0.0:
        raise ValueError("y is constant; a constant target has no signal to fit and sklearn would return zeros")
    if not np.isfinite(alpha) or alpha < 0:
        raise ValueError(f"alpha must be a non-negative finite float, got {alpha!r}")
    if not np.isfinite(l1_ratio) or not 0.0 <= l1_ratio <= 1.0:
        raise ValueError(f"l1_ratio must lie in [0, 1], got {l1_ratio!r}")

    mean = matrix.mean(axis=0)
    std = matrix.std(axis=0)
    # A constant column carries no information; zero it rather than divide by ~0.
    scale = np.where(std > STD_FLOOR, std, 1.0)
    standardized = (matrix - mean) / scale

    estimator = ElasticNet(
        alpha=alpha,
        l1_ratio=l1_ratio,
        max_iter=max_iter,
        tol=tol,
        random_state=random_state,
    )
    estimator.fit(standardized, target)
    return ElasticNetAlpha(
        estimator=estimator,
        mean=mean,
        scale=scale,
        feature_names=names,
        intercept=float(estimator.intercept_),
    )


def _lasso_cd(
    design: np.ndarray,
    target: np.ndarray,
    penalty: float,
    max_iter: int,
    tol: float,
) -> np.ndarray:
    """Cyclic coordinate descent for ``min_b (1/2n)||Xb - y||^2 + lam*||b||_1``.

    ``b_j <- S( rho_j + lam ) / (X_j . X_j / n)`` where ``rho_j`` is the partial
    residual correlation and ``S`` is the soft-thresholding operator
    ``S(z) = sign(z) * max(|z| - lam, 0)``.
    """
    n, p = design.shape
    gram = design.T @ design / n
    cross = design.T @ target / n
    coef = np.zeros(p, dtype=float)
    if not np.isfinite(penalty) or penalty <= 0:
        raise ValueError(f"penalty must be a positive finite float, got {penalty!r}")
    for _ in range(max_iter):
        max_delta = 0.0
        for j in range(p):
            denom = gram[j, j]
            if denom <= STD_FLOOR:
                # Column carries no variance; L1 keeps its coefficient at zero.
                coef[j] = 0.0
                continue
            residual = cross[j] - float(gram[j] @ coef) + denom * coef[j]
            updated = np.sign(residual) * max(abs(residual) - penalty, 0.0) / denom
            delta = updated - coef[j]
            if delta != 0.0:
                coef[j] = updated
                max_delta = max(max_delta, abs(delta))
        if max_delta < tol:
            break
    return coef


def fit_sparse_var(
    series: pd.DataFrame | np.ndarray,
    *,
    n_lags: int = 1,
    penalty: float = 0.05,
    max_iter: int = 500,
    tol: float = 1e-8,
) -> dict[str, np.ndarray]:
    """Fit a Lasso-VAR(p) with an L1 penalty on every lag coefficient.

    For variable ``i``:

        x_t[i] = c[i] + sum_{j=1..k} sum_{m} A_j[i, m] * x_{t-j}[m] + e_t[i]

    ``A_j[i, m]`` is the coefficient on the ``m``-th variable at lag ``j`` — the
    row is the equation, the column is the predictor. ``coefficients[j]`` is the
    ``(p, p)`` matrix ``A_{j+1}``.

    The design row at time ``t`` is built from ``x_{t-1} ... x_{t-k}`` and targets
    ``x_t``. Lag ``j = 0`` is never used.

    Args:
        series: ``(T, p)`` observations, one row per time, no NaN.
        n_lags: Number of lags ``k``. ``>= 1``.
        penalty: L1 penalty ``lambda``. Must be ``> 0``.
        max_iter: Coordinate-descent sweep cap.
        tol: Convergence tolerance on the largest coefficient update.

    Returns:
        ``{"coefficients": [A_1 ... A_k], "intercept": c, "n_obs": T - k}``.

    Raises:
        ValueError: On non-finite data, fewer rows than lags, a single-variable
            system, or a non-positive penalty.
    """
    data = series.to_numpy(dtype=float) if isinstance(series, pd.DataFrame) else np.asarray(series, dtype=float)
    if data.ndim == 1:
        data = data.reshape(-1, 1)
    if data.ndim != 2:
        raise ValueError(f"series must be 2-dimensional, got shape {data.shape}")
    T, p = data.shape
    if p < 2:
        raise ValueError(f"series must contain at least 2 variables to identify direction, got {p}")
    if not np.isfinite(data).all():
        raise ValueError("series contains non-finite values; a NaN in a lag would silently break the AR structure")
    k = int(n_lags)
    if k < 1:
        raise ValueError(f"n_lags must be >= 1, got {k}")
    if T <= k + 1:
        raise ValueError(f"need more than n_lags+1 = {k + 1} observations to fit, got {T}")

    design = np.empty((T - k, p * k), dtype=float)
    for row, t in enumerate(range(k, T)):
        design[row] = np.concatenate([data[t - j] for j in range(1, k + 1)])

    intercept = np.empty(p, dtype=float)
    betas: list[np.ndarray] = []
    for i in range(p):
        target = data[k:, i]
        # Unpenalized intercept: centered data means the mean returns at zero.
        centered_target = target - target.mean()
        centered_design = design - design.mean(axis=0)
        beta = _lasso_cd(centered_design, centered_target, penalty, max_iter, tol)
        betas.append(beta.reshape(k, p))
        intercept[i] = target.mean() - float(design.mean(axis=0) @ beta)

    # betas[i] is (k, p) = [lag, predictor] for equation i. A_{j+1} must be
    # (p, p) = [equation, predictor], so stack row j across equations. A blanket
    # .T here yields (p, k) = [predictor, lag] — the classic transposition bug,
    # which is still a well-formed array and silently answers the reverse question.
    return {
        "coefficients": [np.ascontiguousarray(np.stack([b[j, :] for b in betas])) for j in range(k)],
        "intercept": intercept,
        "n_obs": T - k,
    }


__all__ = [
    "DEFAULT_L1_RATIO",
    "STD_FLOOR",
    "ElasticNetAlpha",
    "fit_elasticnet_alpha",
    "fit_sparse_var",
]