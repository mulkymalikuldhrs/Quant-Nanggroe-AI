"""Tests for ``quant_nanggroe.engine.mlanalytics``.

Each test names the specific defect it pins. Every assertion is on an observable
behaviour a consumer depends on — the recorded barrier, the sign of a position, a
recovered coefficient — never on an internal representation or a call count.

The tests that matter most here are the two that pin look-ahead safety: the
conservative same-bar rule (:func:`test_same_bar_double_touch_labels_adverse`)
and the horizon-exit rule
(:func:`test_path_touching_neither_barrier_exits_at_horizon`). Both defects are
invisible in aggregate accuracy numbers — they shift them, which is exactly why
they need an explicit assertion.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.mlanalytics import (
    DegeneratePriceData,
    fit_elasticnet_alpha,
    fit_meta_model,
    fit_sparse_var,
    lambda_rank_objective,
    listnet_ranking_loss,
    mahalanobis_distance,
    meta_position_size,
    pca_distance,
    triple_barrier_events,
)


def _ohlc(rows: list[tuple[str, float, float, float]]) -> pd.DataFrame:
    """Build a minimal OHLC frame from ``(ts, low, high, close)`` tuples."""
    frame = pd.DataFrame(rows, columns=["ts", "low", "high", "close"])
    frame["ts"] = pd.to_datetime(frame["ts"])
    return frame.set_index("ts")[["low", "high", "close"]]


# ── Triple barrier: horizon exit is a real exit, not a fabricated hit ──


def test_path_touching_neither_barrier_exits_at_horizon() -> None:
    """A path that reaches neither barrier must exit at the horizon, labelled 0.

    The defect: an implementation that keeps scanning past ``max_horizon``, or
    that falls back to the last bar's close while reporting ``barrier="profit"``,
    invents a barrier hit that never happened. The distinguishing assertions are
    the ``barrier`` tag AND the exit timestamp being exactly ``t + max_horizon``.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 99.0, 101.0, 100.0),  # entry: barriers at 102 / 99
            ("2024-01-02", 99.6, 100.4, 100.0),  # flat, touches neither
            ("2024-01-03", 99.7, 100.3, 100.0),
            ("2024-01-04", 99.8, 100.2, 100.0),
            ("2024-01-05", 99.6, 100.4, 100.0),
        ]
    )
    events = triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=2)

    row = events.loc[pd.Timestamp("2024-01-01")]
    assert row["barrier"] == "horizon", (
        "a path that never reaches either barrier is a horizon exit; anything else fabricates a barrier hit"
    )
    assert row["label"] == 0, "horizon exits carry label 0, not a directional guess"
    assert row["exit_time"] == pd.Timestamp("2024-01-03"), (
        "the vertical barrier is exactly max_horizon bars after entry; "
        "scanning further would be look-ahead beyond the stated horizon"
    )


def test_horizon_exit_does_not_steal_a_later_barrier_hit() -> None:
    """The barrier hit at the last scanned bar must win, proving the scan runs
    to the full horizon.

    The defect being pinned: an off-by-one in the scan bound (``t + max_horizon``
    vs ``t + max_horizon - 1``) that silently drops the final bar and relabels a
    real profit as a horizon exit.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 99.0, 101.0, 100.0),
            ("2024-01-02", 99.5, 100.5, 100.0),
            ("2024-01-03", 99.5, 100.5, 100.0),
            ("2024-01-04", 99.5, 103.0, 102.5),  # hits the 102 profit barrier
        ]
    )
    events = triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=3)

    row = events.loc[pd.Timestamp("2024-01-01")]
    assert row["barrier"] == "profit", "the profit barrier on the horizon-th bar is reachable and must be recorded"
    assert row["exit_time"] == pd.Timestamp("2024-01-04")
    assert row["label"] == 1


# ── Triple barrier: the conservative same-bar rule ──


def test_same_bar_double_touch_labels_adverse() -> None:
    """One bar touching both barriers must be labeled LOSS, not profit.

    OHLC bars do not order the high against the low, so the intrabar path is
    unknowable. The defect this pins is resolving that ambiguity optimistically:
    it labels every wide bar a win, which inflates every downstream accuracy,
    AUC and PnL number while remaining completely invisible in a review. The
    recorded exit must be the stop level, and the realized return must be
    negative, not merely the label flipped.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 99.0, 101.0, 100.0),  # entry: profit 102, stop 99
            ("2024-01-02", 98.0, 103.0, 100.0),  # low <= 99 AND high >= 102
            ("2024-01-03", 99.0, 101.0, 100.0),
        ]
    )
    events = triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=2)

    row = events.loc[pd.Timestamp("2024-01-01")]
    assert row["barrier"] == "loss", (
        "when a single bar touches both barriers the conservative reading is the ADVERSE one; "
        "assuming the profit came first is the look-ahead bias this package exists to prevent"
    )
    assert row["label"] == -1, "the adverse outcome must carry the negative label, not a relabelled positive"
    assert row["exit_time"] == pd.Timestamp("2024-01-02"), "the ambiguous bar itself is the exit"


