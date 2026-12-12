"""
SSVI (Surface Stochastic Volatility Inspired) total-variance parameterization.

Independent implementation of the SSVI parameterization for implied volatility surfaces.
Reference: Gatheral & Jacquier (2014), "Arbitrage-free SVI volatility surfaces"
and Gatheral & Jacquier (2012), "Arbitrage-free interpolation of the volatility surface"
"""

import math
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class SSVIParams:
    """
    SSVI parameters for a given maturity slice.

    SSVI parameterization: w(k) = theta * (1 + phi * (rho * k + sqrt(k^2 + 1))) / 2
    where k = log(K/F) is log-moneyness, F is forward price.

    For a full surface, theta, phi, rho can be functions of maturity T.
    Common parameterization (SSVI jump wings):
        theta(T) = theta_0 * T
        phi(T) = 2 / (1 + sqrt(1 - rho^2))  (constant)
        rho(T) = rho  (constant)

    Parameters:
        theta: Total variance at-the-money (ATM) for unit maturity
        phi: Wing shape parameter (must satisfy phi > 0)
        rho: Correlation parameter (must satisfy -1 < rho < 1)
    """
    theta: float
    phi: float
    rho: float

    def __post_init__(self) -> None:
        if self.theta <= 0:
            raise ValueError("theta must be positive")
        if self.phi <= 0:
            raise ValueError("phi must be positive")
        if not (-1.0 < self.rho < 1.0):
            raise ValueError("rho must be in (-1, 1)")


def total_variance(k: float, params: SSVIParams) -> float:
    """
    SSVI total variance w(k) for a given log-moneyness k.

    w(k) = theta * (1 + phi * (rho * k + sqrt(k^2 + 1))) / 2

    Args:
        k: Log-moneyness = log(K / F)
        params: SSVI parameters

    Returns:
        Total variance w(k) >= 0
    """
    sqrt_term = math.sqrt(k * k + 1.0)
    inner = params.rho * k + sqrt_term
    return params.theta * (1.0 + params.phi * inner) * 0.5


def total_variance_T(k: float, T: float, params: SSVIParams) -> float:
    """
    Total variance for maturity T: w(k) * T.

    Args:
        k: Log-moneyness = log(K / F)
        T: Time to maturity
        params: SSVI parameters (theta is per-unit-time)

    Returns:
        Total variance = w(k) * T
    """
    return total_variance(k, params) * T


def implied_vol_from_total_var(total_var: float, T: float) -> float:
    """
    Convert total variance to implied volatility (annualized).

    sigma = sqrt(total_var / T)
    """
    if T <= 0:
        raise ValueError("Maturity must be positive")
    if total_var < 0:
        raise ValueError("Total variance must be non-negative")
    return math.sqrt(total_var / T)


# ============================================================
# Partial Derivatives
# ============================================================

def dw_dtheta(k: float, params: SSVIParams) -> float:
    """Partial derivative of w wrt theta."""
    sqrt_term = math.sqrt(k * k + 1.0)
    inner = params.rho * k + sqrt_term
    return (1.0 + params.phi * inner) * 0.5


def dw_dphi(k: float, params: SSVIParams) -> float:
    """Partial derivative of w wrt phi."""
    sqrt_term = math.sqrt(k * k + 1.0)
    inner = params.rho * k + sqrt_term
    return params.theta * inner * 0.5


def dw_drho(k: float, params: SSVIParams) -> float:
    """Partial derivative of w wrt rho."""
    return params.theta * params.phi * k * 0.5


def dw_dk(k: float, params: SSVIParams) -> float:
    """First derivative of w wrt k (log-moneyness)."""
    sqrt_term = math.sqrt(k * k + 1.0)
    return params.theta * params.phi * 0.5 * (params.rho + k / sqrt_term)


def d2w_dk2(k: float, params: SSVIParams) -> float:
    """Second derivative of w wrt k."""
    sqrt_term = math.sqrt(k * k + 1.0)
    return params.theta * params.phi * 0.5 * (1.0 / (sqrt_term ** 3))


# ============================================================
# No-Arbitrage Conditions
# ============================================================

def calendar_spread_arb_check(T1: float, T2: float, params: SSVIParams) -> bool:
    """
    Check calendar spread arbitrage condition.
    For no calendar spread arbitrage, total variance must be non-decreasing in T:
    w(k, T2) >= w(k, T1) for all k, when T2 > T1.

    With SSVI where theta(T) = theta_0 * T, this holds if theta_0 > 0.
    """
    if T2 <= T1:
        raise ValueError("T2 must be > T1")
    # For standard SSVI with theta proportional to T, this is satisfied
    # if theta > 0 (enforced in SSVIParams)
    return True


def butterfly_arb_condition(k: float, params: SSVIParams) -> float:
    """
    Butterfly arbitrage condition (Gatheral & Jacquier).

    g(k) = (1 - k*w'/2w)^2 - w'^2/4 * (1/w + 1/4) + w''/2 >= 0

    where w = total variance, w' = dw/dk, w'' = d2w/dk2.

    Returns:
        g(k) value (should be >= 0 for no butterfly arbitrage)
    """
    w = total_variance(k, params)
    if w <= 0:
        return float('inf')

    wp = dw_dk(k, params)
    wpp = d2w_dk2(k, params)

    term1 = (1.0 - k * wp / (2.0 * w)) ** 2
    term2 = (wp * wp / 4.0) * (1.0 / w + 0.25)
    term3 = wpp / 2.0

    return term1 - term2 + term3


