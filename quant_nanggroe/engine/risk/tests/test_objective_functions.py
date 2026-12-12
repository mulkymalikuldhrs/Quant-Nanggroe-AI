"""Tests for objective_functions invariants."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.risk.objective_functions import (
    ObjectiveResult,
    composite_objective,
    l2_regularization,
    make_l2_objective,
    make_sharpe_objective,
    make_tc_objective,
    make_variance_objective,
    negative_sharpe_ratio,
    portfolio_variance,
    transaction_cost_penalty,
)


def _random_psd(n: int, seed: int = 42) -> np.ndarray:
    """Generate random PSD matrix."""
    np.random.seed(seed)
    A = np.random.randn(n, n)
    return A @ A.T + np.eye(n) * 0.1


def _random_weights(n: int, seed: int = 123) -> np.ndarray:
    """Generate random weights summing to 1."""
    np.random.seed(seed)
    w = np.random.rand(n)
    return w / w.sum()


class TestPortfolioVariance:
    """Tests for portfolio_variance."""
    
    def test_scalar_output(self):
        """Returns a scalar float."""
        w = _random_weights(5)
        cov = _random_psd(5)
        result = portfolio_variance(w, cov)
        assert isinstance(result, float)
        assert np.isscalar(result)
    
    def test_scale_quadratic_invariant(self):
        """Invariant: variance(c * w) = c^2 * variance(w)."""
        w = _random_weights(5)
        cov = _random_psd(5)
        
        base_var = portfolio_variance(w, cov)
        
        for c in [0.5, 2.0, 10.0, 0.1]:
            scaled_w = c * w
            scaled_var = portfolio_variance(scaled_w, cov)
            expected = c ** 2 * base_var
            assert abs(scaled_var - expected) < 1e-10, \
                f"Scale quadratic failed for c={c}: {scaled_var} vs {expected}"
    
    def test_non_negative(self):
        """Variance is non-negative for PSD covariance."""
        w = _random_weights(5)
        cov = _random_psd(5)
        result = portfolio_variance(w, cov)
        assert result >= -1e-10, f"Variance negative: {result}"
    
    def test_zero_weights_zero_variance(self):
        """Zero weights gives zero variance."""
        w = np.zeros(5)
        cov = _random_psd(5)
        result = portfolio_variance(w, cov)
        assert abs(result) < 1e-10
    
    def test_dimension_mismatch_raises(self):
        """Mismatched dimensions raise ValueError."""
        w = np.array([0.5, 0.5])
        cov = _random_psd(3)
        with pytest.raises(ValueError, match="dimension mismatch"):
            portfolio_variance(w, cov)
    
    def test_non_square_cov_raises(self):
        """Non-square covariance raises ValueError."""
        w = np.array([0.5, 0.5])
        cov = np.eye(2, 3)
        with pytest.raises(ValueError, match="square"):
            portfolio_variance(w, cov)


class TestNegativeSharpeRatio:
    """Tests for negative_sharpe_ratio."""
    
    def test_scalar_output(self):
        """Returns a scalar float."""
        w = _random_weights(5)
        mu = np.random.randn(5) * 0.01
        cov = _random_psd(5)
        result = negative_sharpe_ratio(w, mu, cov)
        assert isinstance(result, float)
    
    def test_scale_invariant_zero_rf(self):
        """Invariant: Sharpe(c*w) = Sharpe(w) for c>0 when rf=0."""
        w = _random_weights(5)
        mu = np.random.randn(5) * 0.01
        cov = _random_psd(5)
        
        base_sharpe = -negative_sharpe_ratio(w, mu, cov, risk_free_rate=0.0)
        
        for c in [0.5, 2.0, 10.0, 0.1]:
            scaled_sharpe = -negative_sharpe_ratio(c * w, mu, cov, risk_free_rate=0.0)
            assert abs(scaled_sharpe - base_sharpe) < 1e-10, \
                f"Scale invariance failed for c={c}: {scaled_sharpe} vs {base_sharpe}"
    
    def test_positive_excess_negative_sharpe(self):
        """Positive excess return -> negative Sharpe (since we return negative)."""
        w = np.array([1.0, 0.0, 0.0])
        mu = np.array([0.1, 0.0, 0.0])  # High return on first asset
        cov = np.eye(3) * 0.01  # Low variance
        result = negative_sharpe_ratio(w, mu, cov, risk_free_rate=0.0)
        assert result < 0, f"Expected negative Sharpe, got {result}"
    
    def test_negative_excess_positive_sharpe(self):
        """Negative excess return -> positive Sharpe (negative of negative)."""
        w = np.array([1.0, 0.0, 0.0])
        mu = np.array([-0.1, 0.0, 0.0])
        cov = np.eye(3) * 0.01
        result = negative_sharpe_ratio(w, mu, cov, risk_free_rate=0.0)
        assert result > 0, f"Expected positive (negative Sharpe), got {result}"
    
    def test_risk_free_rate_shifts(self):
        """Risk-free rate shifts excess return."""
        w = _random_weights(4)
        mu = np.array([0.05, 0.03, 0.02, 0.01])
        cov = _random_psd(4)
        
        sharpe_0 = -negative_sharpe_ratio(w, mu, cov, risk_free_rate=0.0)
        sharpe_5 = -negative_sharpe_ratio(w, mu, cov, risk_free_rate=0.05)
        
        # With rf=0.05, excess returns are lower, Sharpe should be lower
        assert sharpe_5 < sharpe_0
    
    def test_dimension_mismatches_raise(self):
        """Various dimension mismatches raise."""
        w = np.array([0.5, 0.5])
        mu = np.array([0.01, 0.02, 0.03])
        cov = _random_psd(2)
        with pytest.raises(ValueError, match="match weights"):
            negative_sharpe_ratio(w, mu, cov)
        
        cov_bad = _random_psd(3)
        with pytest.raises(ValueError, match="dimension mismatch"):
            negative_sharpe_ratio(w, mu[:2], cov_bad)


class TestL2Regularization:
    """Tests for l2_regularization."""
    
    def test_non_negative(self):
        """L2 penalty is non-negative."""
        w = _random_weights(5)
        result = l2_regularization(w, lambda_=1.0)
        assert result >= 0
    
    def test_zero_weights_zero_penalty(self):
        """Zero weights gives zero penalty."""
        w = np.zeros(5)
        result = l2_regularization(w, lambda_=10.0)
        assert result == 0.0
    
    def test_scales_with_lambda(self):
        """Penalty scales linearly with lambda."""
        w = _random_weights(4)
        base = l2_regularization(w, lambda_=1.0)
        for lam in [0.5, 2.0, 10.0]:
            result = l2_regularization(w, lambda_=lam)
            assert abs(result - lam * base) < 1e-10
    
    def test_negative_lambda_raises(self):
        """Negative lambda raises ValueError."""
        w = _random_weights(3)
        with pytest.raises(ValueError, match="non-negative"):
            l2_regularization(w, lambda_=-1.0)


class TestTransactionCostPenalty:
    """Tests for transaction_cost_penalty."""
    
    def test_zero_cost_zero_penalty(self):
        """Zero cost per trade gives zero penalty."""
        w = _random_weights(5)
        cw = _random_weights(5)
        result = transaction_cost_penalty(w, cw, cost_per_trade=0.0)
        assert result == 0.0
    
    def test_no_change_zero_penalty(self):
        """No weight change gives zero penalty."""
        w = _random_weights(5)
        result = transaction_cost_penalty(w, w, cost_per_trade=0.001)
        assert result == 0.0
    
    def test_linear_model(self):
        """Linear cost model: cost * sum(|Δw|)."""
        w = np.array([0.5, 0.5, 0.0])
        cw = np.array([0.0, 0.5, 0.5])
        # Changes: 0.5, 0.0, 0.5 -> sum = 1.0
        result = transaction_cost_penalty(w, cw, cost_per_trade=0.01, cost_model="linear")
        assert abs(result - 0.01) < 1e-10
    
    def test_quadratic_model(self):
        """Quadratic cost model: cost * sum(Δw²)."""
        w = np.array([0.5, 0.5, 0.0])
        cw = np.array([0.0, 0.5, 0.5])
        # Changes: 0.5, 0.0, 0.5 -> sum of squares = 0.5
        result = transaction_cost_penalty(w, cw, cost_per_trade=0.01, cost_model="quadratic")
        assert abs(result - 0.005) < 1e-10
    
    def test_default_current_weights_zero(self):
        """Default current_weights is all zeros."""
        w = np.array([0.2, 0.3, 0.5])
        result = transaction_cost_penalty(w, cost_per_trade=0.01)
        # Sum of weights = 1.0
        assert abs(result - 0.01) < 1e-10
    
    def test_negative_cost_raises(self):
        """Negative cost raises ValueError."""
        w = _random_weights(3)
        with pytest.raises(ValueError, match="non-negative"):
            transaction_cost_penalty(w, cost_per_trade=-0.001)
    
    def test_unknown_model_raises(self):
        """Unknown cost model raises ValueError."""
        w = _random_weights(3)
        with pytest.raises(ValueError, match="Unknown cost_model"):
            transaction_cost_penalty(w, cost_per_trade=0.001, cost_model="cubic")


class TestCompositeObjective:
    """Tests for composite_objective."""
    
    def test_returns_objective_result(self):
        """Returns ObjectiveResult with value and info."""
        w = _random_weights(4)
        mu = np.random.randn(4) * 0.01
        cov = _random_psd(4)
        
        result = composite_objective(w, mu, cov)
        
        assert isinstance(result, ObjectiveResult)
        assert isinstance(result.value, float)
        assert isinstance(result.info, dict)
    
    def test_info_contains_components(self):
        """Info dict contains all component values."""
        w = _random_weights(4)
        mu = np.random.randn(4) * 0.01
        cov = _random_psd(4)
        
        result = composite_objective(w, mu, cov, lambda_l2=0.1, tc_cost=0.001)
        
        assert "neg_sharpe" in result.info
        assert "l2_penalty" in result.info
        assert "tc_penalty" in result.info
        assert "portfolio_return" in result.info
        assert "portfolio_variance" in result.info
    
    def test_value_equals_sum_of_components(self):
        """Total value equals sum of components."""
        w = _random_weights(4)
        mu = np.random.randn(4) * 0.01
        cov = _random_psd(4)
        
        result = composite_objective(w, mu, cov, lambda_l2=0.1, tc_cost=0.001)
        
        expected = result.info["neg_sharpe"] + result.info["l2_penalty"] + result.info["tc_penalty"]
        assert abs(result.value - expected) < 1e-10


class TestCallableFactories:
    """Tests for callable factory functions."""
    
    def test_make_variance_objective(self):
        """Factory returns callable that computes variance."""
        cov = _random_psd(4)
        obj = make_variance_objective(cov)
        w = _random_weights(4)
        result = obj(w)
        expected = portfolio_variance(w, cov)
        assert abs(result - expected) < 1e-10
    
    def test_make_sharpe_objective(self):
        """Factory returns callable that computes negative Sharpe."""
        mu = np.random.randn(4) * 0.01
        cov = _random_psd(4)
        obj = make_sharpe_objective(mu, cov, risk_free_rate=0.02)
        w = _random_weights(4)
        result = obj(w)
        expected = negative_sharpe_ratio(w, mu, cov, 0.02)
        assert abs(result - expected) < 1e-10
    
    def test_make_l2_objective(self):
        """Factory returns callable that computes L2 penalty."""
        obj = make_l2_objective(lambda_=2.0)
        w = _random_weights(4)
        result = obj(w)
        expected = l2_regularization(w, lambda_=2.0)
        assert abs(result - expected) < 1e-10
    
    def test_make_tc_objective(self):
        """Factory returns callable that computes TC penalty."""
        cw = _random_weights(4)
        obj = make_tc_objective(cw, cost_per_trade=0.005, cost_model="linear")
        w = _random_weights(4)
        result = obj(w)
        expected = transaction_cost_penalty(w, cw, 0.005, "linear")
        assert abs(result - expected) < 1e-10


# ── Negative case demonstrations ──────────────────────────────────────────────

def test_variance_scale_quadratic_violation():
    """Demonstration: if variance weren't quadratic, scaling would fail."""
    w = _random_weights(5)
    cov = _random_psd(5)
    
    # This is what a CORRECT implementation does
    base = portfolio_variance(w, cov)
    scaled = portfolio_variance(2.0 * w, cov)
    
    # Invariant holds
    assert abs(scaled - 4.0 * base) < 1e-10
    
    # NEGATIVE CASE: If we had a bug where we didn't square the scale factor
    # (e.g., if variance were linear in weights somehow)
    # This would FAIL the invariant:
    # fake_scaled = 2.0 * base  # WRONG: linear scaling
    # assert abs(fake_scaled - 4.0 * base) > 1e-10  # This would be the violation


def test_sharpe_scale_invariant_violation():
    """Demonstration: if Sharpe weren't scale-invariant, it would fail."""
    w = _random_weights(5)
    mu = np.random.randn(5) * 0.01
    cov = _random_psd(5)
    
    base = -negative_sharpe_ratio(w, mu, cov, risk_free_rate=0.0)
    scaled = -negative_sharpe_ratio(3.0 * w, mu, cov, risk_free_rate=0.0)
    
    # Invariant holds
    assert abs(scaled - base) < 1e-10
    
    # NEGATIVE CASE: If Sharpe scaled with weights (wrong)
    # fake_scaled = 3.0 * base  # WRONG
    # assert abs(fake_scaled - base) > 1e-10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])