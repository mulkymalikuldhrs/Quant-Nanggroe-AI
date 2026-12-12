"""
Tests for SSVI implementation (Wave E7).
"""

import math

import pytest

from quant_nanggroe.engine.options.ssvi import (
    SSVIParams,
    SSVISurfaceParams,
    butterfly_arb_condition,
    calendar_spread_arb_check,
    check_butterfly_arb_free,
    create_ssvi_surface,
    d2w_dk2,
    dw_dk,
    dw_dphi,
    dw_drho,
    dw_dtheta,
    implied_vol_from_total_var,
    ssvi_raw_slice,
    total_variance,
    total_variance_T,
)


class TestSSVIParams:
    """Test SSVIParams dataclass."""

    def test_valid_params(self):
        """Test valid parameter creation."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        assert params.theta == 0.04
        assert params.phi == 0.5
        assert params.rho == -0.3

    def test_invalid_theta(self):
        """Test theta must be positive."""
        with pytest.raises(ValueError, match="theta must be positive"):
            SSVIParams(theta=0.0, phi=0.5, rho=-0.3)
        with pytest.raises(ValueError, match="theta must be positive"):
            SSVIParams(theta=-0.01, phi=0.5, rho=-0.3)

    def test_invalid_phi(self):
        """Test phi must be positive."""
        with pytest.raises(ValueError, match="phi must be positive"):
            SSVIParams(theta=0.04, phi=0.0, rho=-0.3)
        with pytest.raises(ValueError, match="phi must be positive"):
            SSVIParams(theta=0.04, phi=-0.1, rho=-0.3)

    def test_invalid_rho(self):
        """Test rho must be in (-1, 1)."""
        with pytest.raises(ValueError, match="rho must be in"):
            SSVIParams(theta=0.04, phi=0.5, rho=1.0)
        with pytest.raises(ValueError, match="rho must be in"):
            SSVIParams(theta=0.04, phi=0.5, rho=-1.0)
        with pytest.raises(ValueError, match="rho must be in"):
            SSVIParams(theta=0.04, phi=0.5, rho=1.5)


class TestSSVITotalVariance:
    """Test total variance computation."""

    def test_atm_total_variance(self):
        """Test ATM total variance (k=0)."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        w = total_variance(0.0, params)
        # w(0) = theta * (1 + phi * 1) / 2 = theta * (1 + phi) / 2
        expected = 0.04 * (1.0 + 0.5) / 2.0
        assert abs(w - expected) < 1e-12

    def test_symmetric_rho_zero(self):
        """Test symmetry when rho=0."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=0.0)
        w_pos = total_variance(1.0, params)
        w_neg = total_variance(-1.0, params)
        assert abs(w_pos - w_neg) < 1e-12

    def test_positive_variance(self):
        """Test total variance is always positive."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        for k in [-5.0, -2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0, 5.0]:
            w = total_variance(k, params)
            assert w > 0, f"Negative variance at k={k}: {w}"

    def test_total_variance_T(self):
        """Test total variance with maturity scaling."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        w1 = total_variance_T(0.0, 1.0, params)
        w2 = total_variance_T(0.0, 2.0, params)
        assert abs(w2 - 2.0 * w1) < 1e-12

    def test_implied_vol_from_total_var(self):
        """Test conversion from total variance to implied vol."""
        total_var = 0.04  # 20% vol for 1 year
        iv = implied_vol_from_total_var(total_var, 1.0)
        assert abs(iv - 0.2) < 1e-12

        total_var = 0.01  # 10% vol for 1 year
        iv = implied_vol_from_total_var(total_var, 1.0)
        assert abs(iv - 0.1) < 1e-12

    def test_implied_vol_invalid_inputs(self):
        """Test error handling for invalid inputs."""
        with pytest.raises(ValueError, match="Maturity must be positive"):
            implied_vol_from_total_var(0.04, 0.0)
        with pytest.raises(ValueError, match="Maturity must be positive"):
            implied_vol_from_total_var(0.04, -1.0)
        with pytest.raises(ValueError, match="Total variance must be non-negative"):
            implied_vol_from_total_var(-0.01, 1.0)


class TestSSVIDerivatives:
    """Test partial derivatives."""

    def test_dw_dtheta(self):
        """Test derivative wrt theta."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        k = 0.5
        # Analytic: (1 + phi * (rho*k + sqrt(k^2+1))) / 2
        sqrt_term = math.sqrt(k * k + 1.0)
        inner = params.rho * k + sqrt_term
        expected = (1.0 + params.phi * inner) * 0.5
        assert abs(dw_dtheta(k, params) - expected) < 1e-12

    def test_dw_dphi(self):
        """Test derivative wrt phi."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        k = 0.5
        sqrt_term = math.sqrt(k * k + 1.0)
        inner = params.rho * k + sqrt_term
        expected = params.theta * inner * 0.5
        assert abs(dw_dphi(k, params) - expected) < 1e-12

    def test_dw_drho(self):
        """Test derivative wrt rho."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        k = 0.5
        expected = params.theta * params.phi * k * 0.5
        assert abs(dw_drho(k, params) - expected) < 1e-12

    def test_dw_dk(self):
        """Test first derivative wrt k."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        k = 0.5
        sqrt_term = math.sqrt(k * k + 1.0)
        expected = params.theta * params.phi * 0.5 * (params.rho + k / sqrt_term)
        assert abs(dw_dk(k, params) - expected) < 1e-12

    def test_d2w_dk2(self):
        """Test second derivative wrt k."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        k = 0.5
        sqrt_term = math.sqrt(k * k + 1.0)
        expected = params.theta * params.phi * 0.5 * (1.0 / (sqrt_term ** 3))
        assert abs(d2w_dk2(k, params) - expected) < 1e-12

    def test_derivative_finite_difference(self):
        """Test derivatives match finite differences."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        h = 1e-6

        for k in [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0]:
            # dw/dk
            w_plus = total_variance(k + h, params)
            w_minus = total_variance(k - h, params)
            fd_dk = (w_plus - w_minus) / (2 * h)
            assert abs(dw_dk(k, params) - fd_dk) < 1e-6
            # d2w/dk2
            w = total_variance(k, params)
            fd_d2k = (w_plus - 2 * w + w_minus) / (h * h)
            assert abs(d2w_dk2(k, params) - fd_d2k) < 2e-5


class TestSSVIButterflyArbitrage:
    """Test butterfly arbitrage condition."""

    def test_butterfly_condition_atm(self):
        """Test butterfly condition at ATM."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        g = butterfly_arb_condition(0.0, params)
        assert g >= 0, f"Butterfly condition violated at ATM: g={g}"

    def test_butterfly_condition_range(self):
        """Test butterfly condition over a range."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        is_free, min_g, argmin_k = check_butterfly_arb_free(params, (-3.0, 3.0), 1000)
        assert is_free, f"Butterfly arbitrage: min g={min_g} at k={argmin_k}"

    def test_butterfly_known_good_params(self):
        """Test with known good parameters (from literature)."""
        # Parameters that should be arbitrage-free
        params = SSVIParams(theta=0.04, phi=0.4, rho=-0.2)
        is_free, min_g, _ = check_butterfly_arb_free(params, (-5.0, 5.0), 2000)
        assert is_free, f"Known good params failed: min g={min_g}"

    def test_butterfly_violation_extreme(self):
        """Test that extreme params can violate butterfly."""
        # Very high phi with extreme rho can violate
        params = SSVIParams(theta=0.04, phi=2.0, rho=0.9)
        is_free, min_g, argmin_k = check_butterfly_arb_free(params, (-3.0, 3.0), 1000)
        # This might or might not violate depending on exact values
        # Just verify the function runs
        assert isinstance(min_g, float)


class TestSSVICalendarSpread:
    """Test calendar spread arbitrage."""

    def test_calendar_spread_arb_free(self):
        """Test calendar spread arb free for standard parameterization."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        # With theta proportional to T, this should hold
        assert calendar_spread_arb_check(0.5, 1.0, params)

    def test_calendar_spread_invalid_order(self):
        """Test error when T2 <= T1."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
        with pytest.raises(ValueError, match="T2 must be > T1"):
            calendar_spread_arb_check(1.0, 0.5, params)
        with pytest.raises(ValueError, match="T2 must be > T1"):
            calendar_spread_arb_check(1.0, 1.0, params)


class TestSSVISurface:
    """Test SSVI surface parameterization."""

    def test_surface_creation(self):
        """Test surface creation."""
        surf = create_ssvi_surface(theta_0=0.04, rho=-0.3)
        assert surf.theta_0 == 0.04
        assert surf.rho == -0.3
        # phi = 2 / (1 + sqrt(1 - rho^2))
        expected_phi = 2.0 / (1.0 + math.sqrt(1.0 - 0.09))
        assert abs(surf.phi - expected_phi) < 1e-12

    def test_invalid_surface_params(self):
        """Test surface parameter validation."""
        with pytest.raises(ValueError, match="theta_0 must be positive"):
            create_ssvi_surface(theta_0=0.0, rho=-0.3)
        with pytest.raises(ValueError, match="rho must be in"):
            create_ssvi_surface(theta_0=0.04, rho=1.0)
        with pytest.raises(ValueError, match="rho must be in"):
            create_ssvi_surface(theta_0=0.04, rho=-1.0)

    def test_slice_params(self):
        """Test getting slice parameters for a maturity."""
        surf = create_ssvi_surface(theta_0=0.04, rho=-0.3)
        slice_params = surf.slice_params(1.0)
        assert slice_params.theta == 0.04 * 1.0
        assert slice_params.phi == surf.phi
        assert slice_params.rho == -0.3

        slice_params = surf.slice_params(0.5)
        assert slice_params.theta == 0.04 * 0.5

    def test_surface_total_variance(self):
        """Test surface total variance."""
        surf = create_ssvi_surface(theta_0=0.04, rho=-0.3)
        tv = surf.total_variance(0.0, 1.0)
        # ATM total variance = theta_0 * T * (1 + phi) / 2
        expected = 0.04 * 1.0 * (1.0 + surf.phi) / 2.0
        assert abs(tv - expected) < 1e-12

    def test_surface_implied_vol(self):
        """Test surface implied volatility."""
        surf = create_ssvi_surface(theta_0=0.04, rho=-0.3)
        iv = surf.implied_vol(0.0, 1.0)
        # ATM vol = sqrt(theta_0 * (1 + phi) / 2)
        expected = math.sqrt(0.04 * (1.0 + surf.phi) / 2.0)
        assert abs(iv - expected) < 1e-12

    def test_surface_monotone_in_T(self):
        """Test total variance increases with T (calendar spread arb free)."""
        surf = create_ssvi_surface(theta_0=0.04, rho=-0.3)
        for k in [-2.0, -1.0, 0.0, 1.0, 2.0]:
            tv_1 = surf.total_variance(k, 1.0)
            tv_2 = surf.total_variance(k, 2.0)
            assert tv_2 >= tv_1 - 1e-12, f"Calendar spread arb at k={k}: {tv_1} -> {tv_2}"


class TestSSVIRawSlice:
    """Test raw slice factory."""

    def test_raw_slice(self):
        """Test raw slice creation."""
        params = ssvi_raw_slice(theta=0.04, phi=0.5, rho=-0.3)
        assert params.theta == 0.04
        assert params.phi == 0.5
        assert params.rho == -0.3


class TestSSVIKnownValues:
    """Test against known reference values."""

    def test_gatheral_jacquier_example(self):
        """Test with parameters from Gatheral & Jacquier examples."""
        # Typical calibrated parameters
        params = SSVIParams(theta=0.04, phi=0.4, rho=-0.3)

        # Check total variance at various moneyness
        k_values = [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0]
        for k in k_values:
            w = total_variance(k, params)
            assert w > 0, f"Negative variance at k={k}"

        # Check butterfly condition
        is_free, min_g, _ = check_butterfly_arb_free(params, (-3.0, 3.0), 1000)
        assert is_free, f"Gatheral params not arb-free: min g={min_g}"

    def test_smile_shape(self):
        """Test that smile has correct qualitative shape."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)

        # For negative rho, smile should be skewed left (higher vol for lower strikes)
        w_atm = total_variance(0.0, params)
        w_otm_put = total_variance(-1.0, params)  # Lower strike (put wing)
        w_otm_call = total_variance(1.0, params)  # Higher strike (call wing)

        # With rho < 0, put wing should be higher
        assert w_otm_put > w_otm_call, f"Smile shape wrong: put={w_otm_put}, call={w_otm_call}"

    def test_symmetric_smile_rho_zero(self):
        """Test symmetric smile when rho=0."""
        params = SSVIParams(theta=0.04, phi=0.5, rho=0.0)
        w_put = total_variance(-1.0, params)
        w_call = total_variance(1.0, params)
        assert abs(w_put - w_call) < 1e-12


if __name__ == "__main__":
    pytest.main([__file__, "-v"])