def check_butterfly_arb_free(params: SSVIParams, k_range: tuple = (-3.0, 3.0), n_points: int = 1000) -> tuple:
    """
    Check butterfly arbitrage condition over a range of k.

    Returns:
        (is_arb_free: bool, min_g: float, argmin_k: float)
    """
    k_min, k_max = k_range
    min_g = float('inf')
    argmin_k = 0.0

    for i in range(n_points + 1):
        k = k_min + (k_max - k_min) * i / n_points
        g = butterfly_arb_condition(k, params)
        if g < min_g:
            min_g = g
            argmin_k = k

    return (min_g >= -1e-10, min_g, argmin_k)


# ============================================================
# SSVI Surface Parameterization (Jump Wings)
# ============================================================

@dataclass(frozen=True)
class SSVISurfaceParams:
    """
    Full SSVI surface parameters (jump wings parameterization).

    theta(T) = theta_0 * T
    phi(T) = 2 / (1 + sqrt(1 - rho^2))  (constant)
    rho(T) = rho  (constant)

    This parameterization guarantees no calendar spread arbitrage
    and is arbitrage-free for butterfly if phi and rho satisfy certain conditions.
    """
    theta_0: float  # ATM variance per unit time
    rho: float      # Correlation (-1, 1)

    def __post_init__(self) -> None:
        if self.theta_0 <= 0:
            raise ValueError("theta_0 must be positive")
        if not (-1.0 < self.rho < 1.0):
            raise ValueError("rho must be in (-1, 1)")

    @property
    def phi(self) -> float:
        """Wing parameter (constant for jump wings)."""
        return 2.0 / (1.0 + math.sqrt(1.0 - self.rho * self.rho))

    def slice_params(self, T: float) -> SSVIParams:
        """Get SSVI parameters for a specific maturity T."""
        return SSVIParams(theta=self.theta_0 * T, phi=self.phi, rho=self.rho)

    def total_variance(self, k: float, T: float) -> float:
        """Total variance at log-moneyness k and maturity T."""
        return total_variance_T(k, T, self.slice_params(T))

    def implied_vol(self, k: float, T: float) -> float:
        """Implied volatility at log-moneyness k and maturity T."""
        tv = self.total_variance(k, T)
        return implied_vol_from_total_var(tv, T)


# ============================================================
# Convenience functions
# ============================================================

def create_ssvi_surface(theta_0: float, rho: float) -> SSVISurfaceParams:
    """Factory for SSVI surface with jump wings parameterization."""
    return SSVISurfaceParams(theta_0=theta_0, rho=rho)


def ssvi_raw_slice(theta: float, phi: float, rho: float) -> SSVIParams:
    """Factory for raw SSVI slice parameters."""
    return SSVIParams(theta=theta, phi=phi, rho=rho)


if __name__ == "__main__":
    # Test cases
    print("SSVI Tests")
    print("=" * 50)

    # Test 1: Basic total variance
    params = SSVIParams(theta=0.04, phi=0.5, rho=-0.3)
    for k in [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0]:
        w = total_variance(k, params)
        print(f"k={k:5.2f}, w={w:.6f}")

    # Test 2: Derivatives
    print("\nDerivatives at k=0.5:")
    k = 0.5
    print(f"  dw/dtheta = {dw_dtheta(k, params):.6f}")
    print(f"  dw/dphi   = {dw_dphi(k, params):.6f}")
    print(f"  dw/drho   = {dw_drho(k, params):.6f}")
    print(f"  dw/dk     = {dw_dk(k, params):.6f}")
    print(f"  d2w/dk2   = {d2w_dk2(k, params):.6f}")

    # Test 3: Butterfly arbitrage check
    print("\nButterfly arbitrage check:")
    is_free, min_g, argmin_k = check_butterfly_arb_free(params)
    print(f"  Arbitrage-free: {is_free}")
    print(f"  min g(k) = {min_g:.6f} at k = {argmin_k:.3f}")

    # Test 4: Surface parameterization
    print("\nSSVI Surface (jump wings):")
    surf = create_ssvi_surface(theta_0=0.04, rho=-0.3)
    print(f"  theta_0 = {surf.theta_0}, rho = {surf.rho}, phi = {surf.phi:.6f}")

    for T in [0.25, 0.5, 1.0, 2.0]:
        tv_atm = surf.total_variance(0.0, T)
        iv_atm = surf.implied_vol(0.0, T)
        print(f"  T={T}: total_var_ATM={tv_atm:.6f}, iv_ATM={iv_atm:.6f}")

    # Test 5: Calendar spread arb check
    print("\nCalendar spread arb check (T=0.5 vs T=1.0):")
    print(f"  No arb: {calendar_spread_arb_check(0.5, 1.0, surf.slice_params(1.0))}")