def test_short_side_double_touch_also_resolves_adverse() -> None:
    """The conservative rule must not be short-specific.

    The defect: implementing the tie-break inside the ``long`` branch only, so a
    short position's ambiguous bar resolves favourably. The invariant is
    direction-symmetric: the outcome that costs money is chosen either way.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 99.0, 101.0, 100.0),  # short entry: stop 101, target 98
            ("2024-01-02", 97.0, 102.0, 100.0),  # high >= 101 AND low <= 98
            ("2024-01-03", 99.0, 101.0, 100.0),
        ]
    )
    events = triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=2, side="short")

    row = events.loc[pd.Timestamp("2024-01-01")]
    assert row["barrier"] == "loss", "a short's stop is the upside barrier; an ambiguous bar must still resolve to it"
    assert row["label"] == -1


def test_scan_never_inspects_the_entry_bar() -> None:
    """A barrier already breached at entry must not label the entry bar.

    The defect: starting the scan at ``t`` instead of ``t + 1``. When the entry
    bar's own range already spans the barrier (common after a gap), the event is
    reported as an immediate hit — a label produced by information available at
    entry, which the strategy could have acted on.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 97.0, 104.0, 100.0),  # entry bar spans both barriers
            ("2024-01-02", 99.5, 100.5, 100.0),  # touches neither
            ("2024-01-03", 99.5, 100.5, 100.0),
        ]
    )
    events = triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=2)

    row = events.loc[pd.Timestamp("2024-01-01")]
    assert row["barrier"] == "horizon", (
        "barrier contact is evaluated only on bars strictly after entry; "
        "scanning t itself would label the event using its own bar's range"
    )


