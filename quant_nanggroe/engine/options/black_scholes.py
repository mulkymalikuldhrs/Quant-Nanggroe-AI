"""
Black-Scholes option pricing and analytic Greeks.

Independent implementation of the Black-Scholes-Merton model for European options.
Reference: Black & Scholes (1973), "The Pricing of Options and Corporate Liabilities"
"""

import math
from typing import Literal

OptionType = Literal["call", "put"]


def _norm_cdf(x: float) -> float:
    """Standard normal cumulative distribution function."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    """Standard normal probability density function."""
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _d1(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """d1 = (ln(S/K) + (r + sigma^2/2)T) / (sigma * sqrt(T))"""
    if T <= 0 or sigma <= 0:
        return float('inf') if S > K else float('-inf')
    return (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))


def _d2(d1: float, sigma: float, T: float) -> float:
    """d2 = d1 - sigma * sqrt(T)"""
    return d1 - sigma * math.sqrt(T)


def price(S: float, K: float, T: float, r: float, sigma: float, option_type: OptionType) -> float:
    """
    Black-Scholes price for European call or put.

    Args:
        S: Spot price of underlying
        K: Strike price
        T: Time to maturity (in years)
        r: Risk-free interest rate (continuously compounded)
        sigma: Volatility (annualized)
        option_type: "call" or "put"

    Returns:
        Option price
    """
    if option_type not in ("call", "put"):
        raise ValueError(f"option_type must be 'call' or 'put', got '{option_type}'")

    if T <= 0:
        # At expiration
        if option_type == "call":
            return max(S - K, 0.0)
        else:
            return max(K - S, 0.0)

    if sigma <= 0:
        # Zero volatility: forward price discounted
        forward = S * math.exp(r * T)
        if option_type == "call":
            return math.exp(-r * T) * max(forward - K, 0.0)
        else:
            return math.exp(-r * T) * max(K - forward, 0.0)

    d1 = _d1(S, K, T, r, sigma)
    d2 = _d2(d1, sigma, T)

    if option_type == "call":
        return S * _norm_cdf(d1) - K * math.exp(-r * T) * _norm_cdf(d2)
    else:
        return K * math.exp(-r * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def greeks(S: float, K: float, T: float, r: float, sigma: float, option_type: OptionType) -> dict:
    """
    Analytic Greeks for European options.

    Args:
        S: Spot price of underlying
        K: Strike price
        T: Time to maturity (in years)
        r: Risk-free interest rate (continuously compounded)
        sigma: Volatility (annualized)
        option_type: "call" or "put"

    Returns:
        Dictionary with delta, gamma, theta, vega, rho
    """
    if T <= 0 or sigma <= 0:
        # At or near expiration/zero vol
        if option_type == "call":
            delta = 1.0 if S > K else 0.0
        else:
            delta = -1.0 if S < K else 0.0
        return {
            "delta": delta,
            "gamma": 0.0,
            "theta": 0.0,
            "vega": 0.0,
            "rho": 0.0,
        }

    d1 = _d1(S, K, T, r, sigma)
    d2 = _d2(d1, sigma, T)

    pdf_d1 = _norm_pdf(d1)
    sqrt_T = math.sqrt(T)
    disc = math.exp(-r * T)

    # Gamma (same for call and put)
    gamma = pdf_d1 / (S * sigma * sqrt_T)

    # Vega (same for call and put)
    vega = S * pdf_d1 * sqrt_T

    if option_type == "call":
        delta = _norm_cdf(d1)
        theta = (-S * pdf_d1 * sigma / (2 * sqrt_T) - r * K * disc * _norm_cdf(d2))
        rho = K * T * disc * _norm_cdf(d2)
    else:
        delta = _norm_cdf(d1) - 1.0
        theta = (-S * pdf_d1 * sigma / (2 * sqrt_T) + r * K * disc * _norm_cdf(-d2))
        rho = -K * T * disc * _norm_cdf(-d2)

    return {
        "delta": delta,
        "gamma": gamma,
        "theta": theta,
        "vega": vega,
        "rho": rho,
    }


def put_call_parity_check(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """
    Verify put-call parity: C - P = S - K*exp(-rT)

    Returns:
        Absolute difference (should be ~1e-15 or less)
    """
    c = price(S, K, T, r, sigma, "call")
    p = price(S, K, T, r, sigma, "put")
    lhs = c - p
    rhs = S - K * math.exp(-r * T)
    return abs(lhs - rhs)


def verify_greeks_finite_difference(
    S: float, K: float, T: float, r: float, sigma: float, option_type: OptionType, h: float = 1e-4
) -> dict:
    """
    Verify analytic Greeks against central finite differences.

    Returns:
        Dict with max absolute error for each Greek
    """
    analytic = greeks(S, K, T, r, sigma, option_type)

    # Delta: dP/dS
    p_up = price(S + h, K, T, r, sigma, option_type)
    p_down = price(S - h, K, T, r, sigma, option_type)
    fd_delta = (p_up - p_down) / (2 * h)

    # Gamma: d^2P/dS^2
    fd_gamma = (p_up - 2 * price(S, K, T, r, sigma, option_type) + p_down) / (h * h)

    # Theta: -dP/dT (standard convention: theta = -dP/dT since T decreases with time)
    p_t_up = price(S, K, T + h, r, sigma, option_type)
    p_t_down = price(S, K, T - h, r, sigma, option_type)
    fd_theta = (p_t_down - p_t_up) / (2 * h)  # -dP/dT

    # Vega: dP/dsigma
    p_v_up = price(S, K, T, r, sigma + h, option_type)
    p_v_down = price(S, K, T, r, sigma - h, option_type)
    fd_vega = (p_v_up - p_v_down) / (2 * h)

    # Rho: dP/dr
    p_r_up = price(S, K, T, r + h, sigma, option_type)
    p_r_down = price(S, K, T, r - h, sigma, option_type)
    fd_rho = (p_r_up - p_r_down) / (2 * h)

    fd = {
        "delta": fd_delta,
        "gamma": fd_gamma,
        "theta": fd_theta,
        "vega": fd_vega,
        "rho": fd_rho,
    }

    return {k: abs(analytic[k] - fd[k]) for k in analytic}


# Known-value reference test
# S=100, K=100, r=0.05, sigma=0.2, T=1
# Call price = 10.450583572... (from standard BS calculators)
# Put price = 5.57352627...
# C - P = 4.8770573... = S - K*e^(-rT) = 100 - 100*e^(-0.05) = 100 - 95.1229 = 4.8771

if __name__ == "__main__":
    # Quick sanity check
    S, K, T, r, sigma = 100.0, 100.0, 1.0, 0.05, 0.2

    c = price(S, K, T, r, sigma, "call")
    p = price(S, K, T, r, sigma, "put")

    print(f"Call: {c:.10f}")
    print(f"Put: {p:.10f}")
    print(f"Parity diff: {put_call_parity_check(S, K, T, r, sigma):.2e}")

    g = greeks(S, K, T, r, sigma, "call")
    print(f"Call Greeks: {g}")

    err = verify_greeks_finite_difference(S, K, T, r, sigma, "call")
    print(f"FD errors: {err}")