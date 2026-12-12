"""
Tests for Black-Scholes implementation (Wave E5).
"""

import math

import pytest

from quant_nanggroe.engine.options.black_scholes import (
    OptionType,
    greeks,
    price,
    put_call_parity_check,
    verify_greeks_finite_difference,
)

# Known reference values for S=100, K=100, r=0.05, sigma=0.2, T=1
# From standard BS calculators / hand computation
REF_S = 100.0
REF_K = 100.0
REF_T = 1.0
REF_R = 0.05
REF_SIGMA = 0.2

# Reference prices (computed from standard BS formula)
REF_CALL_PRICE = 10.450583572185565
REF_PUT_PRICE = 5.573526022256971


class TestBlackScholesPrice:
    """Test Black-Scholes price function."""

    def test_call_price_atm(self):
        """Test ATM call price matches reference."""
        c = price(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "call")
        assert abs(c - REF_CALL_PRICE) < 1e-10

    def test_put_price_atm(self):
        """Test ATM put price matches reference."""
        p = price(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "put")
        assert abs(p - REF_PUT_PRICE) < 1e-10

    def test_put_call_parity(self):
        """Test put-call parity holds to 1e-8."""
        parity_diff = put_call_parity_check(REF_S, REF_K, REF_T, REF_R, REF_SIGMA)
        assert parity_diff < 1e-8

    def test_put_call_parity_various(self):
        """Test put-call parity for various parameters."""
        test_cases = [
            (100.0, 90.0, 0.5, 0.03, 0.25),
            (100.0, 110.0, 2.0, 0.02, 0.15),
            (50.0, 55.0, 0.25, 0.04, 0.4),
            (100.0, 100.0, 0.1, 0.01, 0.5),
        ]
        for S, K, T, r, sigma in test_cases:
            diff = put_call_parity_check(S, K, T, r, sigma)
            assert diff < 1e-8, f"Parity failed for S={S}, K={K}, T={T}, r={r}, sigma={sigma}: diff={diff}"

    def test_expiration_call(self):
        """Test call price at expiration."""
        assert price(110.0, 100.0, 0.0, 0.05, 0.2, "call") == 10.0
        assert price(90.0, 100.0, 0.0, 0.05, 0.2, "call") == 0.0
        assert price(100.0, 100.0, 0.0, 0.05, 0.2, "call") == 0.0

    def test_expiration_put(self):
        """Test put price at expiration."""
        assert price(90.0, 100.0, 0.0, 0.05, 0.2, "put") == 10.0
        assert price(110.0, 100.0, 0.0, 0.05, 0.2, "put") == 0.0
        assert price(100.0, 100.0, 0.0, 0.05, 0.2, "put") == 0.0

    def test_zero_volatility(self):
        """Test price with zero volatility."""
        S, K, T, r = 100.0, 100.0, 1.0, 0.05
        forward = S * math.exp(r * T)
        c = price(S, K, T, r, 0.0, "call")
        p = price(S, K, T, r, 0.0, "put")
        expected_c = math.exp(-r * T) * max(forward - K, 0.0)
        expected_p = math.exp(-r * T) * max(K - forward, 0.0)
        assert abs(c - expected_c) < 1e-10
        assert abs(p - expected_p) < 1e-10

    def test_deep_itm_otm(self):
        """Test deep ITM/OTM options."""
        # Deep ITM call
        c = price(200.0, 100.0, 1.0, 0.05, 0.2, "call")
        assert c > 95.0  # Near intrinsic

        # Deep OTM call
        c = price(50.0, 100.0, 1.0, 0.05, 0.2, "call")
        assert c < 1.0

        # Deep ITM put
        p = price(50.0, 100.0, 1.0, 0.05, 0.2, "put")
        assert p > 45.0

        # Deep OTM put
        p = price(200.0, 100.0, 1.0, 0.05, 0.2, "put")
        assert p < 1.0


