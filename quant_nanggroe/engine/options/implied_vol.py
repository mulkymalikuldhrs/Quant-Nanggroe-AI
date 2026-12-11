"""
Implied volatility computation using Newton-Raphson with bisection fallback.

Independent implementation of implied volatility solver.
Reference: Standard numerical methods for option pricing (e.g., Hull, "Options, Futures, and Other Derivatives")
"""

import math
from typing import Literal

from quant_nanggroe.engine.options.black_scholes import OptionType
from quant_nanggroe.engine.options.black_scholes import greeks as bs_greeks
from quant_nanggroe.engine.options.black_scholes import price as bs_price


def implied_vol(
    target_price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    option_type: OptionType,
    max_iter: int = 100,
    tol: float = 1e-8,
) -> float:
    """
    Compute implied volatility using Newton-Raphson with bisection fallback.

    Args:
        target_price: Market price of the option
        S: Spot price of underlying
        K: Strike price
        T: Time to maturity (in years)
        r: Risk-free interest rate (continuously compounded)
        option_type: "call" or "put"
        max_iter: Maximum iterations (default 100)
        tol: Convergence tolerance (default 1e-8)

    Returns:
        Implied volatility (annualized)

    Raises:
        ValueError: If price is outside arbitrage bounds or solver fails
    """
    if T <= 0:
        raise ValueError("Time to maturity must be positive")

    # Check arbitrage bounds
    disc = math.exp(-r * T)
    forward = S * disc

    if option_type == "call":
        intrinsic = max(S - K * disc, 0.0)
        upper_bound = S
    else:
        intrinsic = max(K * disc - S, 0.0)
        upper_bound = K * disc

    if target_price < intrinsic - 1e-10:
        raise ValueError(f"Price {target_price} below intrinsic value {intrinsic}")
    if target_price > upper_bound + 1e-10:
        raise ValueError(f"Price {target_price} above upper bound {upper_bound}")

    # Handle trivial case
    if abs(target_price - intrinsic) < tol:
        return 0.0

    # Initial guess: Brenner-Subrahmanyam approximation for ATM
    # sigma ≈ sqrt(2π/T) * price / S
    if S == 0:
        raise ValueError("Spot price must be positive")
    sigma = math.sqrt(2.0 * math.pi / T) * target_price / S

    # Clamp initial guess to reasonable bounds
    sigma = max(1e-4, min(sigma, 5.0))

    # Newton-Raphson iterations
    for i in range(max_iter):
        p = bs_price(S, K, T, r, sigma, option_type)
        diff = p - target_price

        if abs(diff) < tol:
            return sigma

        g = bs_greeks(S, K, T, r, sigma, option_type)
        vega = g["vega"]

        if vega < 1e-12:
            # Vega too small, fall back to bisection
            break

        sigma_new = sigma - diff / vega

        # Check bounds
        if sigma_new <= 0 or sigma_new > 10.0:
            # Out of reasonable bounds, fall back to bisection
            break

        sigma = sigma_new

    # Bisection fallback
    return _bisect_implied_vol(target_price, S, K, T, r, option_type, tol, max_iter)


def _bisect_implied_vol(
    target_price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    option_type: OptionType,
    tol: float,
    max_iter: int,
) -> float:
    """
    Bisection method for implied volatility.
    Search interval: [1e-6, 5.0]
    """
    lo = 1e-6
    hi = 5.0

    # Ensure the interval brackets the solution
    p_lo = bs_price(S, K, T, r, lo, option_type)
    p_hi = bs_price(S, K, T, r, hi, option_type)

    # Expand upper bound if needed
    expand_count = 0
    while p_hi < target_price and expand_count < 10:
        hi *= 2.0
        p_hi = bs_price(S, K, T, r, hi, option_type)
        expand_count += 1

    if p_lo > target_price or p_hi < target_price:
        raise ValueError("Could not bracket implied volatility solution")

    for _ in range(max_iter):
        mid = (lo + hi) / 2.0
        p_mid = bs_price(S, K, T, r, mid, option_type)

        if abs(p_mid - target_price) < tol:
            return mid

        if (p_mid - target_price) * (p_lo - target_price) <= 0:
            hi = mid
            p_hi = p_mid
        else:
            lo = mid
            p_lo = p_mid

    return (lo + hi) / 2.0


def verify_inversion(
    S: float, K: float, T: float, r: float, sigma: float, option_type: OptionType, tol: float = 1e-8
) -> float:
    """
    Verify that implied_vol inverts BS price.

    Returns:
        Absolute error between original and recovered volatility
    """
    p = bs_price(S, K, T, r, sigma, option_type)
    sigma_rec = implied_vol(p, S, K, T, r, option_type, tol=tol)
    return abs(sigma - sigma_rec)


if __name__ == "__main__":
    # Test cases
    test_cases = [
        (100.0, 100.0, 1.0, 0.05, 0.2, "call"),
        (100.0, 100.0, 1.0, 0.05, 0.2, "put"),
        (100.0, 90.0, 0.5, 0.03, 0.3, "call"),
        (100.0, 110.0, 2.0, 0.02, 0.15, "put"),
        (50.0, 55.0, 0.25, 0.04, 0.4, "call"),
    ]

    print("Implied volatility inversion tests:")
    for S, K, T, r, sigma, opt_type in test_cases:
        err = verify_inversion(S, K, T, r, sigma, opt_type)
        print(f"  S={S}, K={K}, T={T}, r={r}, sigma={sigma}, {opt_type}: error={err:.2e}")

    # Test with market price
    S, K, T, r = 100.0, 100.0, 1.0, 0.05
    sigma_true = 0.2
    p = bs_price(S, K, T, r, sigma_true, "call")
    sigma_imp = implied_vol(p, S, K, T, r, "call")
    print(f"\nMarket price test: price={p:.6f}, true_sigma={sigma_true}, implied_sigma={sigma_imp:.6f}")