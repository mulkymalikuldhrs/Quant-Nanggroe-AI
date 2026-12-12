"""
Tests for Implied Volatility implementation (Wave E6).
"""

import math

import pytest

from quant_nanggroe.engine.options.black_scholes import price as bs_price
from quant_nanggroe.engine.options.implied_vol import (
    OptionType,
    implied_vol,
    verify_inversion,
)


class TestImpliedVol:
    """Test implied volatility computation."""

    def test_inversion_atm_call(self):
        """Test IV inverts BS price for ATM call."""
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.2
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call")
        assert abs(sigma - sigma_imp) < 1e-8

    def test_inversion_atm_put(self):
        """Test IV inverts BS price for ATM put."""
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.2
        p = bs_price(S, K, T, r, sigma, "put")
        sigma_imp = implied_vol(p, S, K, T, r, "put")
        assert abs(sigma - sigma_imp) < 1e-8

    def test_inversion_various_strikes(self):
        """Test IV inversion for various strikes."""
        S, T, r, sigma = 100.0, 1.0, 0.05, 0.2
        for K in [80.0, 90.0, 100.0, 110.0, 120.0]:
            for opt_type in ["call", "put"]:
                p = bs_price(S, K, T, r, sigma, opt_type)
                sigma_imp = implied_vol(p, S, K, T, r, opt_type)
                err = abs(sigma - sigma_imp)
                assert err < 1e-8, f"K={K}, {opt_type}: error={err}"

    def test_inversion_various_maturities(self):
        """Test IV inversion for various maturities."""
        S, K, r, sigma = 100.0, 100.0, 0.05, 0.2
        for T in [0.1, 0.25, 0.5, 1.0, 2.0, 5.0]:
            for opt_type in ["call", "put"]:
                p = bs_price(S, K, T, r, sigma, opt_type)
                sigma_imp = implied_vol(p, S, K, T, r, opt_type)
                err = abs(sigma - sigma_imp)
                assert err < 1e-8, f"T={T}, {opt_type}: error={err}"

    def test_inversion_various_volatilities(self):
        """Test IV inversion for various volatilities."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        for sigma in [0.05, 0.1, 0.2, 0.3, 0.5, 1.0]:
            for opt_type in ["call", "put"]:
                p = bs_price(S, K, T, r, sigma, opt_type)
                sigma_imp = implied_vol(p, S, K, T, r, opt_type)
                err = abs(sigma - sigma_imp)
                assert err < 1e-8, f"sigma={sigma}, {opt_type}: error={err}"

    def test_inversion_various_rates(self):
        """Test IV inversion for various interest rates."""
        S, K, T, sigma = 100.0, 100.0, 1.0, 0.2
        for r in [0.0, 0.01, 0.05, 0.1, -0.01]:
            for opt_type in ["call", "put"]:
                p = bs_price(S, K, T, r, sigma, opt_type)
                sigma_imp = implied_vol(p, S, K, T, r, opt_type)
                err = abs(sigma - sigma_imp)
                assert err < 1e-8, f"r={r}, {opt_type}: error={err}"

    def test_verify_inversion_function(self):
        """Test the verify_inversion helper function."""
        err = verify_inversion(100.0, 100.0, 1.0, 0.05, 0.2, "call")
        assert err < 1e-8

        err = verify_inversion(100.0, 100.0, 1.0, 0.05, 0.2, "put")
        assert err < 1e-8


class TestImpliedVolEdgeCases:
    """Test edge cases and error conditions."""

    def test_price_below_intrinsic_call(self):
        """Test error when call price below intrinsic."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        intrinsic = S - K * math.exp(-r * T)
        with pytest.raises(ValueError, match="below intrinsic"):
            implied_vol(intrinsic - 0.01, S, K, T, r, "call")

    def test_price_below_intrinsic_put(self):
        """Test error when put price below intrinsic."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        intrinsic = K * math.exp(-r * T) - S
        with pytest.raises(ValueError, match="below intrinsic"):
            implied_vol(intrinsic - 0.01, S, K, T, r, "put")

    def test_price_above_upper_bound_call(self):
        """Test error when call price above upper bound."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        with pytest.raises(ValueError, match="above upper bound"):
            implied_vol(S + 0.01, S, K, T, r, "call")

    def test_price_above_upper_bound_put(self):
        """Test error when put price above upper bound."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        upper = K * math.exp(-r * T)
        with pytest.raises(ValueError, match="above upper bound"):
            implied_vol(upper + 0.01, S, K, T, r, "put")

    def test_zero_time_to_maturity(self):
        """Test error for zero/negative time."""
        with pytest.raises(ValueError, match="Time to maturity must be positive"):
            implied_vol(10.0, 100.0, 100.0, 0.0, 0.05, "call")
    def test_zero_spot(self):
        """Test error for zero spot."""
        with pytest.raises(ValueError, match="Price .* above upper bound"):
            implied_vol(10.0, 0.0, 100.0, 1.0, 0.05, "call")
        """Test that intrinsic price returns zero vol."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        # Call intrinsic
        intrinsic_call = max(S - K * math.exp(-r * T), 0.0)
        sigma = implied_vol(intrinsic_call, S, K, T, r, "call", tol=1e-6)
        assert sigma < 1e-4

        # Put intrinsic
        intrinsic_put = max(K * math.exp(-r * T) - S, 0.0)
        sigma = implied_vol(intrinsic_put, S, K, T, r, "put", tol=1e-6)
        assert sigma < 1e-4

    def test_deep_itm_call(self):
        """Test deep ITM call."""
        S, K, T, r, sigma = 200.0, 100.0, 1.0, 0.05, 0.2
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call")
        assert abs(sigma - sigma_imp) < 1e-6

    def test_deep_otm_call(self):
        """Test deep OTM call."""
        S, K, T, r, sigma = 50.0, 100.0, 1.0, 0.05, 0.2
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call")
        assert abs(sigma - sigma_imp) < 1e-6

    def test_high_volatility(self):
        """Test high volatility."""
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 2.0
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call")
        assert abs(sigma - sigma_imp) < 1e-6

    def test_low_volatility(self):
        """Test very low volatility."""
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.01
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call")
        assert abs(sigma - sigma_imp) < 2e-5


