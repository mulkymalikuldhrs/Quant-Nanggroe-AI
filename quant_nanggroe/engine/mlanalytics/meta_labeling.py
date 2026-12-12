"""Meta-labeling: a second model that sizes an existing trade, never reverses it.

Lopez de Prado's meta-labeling (AFML, ch. 7): a *primary* model proposes a side
(long/short). The meta-model's job is a binary decision — "is this primary
signal worth taking?" — expressed as a probability ``p_meta in [0, 1]``. It never
chooses direction. Direction is the primary model's exclusive job.

Formulas
--------
The meta-model is a logistic regression on the primary signal's features::

    z     = w0 + f . w            # linear score, f is the feature matrix, w its coefficient vector
    p     = 1 / (1 + exp(-z))    # sigmoid(z), the probability the trade is worth taking

Position sizing turns that probability into a fraction of cash to risk::

    size = p_meta * p_primary * cash * vol_multiple

where ``p_primary`` is ``+1`` (long) or ``-1`` (short) — the SIGN of the position
is taken from ``p_primary`` alone and ``p_meta`` only ever scales it. The result
is clipped to ``[-1, 1]`` so no probability and no vol multiple can manufacture a
position larger than the full account.

Why the sign cannot flip
------------------------
``size`` is ``p_primary * (positive magnitude)``. The magnitude is
``p_meta * cash * vol_multiple`` with all three factors non-negative, so it is
non-negative, and therefore ``sign(size) == sign(p_primary)`` for every non-zero
size. A meta-model that says "this long is bad" produces size ``0`` — it abstains.
It never produces a short. That is the entire point: the meta-model is a
variance-reducing filter on a model that already knows direction, and turning it
into a second opinion about direction would double the position risk and break
the accounting (a flipped sign is an unhedged reversal with no stop).

Look-ahead safety
------------------
:func:`fit_meta_model` fits only on the rows it is handed. The caller MUST
exclude rows whose feature window overlaps the forward window of the label they
are paired with — otherwise the model learns from prices it would not have had
at decision time. Purged/embargoed splits are the caller's responsibility; this
module does not guess them. It is given ``X`` and ``y`` already aligned and
already split, and it never looks at anything else.

Determinism
-----------
``random_state`` is a required-explicit parameter defaulting to ``0``.
:class:`~sklearn.linear_model.LogisticRegression` with the default ``lbfgs``
solver is deterministic anyway; the seed is pinned so a future solver swap (or a
``liblinear``/``saga`` caller) stays reproducible. No wall-clock, no network, no
unseeded RNG.

Failures are loud
-----------------
Degenerate input raises ``ValueError`` instead of returning a confident
one-class classifier: an all-one-label ``y``, a single feature, NaN or infinite
features, non-binary labels, empty input, or fewer samples than classes.

References
----------
Lopez de Prado, M. (2018), "Advances in Financial Machine Learning", Wiley,
Chapter 7 ("The Meta-Labeling Problem").
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

#: ``p_meta`` at or below this is treated as a rejection (no position).
META_REJECT_THRESHOLD: Final[float] = 0.5


@dataclass(frozen=True, slots=True)
class MetaModel:
    """A fitted meta-labeler plus the columns needed to reproduce its input.

    Attributes:
        estimator: The fitted :class:`~sklearn.linear_model.LogisticRegression`.
        feature_names: Feature column names in the order ``estimator`` expects.
        reject_threshold: ``p_meta <= reject_threshold`` means "do not trade".
    """

    estimator: LogisticRegression
    feature_names: tuple[str, ...]
    reject_threshold: float

    def probability(self, features: pd.DataFrame) -> np.ndarray:
        """Return the probability each row's primary trade is worth taking.

        Args:
            features: Frame carrying exactly ``feature_names`` as columns.

        Returns:
            Array of ``p_meta in [0, 1]``, one per row, in input order.
        """
        missing = [c for c in self.feature_names if c not in features.columns]
        if missing:
            raise ValueError(f"features missing model columns: {missing}")
        X = features.loc[:, list(self.feature_names)].to_numpy(dtype=float)
        if not np.isfinite(X).all():
            raise ValueError("features contain non-finite values; the fitted coefficients assume finite input")
        return self.estimator.predict_proba(X)[:, 1]

    def decision(self, features: pd.DataFrame) -> np.ndarray:
        """Return ``+1`` (take the primary trade) or ``0`` (abstain) per row.

        A rejected row is ``0`` — never ``-1``. See the module docstring: the
        meta-model does not hold a short opinion.
        """
        return (self.probability(features) > self.reject_threshold).astype(int)


def _as_feature_matrix(X: pd.DataFrame | np.ndarray) -> tuple[np.ndarray, tuple[str, ...]]:
    """Validate features and return ``(matrix, column_names)``."""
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
        raise ValueError(
            f"X must have at least 2 feature columns, got {matrix.shape[1]}; "
            "a single feature cannot separate the classes and would make every probability degenerate"
        )
    if not np.isfinite(matrix).all():
        raise ValueError("X contains non-finite values; NaN/inf features would be silently imputed or ignored")
    return matrix, names


def fit_meta_model(
    X: pd.DataFrame | np.ndarray,
    y: np.ndarray | pd.Series,
    *,
    random_state: int = 0,
    reject_threshold: float = META_REJECT_THRESHOLD,
    C: float = 1.0,
) -> MetaModel:
    """Fit the binary meta-model that decides whether to take a primary trade.

    The target ``y`` must be binary: ``1`` for "primary signal was profitable",
    ``0`` for "primary signal failed". Degenerate targets are rejected outright —
    see the module docstring for why a one-class fit is worse than an error.

    Args:
        X: Feature matrix, one row per primary signal. Two or more columns.
        y: Binary target aligned row-for-row with ``X``.
        random_state: Explicit seed; pinned so the fit is reproducible.
        reject_threshold: ``p_meta`` at or below which the trade is rejected.
        C: Inverse L2 regularization strength passed to sklearn.

    Returns:
        A fitted :class:`MetaModel`.

    Raises:
        ValueError: On degenerate features or a non-binary / one-class target.
    """
    matrix, names = _as_feature_matrix(X)
    target = np.asarray(y, dtype=float).ravel()

    if matrix.shape[0] != target.shape[0]:
        raise ValueError(f"X has {matrix.shape[0]} rows but y has {target.shape[0]}")
    if matrix.shape[0] == 0:
        raise ValueError("X is empty; nothing to fit")
    if not np.isfinite(target).all():
        raise ValueError("y contains non-finite values")
    uniq = np.unique(target)
    if not np.isin(uniq, (0.0, 1.0)).all():
        raise ValueError(f"y must be binary (0/1); found values {uniq[:5].tolist()}")
    if uniq.size < 2:
        raise ValueError(
            f"y has a single class {uniq.tolist()}; a one-class target has no decision boundary "
            "and any 'probability' would be fabricated"
        )

    estimator = LogisticRegression(
        C=C,
        max_iter=1000,
        random_state=random_state,
        solver="lbfgs",
    )
    estimator.fit(matrix, target)
    return MetaModel(
        estimator=estimator,
        feature_names=names,
        reject_threshold=float(reject_threshold),
    )


def meta_position_size(
    p_primary: np.ndarray | pd.Series,
    p_meta: np.ndarray | np.ndarray,
    *,
    cash: float = 1.0,
    vol_multiple: float = 1.0,
    reject_threshold: float = META_REJECT_THRESHOLD,
) -> np.ndarray:
    """Size each primary trade by the meta-model's confidence.

    ``size = p_meta * p_primary * cash * vol_multiple``, clipped to ``[-1, 1]``.
    Three invariants hold for every input:

    1. **Rejection is zero.** ``p_meta <= reject_threshold`` yields ``0.0``.
    2. **The side never flips.** ``sign(size) == sign(p_primary)`` whenever
       ``size != 0`` — the meta-model can only scale or abstain.
    3. **The magnitude is bounded** by ``1.0``, so ``vol_multiple`` can never
       lever a position past the full account.

    Args:
        p_primary: ``+1`` for long, ``-1`` for short, one per trade.
        p_meta: Meta-model probabilities in ``[0, 1]``, one per trade.
        cash: Cash budget scalar; the result is a fraction of it.
        vol_multiple: Volatility scaling multiplier; non-negative.
        reject_threshold: ``p_meta`` at or below which the trade is rejected.

    Returns:
        Signed position sizes aligned with the inputs.

    Raises:
        ValueError: If the arrays are misaligned, ``p_primary`` is not in
            ``{-1, +1}``, or ``p_meta`` is outside ``[0, 1]``.
    """
    primary = np.asarray(p_primary, dtype=float).ravel()
    meta = np.asarray(p_meta, dtype=float).ravel()
    if primary.shape != meta.shape:
        raise ValueError(f"p_primary has {primary.shape[0]} entries but p_meta has {meta.shape[0]}")
    if not np.isin(primary, (-1.0, 1.0)).all():
        raise ValueError(f"p_primary must be +1 (long) or -1 (short); got {np.unique(primary)[:5].tolist()}")
    if not np.isfinite(meta).all() or (meta < 0).any() or (meta > 1).any():
        raise ValueError(f"p_meta must be finite and within [0, 1]; got range [{np.nanmin(meta)}, {np.nanmax(meta)}]")
    if cash < 0:
        raise ValueError(f"cash must be non-negative, got {cash!r}")
    if vol_multiple < 0:
        raise ValueError(f"vol_multiple must be non-negative, got {vol_multiple!r}")

    accepted = meta > reject_threshold
    magnitude = np.where(accepted, meta, 0.0) * cash * vol_multiple
    return np.clip(primary * magnitude, -1.0, 1.0)


__all__ = [
    "META_REJECT_THRESHOLD",
    "MetaModel",
    "fit_meta_model",
    "meta_position_size",
]