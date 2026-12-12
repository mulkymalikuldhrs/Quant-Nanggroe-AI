"""Tests for risk_models invariants."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.risk.risk_models import (
    cov_estimator,
    ledoit_wolf_shrinkage,
    psd_repair_eigenclip,
    sample_covariance,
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


def _psd_matrix(n: int, seed: int = 123) -> pd.DataFrame:
    """Generate a random PSD matrix."""
    np.random.seed(seed)
    A = np.random.randn(n, n)
    M = A @ A.T + np.eye(n) * 0.1  # Ensure positive definite
    return pd.DataFrame(M, index=[f"A{i}" for i in range(n)], columns=[f"A{i}" for i in range(n)])


def _indefinite_matrix(n: int, seed: int = 456) -> pd.DataFrame:
    """Generate a symmetric matrix with negative eigenvalues."""
    np.random.seed(seed)
    A = np.random.randn(n, n)
    M = A @ A.T  # PSD
    # Make it indefinite by subtracting a multiple of identity
    M = M - np.eye(n) * 2.0
    return pd.DataFrame(M, index=[f"A{i}" for i in range(n)], columns=[f"A{i}" for i in range(n)])


class TestSampleCovariance:
    """Tests for sample_covariance."""
    
    def test_symmetric(self):
        """Sample covariance must be symmetric."""
        returns = _returns_panel()
        cov = sample_covariance(returns)
        np.testing.assert_allclose(cov.values, cov.values.T, atol=1e-10)
    
    def test_psd_min_eigenvalue(self):
        """Sample covariance should be PSD (min eigenvalue >= -1e-10)."""
        returns = _returns_panel(n_obs=200, n_assets=10)
        cov = sample_covariance(returns)
        eigenvals = np.linalg.eigvalsh(cov.values)
        assert eigenvals.min() >= -1e-10, f"Min eigenvalue {eigenvals.min()} < -1e-10"
    
    def test_shape(self):
        """Covariance shape matches number of assets."""
        returns = _returns_panel(n_assets=7)
        cov = sample_covariance(returns)
        assert cov.shape == (7, 7)
    
    def test_empty_raises(self):
        """Empty returns raises ValueError."""
        with pytest.raises(ValueError, match="empty"):
            sample_covariance(pd.DataFrame())
    
    def test_insufficient_obs_raises(self):
        """Less than 2 observations raises ValueError."""
        with pytest.raises(ValueError, match="at least 2"):
            sample_covariance(pd.DataFrame({"A": [0.01]}))


class TestLedoitWolfShrinkage:
    """Tests for ledoit_wolf_shrinkage."""
    
    def test_symmetric(self):
        """Shrunk covariance must be symmetric."""
        returns = _returns_panel()
        cov = ledoit_wolf_shrinkage(returns, shrinkage=0.3)
        np.testing.assert_allclose(cov.values, cov.values.T, atol=1e-10)
    
    def test_psd_min_eigenvalue(self):
        """Shrunk covariance must be PSD (min eigenvalue >= -1e-10)."""
        returns = _returns_panel(n_obs=50, n_assets=10)
        cov = ledoit_wolf_shrinkage(returns, shrinkage=0.5)
        eigenvals = np.linalg.eigvalsh(cov.values)
        assert eigenvals.min() >= -1e-10, f"Min eigenvalue {eigenvals.min()} < -1e-10"
    
    def test_shrinkage_zero_approaches_sample(self):
        """As shrinkage -> 0, result approaches sample covariance."""
        returns = _returns_panel(n_obs=100, n_assets=5)
        sample = sample_covariance(returns)
        shrunk = ledoit_wolf_shrinkage(returns, shrinkage=1e-10)
        np.testing.assert_allclose(shrunk.values, sample.values, atol=1e-6)
    
    def test_shrinkage_one_equals_target(self):
        """Shrinkage = 1 gives exactly the target matrix."""
        returns = _returns_panel(n_assets=4)
        target = _psd_matrix(4)
        cov = ledoit_wolf_shrinkage(returns, shrinkage=1.0, target=target)
        np.testing.assert_allclose(cov.values, target.values, atol=1e-10)
    
    def test_shrinkage_clipped_to_01(self):
        """Shrinkage values outside [0,1] are clipped."""
        returns = _returns_panel()
        sample = sample_covariance(returns)
        target = _psd_matrix(5)
        
        # Negative shrinkage -> sample (clip to 0)
        cov_neg = ledoit_wolf_shrinkage(returns, shrinkage=-0.5)
        np.testing.assert_allclose(cov_neg.values, sample.values, atol=1e-10)
        # >1 shrinkage -> target (clip to 1)
        cov_pos = ledoit_wolf_shrinkage(returns, shrinkage=1.5, target=target)
        np.testing.assert_allclose(cov_pos.values, target.values, atol=1e-10)
    
    def test_empty_raises(self):
        """Empty returns raises ValueError."""
        with pytest.raises(ValueError, match="empty"):
            ledoit_wolf_shrinkage(pd.DataFrame())


class TestPSDRepairEigenclip:
    """Tests for psd_repair_eigenclip."""
    
    def test_repairs_indefinite_matrix(self):
        """Repairs a matrix with negative eigenvalues."""
        indefinite = _indefinite_matrix(5)
        eigenvals_before = np.linalg.eigvalsh(indefinite.values)
        assert eigenvals_before.min() < 0, "Test setup failed: matrix should be indefinite"
        
        repaired = psd_repair_eigenclip(indefinite, min_eigenvalue=1e-8)
        eigenvals_after = np.linalg.eigvalsh(repaired.values)
        
        assert eigenvals_after.min() >= 1e-8 - 1e-12, f"Min eigenvalue {eigenvals_after.min()} < 1e-8"
    
    def test_symmetric_output(self):
        """Output is symmetric."""
        indefinite = _indefinite_matrix(4)
        repaired = psd_repair_eigenclip(indefinite)
        np.testing.assert_allclose(repaired.values, repaired.values.T, atol=1e-10)
    
    def test_preserves_already_psd(self):
        """Already PSD matrix is preserved (up to numerical precision)."""
        psd = _psd_matrix(5)
        repaired = psd_repair_eigenclip(psd, min_eigenvalue=1e-10)
        np.testing.assert_allclose(repaired.values, psd.values, atol=1e-8)
    
    def test_custom_min_eigenvalue(self):
        """Respects custom min_eigenvalue parameter."""
        indefinite = _indefinite_matrix(4)
        repaired = psd_repair_eigenclip(indefinite, min_eigenvalue=0.01)
        eigenvals = np.linalg.eigvalsh(repaired.values)
        assert eigenvals.min() >= 0.01 - 1e-10
    
    def test_non_dataframe_raises(self):
        """Non-DataFrame input raises TypeError."""
        with pytest.raises(TypeError, match="DataFrame"):
            psd_repair_eigenclip(np.eye(3))


class TestCovEstimator:
    """Tests for unified cov_estimator entry point."""
    
    def test_method_sample(self):
        """Method 'sample' returns sample covariance."""
        returns = _returns_panel()
        cov = cov_estimator(returns, method="sample")
        expected = sample_covariance(returns)
        np.testing.assert_allclose(cov.values, expected.values, atol=1e-10)
    
    def test_method_ledoit_wolf(self):
        """Method 'ledoit_wolf' returns shrunk covariance."""
        returns = _returns_panel()
        cov = cov_estimator(returns, method="ledoit_wolf", shrinkage=0.3)
        expected = ledoit_wolf_shrinkage(returns, shrinkage=0.3)
        np.testing.assert_allclose(cov.values, expected.values, atol=1e-10)
    
    def test_method_ledoit_wolf_psd(self):
        """Method 'ledoit_wolf_psd' returns PSD-repaired covariance."""
        returns = _returns_panel(n_obs=30, n_assets=10)  # High-dim, low-obs
        cov = cov_estimator(returns, method="ledoit_wolf_psd", shrinkage=0.5, min_eigenvalue=1e-8)
        eigenvals = np.linalg.eigvalsh(cov.values)
        assert eigenvals.min() >= 1e-8 - 1e-10
    
    def test_unknown_method_raises(self):
        """Unknown method raises ValueError."""
        returns = _returns_panel()
        with pytest.raises(ValueError, match="Unknown method"):
            cov_estimator(returns, method="unknown")


# ── Negative case demonstrations (invariant violations) ───────────────────────

def test_sample_covariance_psd_invariant_violation():
    """Demonstration: if we break PSD repair, min eigenvalue becomes negative."""
    # Create a high-dimensional, low-sample situation where sample cov is not PSD
    np.random.seed(999)
    n_obs = 10
    n_assets = 20
    returns = pd.DataFrame(
        np.random.randn(n_obs, n_assets) * 0.01,
        columns=[f"A{i}" for i in range(n_assets)],
    )
    # Without repair, sample cov can have negative eigenvalues when p > n
    sample_cov = sample_covariance(returns)
    eigenvals = np.linalg.eigvalsh(sample_cov.values)
    # For p > n, the sample covariance is rank-deficient (rank = n_obs - 1)
    # This means there are n_assets - (n_obs - 1) zero eigenvalues
    # Due to numerical precision, some may be slightly negative
    # The test shows the theoretical possibility
    rank = n_obs - 1
    zero_eigenvals = eigenvals[:n_assets - rank]
    # At least some eigenvalues should be near zero (or slightly negative)
    assert np.any(zero_eigenvals < 1e-10), "Expected near-zero or negative eigenvalues for p > n"


def test_psd_repair_negative_case():
    """Demonstration: if we skip repair, negative eigenvalues persist."""
    indefinite = _indefinite_matrix(5)
    eigenvals_before = np.linalg.eigvalsh(indefinite.values)
    assert eigenvals_before.min() < 0, "Test setup: matrix should have negative eigenvalues"
    
    # Without repair, min eigenvalue is still negative
    # This is the negative case - shows what happens without repair
    assert eigenvals_before.min() < -1e-10

if __name__ == "__main__":
    pytest.main([__file__, "-v"])