class TestImpliedVolNumerical:
    """Test numerical properties."""

    def test_newton_convergence(self):
        """Test Newton-Raphson converges quickly for well-behaved cases."""
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.2
        p = bs_price(S, K, T, r, sigma, "call")
        # Should converge in few iterations
        sigma_imp = implied_vol(p, S, K, T, r, "call", max_iter=10)
        assert abs(sigma - sigma_imp) < 1e-8

    def test_bisection_fallback(self):
        """Test bisection fallback works when Newton fails."""
        # Create a case where Newton might struggle (very low vol, near intrinsic)
        S, K, T, r = 100.0, 100.0, 0.01, 0.05  # Very short maturity
        sigma = 0.02
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call", max_iter=5)  # Force fallback
        assert abs(sigma - sigma_imp) < 1e-6

    def test_tolerance_parameter(self):
        """Test custom tolerance parameter."""
        S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.2
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp_loose = implied_vol(p, S, K, T, r, "call", tol=1e-4)
        sigma_imp_tight = implied_vol(p, S, K, T, r, "call", tol=1e-12)
        assert abs(sigma - sigma_imp_loose) < 1e-4
        assert abs(sigma - sigma_imp_tight) < 1e-10


class TestImpliedVolKnownValues:
    """Test against known reference values."""

    def test_known_atm_call(self):
        """Test known ATM call price -> IV."""
        # S=100, K=100, T=1, r=0.05, sigma=0.2 -> price=10.45058357218633
        p = 10.45058357218633
        sigma_imp = implied_vol(p, 100.0, 100.0, 1.0, 0.05, "call")
        assert abs(sigma_imp - 0.2) < 1e-8

    def test_known_atm_put(self):
        """Test known ATM put price -> IV."""
        # S=100, K=100, T=1, r=0.05, sigma=0.2 -> price=5.57352627679398
        p = 5.57352627679398
        sigma_imp = implied_vol(p, 100.0, 100.0, 1.0, 0.05, "put")
        assert abs(sigma_imp - 0.2) < 1e-8

    def test_otm_call(self):
        """Test OTM call."""
        # S=100, K=110, T=1, r=0.05, sigma=0.3
        S, K, T, r, sigma = 100.0, 110.0, 1.0, 0.05, 0.3
        p = bs_price(S, K, T, r, sigma, "call")
        sigma_imp = implied_vol(p, S, K, T, r, "call")
        assert abs(sigma - sigma_imp) < 1e-8

    def test_itm_put(self):
        """Test ITM put."""
        S, K, T, r, sigma = 100.0, 110.0, 1.0, 0.05, 0.25
        p = bs_price(S, K, T, r, sigma, "put")
        sigma_imp = implied_vol(p, S, K, T, r, "put")
        assert abs(sigma - sigma_imp) < 1e-8


if __name__ == "__main__":
    pytest.main([__file__, "-v"])