"""F-06: PBO/CSCV must separate a real edge from an overfit search."""

from __future__ import annotations

import numpy as np
import pytest

from quant_nanggroe.engine.backtest.pbo import compute_pbo
from quant_nanggroe.engine.backtest.psr import deflated_sharpe_ratio


def test_a_dominant_edge_has_low_pbo():
    rng = np.random.default_rng(7)
    noise = rng.normal(0.0, 0.01, size=(480, 6))
    matrix = np.column_stack([rng.normal(0.002, 0.005, 480), noise])
    result = compute_pbo(matrix, n_blocks=8)
    assert result.n_splits == 70
    assert result.pbo < 0.2


def test_a_pure_noise_search_sits_near_one_half():
    rng = np.random.default_rng(11)
    matrix = rng.normal(0.0, 0.01, size=(480, 8))
    result = compute_pbo(matrix, n_blocks=8)
    assert 0.2 <= result.pbo <= 0.8


def test_single_configuration_is_refused():
    with pytest.raises(ValueError, match="two configurations"):
        compute_pbo(np.zeros((100, 1)))


def test_odd_block_count_is_refused():
    with pytest.raises(ValueError, match="even"):
        compute_pbo(np.zeros((100, 3)), n_blocks=7)


def test_dsr_honours_an_explicit_independent_trial_count():
    rng = np.random.default_rng(3)
    returns = rng.normal(0.001, 0.01, size=300)
    one = deflated_sharpe_ratio(returns, num_trials=1, num_independent_trials=1)
    three = deflated_sharpe_ratio(returns, num_trials=3, num_independent_trials=3)
    assert three.num_independent_trials == 3
    assert three.dsr <= one.dsr


def test_psr_uses_consistent_units_for_annualized_sharpe():
    """A benchmark equal to the observed annualized Sharpe must give PSR 0.5.

    Regression: annualized Sharpe was fed into the per-period PSR expansion,
    which saturated every real return series at PSR/DSR ~1.0.
    """
    from quant_nanggroe.engine.backtest.psr import (
        estimate_sharpe,
        probabilistic_sharpe_ratio,
    )

    rng = np.random.default_rng(5)
    returns = rng.normal(0.0005, 0.01, size=500)
    sr_ann = estimate_sharpe(returns)
    psr = probabilistic_sharpe_ratio(returns, sharpe_benchmark=sr_ann)
    assert abs(psr.psr - 0.5) < 0.01
    assert psr.psr < 0.99

    dsr = deflated_sharpe_ratio(returns, num_trials=3, num_independent_trials=3)
    assert 0.0 < dsr.dsr < 0.99
