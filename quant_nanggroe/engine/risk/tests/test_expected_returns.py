"""Tests for expected_returns invariants."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.risk.expected_returns import (
    capm_expected_return,
    ewma_return,
    ewma_weights,
    expected_returns_estimator,
    mean_historical_return,
)


def _returns_panel(n_obs: int = 100, n_assets: int = 5, seed: int = 42) -> pd.DataFrame:
    """Generate a returns panel for testing."""
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_obs, freq="B")
    returns = pd.DataFrame(
        np.random.randn(n_obs, n_assets) * 0.01,
        index=dates,
        columns=[f"ASSET_{i}" for i in range(n_assets)],
    )
    return returns


def _market_returns(n_obs: int = 100, seed: int = 123) -> pd.Series:
    """Generate market returns series."""
    np.random.seed(seed)
    dates = pd.date_range("2024-01-01", periods=n_obs, freq="B")
    return pd.Series(
        np.random.randn(n_obs) * 0.01,
        index=dates,
        name="market",
    )


class TestMeanHistoricalReturn:
    """Tests for mean_historical_return."""
    
    def test_returns_series(self):
        """Returns a Series indexed by asset."""
        returns = _returns_panel()
        result = mean_historical_return(returns)
        assert isinstance(result, pd.Series)
        assert list(result.index) == list(returns.columns)
    
    def test_equals_column_means(self):
        """Result equals column-wise mean."""
        returns = _returns_panel()
        result = mean_historical_return(returns)
        expected = returns.mean()
        pd.testing.assert_series_equal(result, expected)
    
    def test_empty_raises(self):
        """Empty returns raises ValueError."""
        with pytest.raises(ValueError, match="empty"):
            mean_historical_return(pd.DataFrame())


class TestEWMAReturn:
    """Tests for ewma_return."""
    
    def test_returns_series(self):
        """Returns a Series indexed by asset."""
        returns = _returns_panel()
        result = ewma_return(returns, span=20)
        assert isinstance(result, pd.Series)
        assert list(result.index) == list(returns.columns)
    
    def test_weights_sum_to_one(self):
        """EWMA weights sum to 1."""
        n = 50
        for span in [5, 10, 20, 30]:
            weights = ewma_weights(n, span=span)
            assert abs(weights.sum() - 1.0) < 1e-10, f"Weights sum to {weights.sum()} for span={span}"
    
    def test_weights_increasing_for_recent(self):
        """More recent observations get strictly more weight."""
        n = 20
        weights = ewma_weights(n, span=10)
        # Weights should be strictly increasing (older to newer)
        assert np.all(np.diff(weights) > 0), "Weights should increase for more recent observations"
    
    def test_alpha_parameterization(self):
        """Direct alpha parameterization works."""
        returns = _returns_panel(n_obs=30)
        result = ewma_return(returns, alpha=0.3)
        assert isinstance(result, pd.Series)
    
    def test_halflife_parameterization(self):
        """Half-life parameterization works."""
        returns = _returns_panel(n_obs=30)
        result = ewma_return(returns, halflife=10)
        assert isinstance(result, pd.Series)
    
    def test_exactly_one_param_required(self):
        """Exactly one of span/halflife/alpha must be provided."""
        returns = _returns_panel()
        with pytest.raises(ValueError, match="Exactly one"):
            ewma_return(returns)  # None provided
        with pytest.raises(ValueError, match="Exactly one"):
            ewma_return(returns, span=10, halflife=5)  # Two provided
    
    def test_invalid_params_raise(self):
        """Invalid parameter values raise."""
        returns = _returns_panel()
        with pytest.raises(ValueError, match="span must be positive"):
            ewma_return(returns, span=0)
        with pytest.raises(ValueError, match="halflife must be positive"):
            ewma_return(returns, halflife=-1)
        with pytest.raises(ValueError, match="alpha must be in"):
            ewma_return(returns, alpha=1.5)
        with pytest.raises(ValueError, match="alpha must be in"):
            ewma_return(returns, alpha=0)
    
    def test_empty_raises(self):
        """Empty returns raises ValueError."""
        with pytest.raises(ValueError, match="empty"):
            ewma_return(pd.DataFrame(), span=10)


class TestCAPMExpectedReturn:
    """Tests for capm_expected_return."""
    
    def test_returns_series(self):
        """Returns a Series indexed by asset."""
        returns = _returns_panel()
        market = _market_returns()
        result = capm_expected_return(returns, market)
        assert isinstance(result, pd.Series)
        assert list(result.index) == list(returns.columns)
    
    def test_beta_one_equal_returns_equals_market(self):
        """Invariant: beta=1 and equal returns -> CAPM return = market return."""
        # Create asset returns that exactly equal market returns
        market = _market_returns(n_obs=100)
        returns = pd.DataFrame(
            {f"ASSET_{i}": market.values for i in range(3)},
            index=market.index,
        )
        result = capm_expected_return(returns, market, risk_free_rate=0.02)
        market_expected = market.mean()
        
        # All assets should have CAPM return equal to market return
        for asset in result.index:
            assert abs(result[asset] - market_expected) < 1e-10, \
                f"Asset {asset}: CAPM={result[asset]}, Market={market_expected}"
    
    def test_beta_zero_equals_risk_free(self):
        """Asset uncorrelated with market -> return = risk_free_rate."""
        np.random.seed(42)
        market = _market_returns(n_obs=200)
        # Create uncorrelated asset returns
        returns = pd.DataFrame(
            np.random.randn(200, 3) * 0.01,
            index=market.index,
            columns=[f"ASSET_{i}" for i in range(3)],
        )
        risk_free = 0.03
        result = capm_expected_return(returns, market, risk_free_rate=risk_free)
        
        # Betas should be near zero, so CAPM return ~ risk_free
        for asset in result.index:
            assert abs(result[asset] - risk_free) < 0.01, \
                f"Asset {asset}: CAPM={result[asset]}, Rf={risk_free}"
    
    def test_different_risk_free_rates(self):
        """Different risk-free rates produce different results."""
        returns = _returns_panel()
        market = _market_returns()
        result_0 = capm_expected_return(returns, market, risk_free_rate=0.0)
        result_5 = capm_expected_return(returns, market, risk_free_rate=0.05)
        
        # Results should differ by approximately the risk-free rate difference
        diff = result_5 - result_0
        assert (diff > 0.04).all() and (diff < 0.06).all()
    
    def test_empty_raises(self):
        """Empty returns or market raises ValueError."""
        returns = _returns_panel()
        market = _market_returns()
        with pytest.raises(ValueError, match="empty"):
            capm_expected_return(pd.DataFrame(), market)
        with pytest.raises(ValueError, match="empty"):
            capm_expected_return(returns, pd.Series(dtype=float))
    
    def test_insufficient_common_obs_raises(self):
        """Less than 2 common observations raises."""
        returns = pd.DataFrame({"A": [0.01]}, index=[pd.Timestamp("2024-01-01")])
        market = pd.Series([0.01], index=[pd.Timestamp("2024-01-01")])
        with pytest.raises(ValueError, match="at least 2"):
            capm_expected_return(returns, market)


class TestExpectedReturnsEstimator:
    """Tests for unified expected_returns_estimator entry point."""
    
    def test_method_mean_historical(self):
        """Method 'mean_historical' works."""
        returns = _returns_panel()
        result = expected_returns_estimator(returns, method="mean_historical")
        expected = mean_historical_return(returns)
        pd.testing.assert_series_equal(result, expected)
    
    def test_method_ewma(self):
        """Method 'ewma' works with span."""
        returns = _returns_panel()
        result = expected_returns_estimator(returns, method="ewma", span=20)
        expected = ewma_return(returns, span=20)
        pd.testing.assert_series_equal(result, expected)
    
    def test_method_capm(self):
        """Method 'capm' works with market_returns."""
        returns = _returns_panel()
        market = _market_returns()
        result = expected_returns_estimator(returns, method="capm", market_returns=market)
        expected = capm_expected_return(returns, market)
        pd.testing.assert_series_equal(result, expected)
    
    def test_capm_requires_market(self):
        """CAPM method requires market_returns."""
        returns = _returns_panel()
        with pytest.raises(ValueError, match="market_returns required"):
            expected_returns_estimator(returns, method="capm")
    
    def test_unknown_method_raises(self):
        """Unknown method raises ValueError."""
        returns = _returns_panel()
        with pytest.raises(ValueError, match="Unknown method"):
            expected_returns_estimator(returns, method="unknown")


# ── Negative case demonstrations ──────────────────────────────────────────────

def test_ewma_weights_sum_invariant_violation():
    """Demonstration: if we don't normalize, weights don't sum to 1."""
    # This shows what happens without the adjust=True normalization
    n = 20
    alpha = 0.1
    # Raw unnormalized weights
    raw = np.array([alpha * (1 - alpha) ** (n - 1 - i) for i in range(n)])
    assert abs(raw.sum() - 1.0) > 1e-10, "Unnormalized weights should not sum to 1"
    
    # Normalized weights (what we use)
    normalized = raw / raw.sum()
    assert abs(normalized.sum() - 1.0) < 1e-10, "Normalized weights should sum to 1"


def test_capm_beta_one_invariant_violation():
    """Demonstration: if beta calculation is wrong, invariant fails."""
    # This test would fail if we had a bug in beta calculation
    market = _market_returns(n_obs=100)
    returns = pd.DataFrame(
        {f"ASSET_{i}": market.values for i in range(2)},
        index=market.index,
    )
    result = capm_expected_return(returns, market, risk_free_rate=0.0)
    market_expected = market.mean()
    
    # The invariant SHOULD hold
    for asset in result.index:
        assert abs(result[asset] - market_expected) < 1e-10, \
            f"INVARIANT VIOLATION: {asset} CAPM={result[asset]}, market={market_expected}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])