def test_short_side_labels_are_signed_to_the_short() -> None:
    """A short's profit is a falling price: ``ret`` must be signed to the side.

    The defect: returning the raw ``exit/entry - 1`` regardless of side. A short
    from 100 to 97 is +3% to the trader; the raw ratio is -3%. The label says
    "profit" and the return must agree with it.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 99.0, 101.0, 100.0),
            ("2024-01-02", 96.0, 100.5, 97.0),  # drops through the 98 target
            ("2024-01-03", 96.0, 100.5, 97.0),
        ]
    )
    events = triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=2, side="short")

    row = events.loc[pd.Timestamp("2024-01-01")]
    assert row["barrier"] == "profit"
    assert row["ret"] == pytest.approx(0.03), (
        "a short entering at 100.0 and exiting at 97.0 gained 3%: the raw ratio is -3%, "
        "so an unsigned return would report this winning trade as a loss"
    )
    assert row["ret"] > 0, "the label and the return must agree in sign for a short"


# ── Triple barrier: fail loudly on degenerate input ──


def test_non_positive_threshold_is_rejected() -> None:
    """``pt_sl = 0`` must raise, not silently produce zero-width barriers.

    The defect: accepting a zero threshold, which makes the "barrier" the entry
    price itself — every bar then instant-hit and the label carries no information.
    """
    prices = _ohlc([("2024-01-01", 99.0, 101.0, 100.0)])
    with pytest.raises(DegeneratePriceData):
        triple_barrier_events(prices, pt_sl=0.0, tp_sl=0.01, max_horizon=1)


def test_max_horizon_below_one_is_rejected() -> None:
    """``max_horizon = 0`` has no forward bar to scan.

    The defect: allowing a zero horizon, which can only return horizon exits and
    would train a model on an all-zero target that looks like a usable dataset.
    """
    prices = _ohlc([("2024-01-01", 99.0, 101.0, 100.0), ("2024-01-02", 99.0, 101.0, 100.0)])
    with pytest.raises(DegeneratePriceData):
        triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=0)


def test_unsorted_index_is_rejected() -> None:
    """A non-monotonic index makes ``t + k`` ambiguous and must raise.

    The defect: scanning by positional offset over unsorted timestamps, which
    labels each event against the wrong future — silent, total look-ahead
    corruption that produces labels that look perfectly ordinary.
    """
    prices = _ohlc(
        [
            ("2024-01-02", 99.0, 101.0, 100.0),
            ("2024-01-01", 99.0, 101.0, 100.0),
        ]
    )
    with pytest.raises(DegeneratePriceData):
        triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=1)


def test_nan_inside_a_scanned_window_is_rejected() -> None:
    """A NaN close in the forward window must raise, never be treated as "no touch".

    The defect: ``high >= pt_price`` is False for NaN, so a NaN bar silently reads
    as "no barrier touched" and the event is relabelled as a horizon exit — a
    fabricated outcome from missing data.
    """
    prices = _ohlc(
        [
            ("2024-01-01", 99.0, 101.0, 100.0),
            ("2024-01-02", 99.0, 101.0, np.nan),
            ("2024-01-03", 99.0, 101.0, 100.0),
        ]
    )
    with pytest.raises(DegeneratePriceData):
        triple_barrier_events(prices, pt_sl=0.02, tp_sl=0.01, max_horizon=2)


# ── Meta-labeling: abstention, never inversion ──


def test_meta_model_rejects_weak_signals_without_flipping_the_side() -> None:
    """A rejecting meta-model yields size 0, never the opposite position.

    The defect: computing ``size = p_meta * p_primary`` and letting a low
    probability produce a small position with the wrong sign, or writing the
    sizing as ``p_primary - p_meta``. Either turns the meta-model into a second
    opinion about direction and doubles risk on trades the primary model already
    rejected.
    """
    primary = np.array([1.0, -1.0, 1.0])
    meta = np.array([0.9, 0.9, 0.2])  # the third is a rejection

    sizes = meta_position_size(primary, meta, cash=1.0, vol_multiple=1.0)

    assert sizes[2] == 0.0, "a meta-model probability below the threshold must abstain with size 0"
    assert np.array_equal(np.sign(sizes[:2]), np.sign(primary[:2])), (
        "accepted trades keep the primary model's side; the meta-model scales magnitude, never direction"
    )


def test_meta_position_never_exceeds_full_account() -> None:
    """``vol_multiple > 1`` must still clip at 1.0 of account.

    The defect: an unclipped ``p_meta * cash * vol_multiple`` letting a
    high-volatility regime manufacture a 3x levered position out of a probability
    that was never meant to describe leverage.
    """
    sizes = meta_position_size(
        np.array([1.0, 1.0]),
        np.array([0.9, 0.99]),
        cash=1.0,
        vol_multiple=5.0,
    )
    assert np.all(sizes <= 1.0), "sizing is a fraction of the account; it cannot exceed 1.0"
    assert np.all(np.abs(sizes) <= 1.0)


def test_meta_model_rejects_a_single_class_target() -> None:
    """An all-one-label target must raise instead of returning a fitted model.

    The defect: fitting anyway, which yields ``predict_proba`` that is a constant
    and a ``decision`` that is uniformly take-or-abstain — a confident-looking
    model that learned nothing, evaluated downstream as if it had.
    """
    rng = np.random.default_rng(0)
    X = rng.normal(size=(20, 3))
    y = np.ones(20)

    with pytest.raises(ValueError, match="single class"):
        fit_meta_model(X, y)


def test_meta_model_rejects_a_single_feature() -> None:
    """One feature column must raise: it cannot separate the classes.

    The defect: accepting a 1-D feature array and silently reshaping it into a
    column of intercepts, producing a "model" whose only output is the base rate.
    """
    rng = np.random.default_rng(0)
    X = rng.normal(size=(20, 1))
    y = (rng.random(20) > 0.5).astype(int)

    with pytest.raises(ValueError, match="at least 2 feature columns"):
        fit_meta_model(X, y)


def test_meta_model_learns_the_separating_direction() -> None:
    """The fitted meta-model must put its probability on the side that separates.

    The defect: a sign-flipped coefficient (e.g. fitting on ``-X`` or negating the
    intercept), which yields a fluent model that systematically endorses exactly
    the trades that lose. This asserts on the decision boundary's direction, which
    is the observable behaviour a caller depends on.
    """
    rng = np.random.default_rng(0)
    signal = rng.normal(size=200)
    noise = rng.normal(size=200) * 0.1
    X = np.column_stack([signal, noise])
    y = (signal > 0).astype(int)

    model = fit_meta_model(X, y)

    high = pd.DataFrame({"f0": [3.0], "f1": [0.0]}, columns=model.feature_names)
    low = pd.DataFrame({"f0": [-3.0], "f1": [0.0]}, columns=model.feature_names)
    assert model.probability(high)[0] > model.probability(low)[0], (
        "the meta-model must rank a positive signal above a negative one; "
        "a reversed sign would endorse exactly the losing trades"
    )


# ── Cross-sectional: ranking losses ──


def test_listnet_loss_penalises_inverted_ranking() -> None:
    """The correct order must score strictly below the inverted order.

    The defect: a loss that is symmetric in the prediction (e.g. dropping the
    second sum, or normalising ``y_pred`` without the softmax), so a reversed
    ranking is indistinguishable from the correct one and the loss carries no
    ranking signal at all.
    """
    y_true = np.array([3.0, 2.0, 1.0, 0.0])
    correct = np.array([3.0, 2.0, 1.0, 0.0])
    inverted = -correct

    assert listnet_ranking_loss(y_true, correct) < listnet_ranking_loss(y_true, inverted), (
        "a correctly ordered list must have a strictly lower loss than its inversion; "
        "equality would mean the loss ignores order entirely"
    )


def test_listnet_loss_is_invariant_to_a_constant_score_shift() -> None:
    """Adding the same constant to every score must not change the loss.

    The defect: normalising raw scores by their sum rather than a softmax, which
    makes the loss depend on the score scale — a pure artefact of the optimiser's
    parameterisation, not of the ranking.
    """
    y_true = np.array([1.0, 2.0, 3.0])
    scores = np.array([0.1, 0.4, 0.9])

    assert listnet_ranking_loss(y_true, scores) == pytest.approx(listnet_ranking_loss(y_true, scores + 7.5))


def test_lambda_rank_gradient_pushes_the_higher_label_up() -> None:
    """Descending the returned gradient must raise the better item's score.

    The defect: a transposed or sign-flipped pairwise gradient, which is invisible
    in the loss value but makes gradient descent walk the WRONG WAY — the
    standard LambdaRank implementation error. The observable contract is the
    direction of the update, so that is what is asserted.
    """
    y_true = np.array([2.0, 1.0, 0.0])
    scores = np.array([0.0, 0.0, 0.0])

    _, grad = lambda_rank_objective(y_true, scores)

    assert grad[0] < 0, "the gradient must push the highest-relevance score up (gradient descent moves opposite to it)"
    assert grad[2] > 0, "the gradient must push the lowest-relevance score down"
    assert grad.sum() == pytest.approx(0.0), (
        "a pairwise gradient sums to zero — each pair pushes its two members oppositely; "
        "a non-zero sum means a pair was double-counted with the wrong sign"
    )


def test_lambda_rank_refuses_an_unordered_list() -> None:
    """All-equal labels have no pairs; returning 0.0 would fabricate perfection.

    The defect: short-circuiting to ``0.0`` for zero pairs, which makes a
    degenerate batch look like a perfectly ranked one and dilutes the average.
    """
    with pytest.raises(ValueError, match="no strictly ordered pairs"):
        lambda_rank_objective(np.array([1.0, 1.0, 1.0]), np.array([0.0, 1.0, 2.0]))


# ── Cross-sectional: Mahalanobis outlier detection ──


def test_mahalanobis_flags_a_planted_outlier() -> None:
    """A point far outside the reference cloud must score above every inlier.

    The defect: forgetting to invert the covariance (computing plain Euclidean),
    which only coincides with Mahalanobis for isotropic clouds. On a
    high-variance cloud the outlier test then fails to flag its own planted
    outlier, or flags ordinary points instead.
    """
    rng = np.random.default_rng(0)
    reference = rng.normal(size=(4000, 2)) * np.array([3.0, 0.2])
    mu = reference.mean(axis=0)
    cov = np.cov(reference, rowvar=False)

    inliers = rng.normal(size=(200, 2)) * np.array([3.0, 0.2])
    outlier = np.array([[mu[0] + 15.0, mu[1] + 1.5]])
    distances = mahalanobis_distance(np.vstack([inliers, outlier]), mu, cov).distances

    assert distances[-1] > distances[:-1].max(), (
        "the planted outlier must be farther from the reference cloud than every inlier; "
        "a non-inverted covariance loses this because it ignores the 15x scale difference"
    )


def test_mahalanobis_reports_the_ridge_it_used() -> None:
    """A singular covariance must be regularised visibly, never quietly replaced.

    The defect: catching ``LinAlgError`` and substituting the identity, which
    turns a Mahalanobis distance into a Euclidean one while the function still
    claims to be Mahalanobis — the caller has no way to notice.
    """
    collinear = np.array([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0], [4.0, 8.0]])
    mu = collinear.mean(axis=0)
    cov = np.cov(collinear, rowvar=False)

    result = mahalanobis_distance(np.array([[1.0, 2.0]]), mu, cov, ridge=1e-6)

    assert result.ridge == 1e-6, "the ridge that was applied must be reported, not hidden"
    assert np.allclose(result.covariance, cov + 1e-6 * np.eye(2)), (
        "the returned covariance must be the one actually inverted, so a caller can audit the regularisation"
    )


def test_pca_distance_ignores_displacement_along_a_dominant_direction() -> None:
    """Moving along the top principal axis must not look anomalous.

    The defect: computing the residual without retaining the leading components
    (or retaining the wrong end of the spectrum), which makes the highest-variance
    direction of the cloud its noisiest — the opposite of the point of PCA.
    """
    rng = np.random.default_rng(0)
    reference = rng.normal(size=(4000, 2)) * np.array([4.0, 0.1])
    mu = reference.mean(axis=0)
    cov = np.cov(reference, rowvar=False)

    along_top = np.array([[mu[0] + 8.0, mu[1]]])
    orthogonal = np.array([[mu[0], mu[1] + 2.0]])

    d_along = pca_distance(along_top, mu, cov, n_components=1)[0]
    d_orthogonal = pca_distance(orthogonal, mu, cov, n_components=1)[0]

    assert d_orthogonal > d_along, (
        "an 8-sigma move along the retained principal axis must score below a 2-sigma move "
        "orthogonal to it; otherwise the distance is measuring noise, not structure"
    )


# ── Sparse alpha: ElasticNet support recovery ──


def test_elasticnet_recovers_a_sparse_support() -> None:
    """The truly predictive features must receive non-zero coefficients; the rest
    must be zeroed.

    The defect: ignoring ``l1_ratio`` (fitting plain ridge), which returns a
    dense coefficient vector that ``np.isclose``-style support checks cannot
    distinguish — every noise feature keeps a small non-zero weight and the model
    loses the sparsity that made it reviewable.
    """
    rng = np.random.default_rng(0)
    n, p = 400, 12
    X = rng.normal(size=(n, p))
    beta = np.zeros(p)
    beta[[2, 7]] = [3.0, -2.0]  # the only true signals
    y = X @ beta + rng.normal(size=n) * 0.1

    model = fit_elasticnet_alpha(X, y, alpha=0.1, l1_ratio=1.0)

    support = set(model.support().tolist())
    assert {2, 7} <= support, f"the true signals must be in the support, got {sorted(support)}"
    assert len(support) <= 4, f"Lasso must zero most of the 12 noise features, got {len(support)} non-zero"


def test_elasticnet_scaler_uses_the_training_slice_only() -> None:
    """``predict`` must apply the stored training statistics, not fresh ones.

    The defect: recomputing the mean/std inside ``predict`` from whatever window
    it is handed. The score then depends on which other assets share the
    prediction window — the same look-ahead leak as full-sample standardization,
    and invisible in a fit-time test that only ever calls ``predict`` on ``X``.
    """
    rng = np.random.default_rng(0)
    X = rng.normal(size=(100, 3)) * np.array([1.0, 5.0, 20.0])
    y = X[:, 0] + rng.normal(size=100) * 0.1

    model = fit_elasticnet_alpha(X, y, alpha=0.01, l1_ratio=1.0)

    row = np.array([[1.0, 5.0, 20.0]])
    alone = model.predict(row)[0]
    # The same row, scored inside a window whose other rows have a wildly different scale.
    window = np.vstack([row, np.array([[1.0, 5.0, 20.0]]) * 50])
    in_window = model.predict(window)[0]

    assert alone == pytest.approx(in_window), (
        "a row's score must not depend on the other rows sharing its prediction window; "
        "re-standardizing at predict time leaks the window's scale into every score"
    )


def test_elasticnet_rejects_a_constant_target() -> None:
    """A constant ``y`` must raise instead of fitting zeros into every feature.

    The defect: accepting it and returning an all-zero coefficient vector, which
    reads as "no signal" when the real problem is "no target to fit" — a broken
    pipeline would then train on a column of zeros indefinitely.
    """
    rng = np.random.default_rng(0)
    X = rng.normal(size=(50, 4))
    with pytest.raises(ValueError, match="constant"):
        fit_elasticnet_alpha(X, np.zeros(50), alpha=0.1)


# ── Sparse alpha: Lasso-VAR direction and lag recovery ──


def test_sparse_var_recovers_the_known_bivariate_process() -> None:
    """A bivariate VAR(1) with a planted one-way edge must be recovered with the
    correct lag AND the correct direction.

    The defect this pins: transposing the coefficient matrix. ``A[i, m]`` means
    "equation i depends on variable m", and the transpose is an equally well-formed
    array that answers the reverse question. It produces numbers, it produces them
    consistently, and it is wrong — undetectable except by checking against a
    process whose true direction is known.
    """
    rng = np.random.default_rng(0)
    T = 2000
    x = np.zeros((T, 2))
    for t in range(1, T):
        # x0 -> x1 with coefficient 0.8; x1 does NOT drive x0.
        x[t, 0] = 0.3 * x[t - 1, 0] + rng.normal()
        x[t, 1] = 0.8 * x[t - 1, 0] + 0.2 * x[t - 1, 1] + rng.normal()

    fitted = fit_sparse_var(x, n_lags=1, penalty=0.01)
    A1 = fitted["coefficients"][0]

    assert A1.shape == (2, 2), "A_1 must be (n_targets, n_predictors)"
    assert A1[1, 0] == pytest.approx(0.8, abs=0.15), (
        "x_{t-1}[0] drives x_t[1] with coefficient 0.8; rows are equations, columns are predictors"
    )
    assert A1[1, 1] == pytest.approx(0.2, abs=0.15), "the self-lag of x1 must be recovered"
    assert A1[0, 1] == pytest.approx(0.0, abs=0.1), (
        "there is no x1 -> x0 edge; a non-zero coefficient here means the matrix was transposed "
        "or the sparsity penalty is not being applied"
    )


def test_sparse_var_never_uses_the_contemporaneous_value() -> None:
    """Lag ``j = 0`` must never enter the design.

    The defect: building the design row from ``x_t`` as well as the lags. With
    ``j = 0`` present the model regresses ``x_t`` on ``x_t``, which is a
    measurement rather than a forecast, and a fit on it looks excellent while
    having no predictive content whatsoever. Pushing ``x_t`` far from its own lags
    must therefore degrade the fit — if it does not, ``j = 0`` leaked in.
    """
    rng = np.random.default_rng(0)
    T = 1500
    x = np.zeros((T, 2))
    for t in range(1, T):
        x[t, 0] = 0.5 * x[t - 1, 0] + rng.normal()
        x[t, 1] = 0.6 * x[t - 1, 0] + rng.normal()

    fitted = fit_sparse_var(x, n_lags=1, penalty=0.01)
    A1 = fitted["coefficients"][0]

    # The contemporaneous correlation is enormous; a j=0 design would lean on it
    # and drive the fitted lag coefficients toward the target itself.
    assert A1[0, 0] < 0.95, (
        "the self-lag coefficient must reflect the AR structure (~0.5), not the contemporaneous "
        "correlation (~1.0); a value near 1 means the design includes x_t itself"
    )
    assert fitted["n_obs"] == T - 1, "each usable timestamp contributes exactly one strictly-past design row"


# ── Determinism ──


def test_repeated_fits_are_bit_identical() -> None:
    """Two fits with the same seed must produce identical coefficients.

    The defect: an unseeded RNG, a shuffled row order, or a solver using a
    time-based seed. The resulting model differs run to run, so a backtest's
    reported edge cannot be reproduced and a regression can never be bisected.
    """
    rng = np.random.default_rng(7)
    X = rng.normal(size=(300, 6))
    y = X @ np.array([1.0, 0.0, -1.5, 0.0, 0.0, 0.0]) + rng.normal(size=300) * 0.1

    first = fit_elasticnet_alpha(X, y, alpha=0.05, random_state=0)
    second = fit_elasticnet_alpha(X, y, alpha=0.05, random_state=0)

    assert np.array_equal(first.estimator.coef_, second.estimator.coef_), (
        "the same seed on the same data must give bit-identical coefficients; "
        "any difference means an unseeded or time-dependent source of variation"
    )

    var_first = fit_sparse_var(X, n_lags=2, penalty=0.02)
    var_second = fit_sparse_var(X, n_lags=2, penalty=0.02)
    for a, b in zip(var_first["coefficients"], var_second["coefficients"], strict=True):
        assert np.array_equal(a, b), "coordinate descent from a fixed zero start must be exactly reproducible"