class TestBlackScholesGreeks:
    """Test Black-Scholes Greeks."""

    def test_call_greeks_atm(self):
        """Test call Greeks at ATM."""
        g = greeks(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "call")

        # Delta should be ~0.6 for ATM call
        assert 0.5 < g["delta"] < 0.7
        # Gamma positive
        assert g["gamma"] > 0
        # Theta negative (time decay)
        assert g["theta"] < 0
        # Vega positive
        assert g["vega"] > 0
        # Rho positive for call
        assert g["rho"] > 0

    def test_put_greeks_atm(self):
        """Test put Greeks at ATM."""
        g = greeks(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "put")

        # Delta should be ~-0.4 for ATM put
        assert -0.5 < g["delta"] < -0.3
        # Gamma positive (same as call)
        assert g["gamma"] > 0
        # Theta negative
        assert g["theta"] < 0
        # Vega positive (same as call)
        assert g["vega"] > 0
        # Rho negative for put
        assert g["rho"] < 0

    def test_gamma_same_call_put(self):
        """Gamma should be identical for call and put."""
        g_call = greeks(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "call")
        g_put = greeks(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "put")
        assert abs(g_call["gamma"] - g_put["gamma"]) < 1e-12

    def test_vega_same_call_put(self):
        """Vega should be identical for call and put."""
        g_call = greeks(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "call")
        g_put = greeks(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "put")
        assert abs(g_call["vega"] - g_put["vega"]) < 1e-12

    def test_greeks_finite_difference_call(self):
        """Test call Greeks match finite difference to 1e-4."""
        err = verify_greeks_finite_difference(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "call")
        for greek, e in err.items():
            assert e < 1e-4, f"{greek} FD error {e} >= 1e-4"

    def test_greeks_finite_difference_put(self):
        """Test put Greeks match finite difference to 1e-4."""
        err = verify_greeks_finite_difference(REF_S, REF_K, REF_T, REF_R, REF_SIGMA, "put")
        for greek, e in err.items():
            assert e < 1e-4, f"{greek} FD error {e} >= 1e-4"

    def test_greeks_various_strikes(self):
        """Test Greeks for various strikes."""
        for K in [80.0, 90.0, 100.0, 110.0, 120.0]:
            for opt_type in ["call", "put"]:
                err = verify_greeks_finite_difference(REF_S, K, REF_T, REF_R, REF_SIGMA, opt_type)
                for greek, e in err.items():
                    assert e < 1e-4, f"{greek} FD error {e} >= 1e-4 for K={K}, {opt_type}"

    def test_greeks_various_maturities(self):
        """Test Greeks for various maturities."""
        for T in [0.1, 0.25, 0.5, 1.0, 2.0]:
            for opt_type in ["call", "put"]:
                err = verify_greeks_finite_difference(REF_S, REF_K, T, REF_R, REF_SIGMA, opt_type)
                for greek, e in err.items():
                    assert e < 1e-4, f"{greek} FD error {e} >= 1e-4 for T={T}, {opt_type}"

    def test_greeks_expiration(self):
        """Test Greeks at expiration."""
        g_call = greeks(110.0, 100.0, 0.0, 0.05, 0.2, "call")
        assert g_call["delta"] == 1.0
        assert g_call["gamma"] == 0.0
        assert g_call["theta"] == 0.0
        assert g_call["vega"] == 0.0
        assert g_call["rho"] == 0.0

        g_put = greeks(90.0, 100.0, 0.0, 0.05, 0.2, "put")
        assert g_put["delta"] == -1.0
        assert g_put["gamma"] == 0.0


class TestBlackScholesEdgeCases:
    """Test edge cases."""

    def test_invalid_option_type(self):
        """Test invalid option type raises error."""
        with pytest.raises((ValueError, KeyError)):
            price(100.0, 100.0, 1.0, 0.05, 0.2, "invalid")  # type: ignore

    def test_negative_time(self):
        """Test negative time to maturity."""
        # Should handle gracefully (treated as expiration)
        c = price(100.0, 100.0, -0.1, 0.05, 0.2, "call")
        assert c == 0.0

    def test_negative_volatility(self):
        """Test negative volatility treated as zero."""
        c = price(100.0, 100.0, 1.0, 0.05, -0.2, "call")
        forward = 100.0 * math.exp(0.05 * 1.0)
        expected = math.exp(-0.05) * max(forward - 100.0, 0.0)
        assert abs(c - expected) < 1e-10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])