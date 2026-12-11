"""Independent implementation of standard price comparison with tick-aware tolerance.

This module provides decimal-based comparison helpers for financial prices.
All comparisons use explicit tolerance computed from instrument's digits
to avoid floating-point equality issues.
"""

from decimal import ROUND_HALF_UP, Decimal, getcontext
from typing import Union

# Ensure sufficient precision for financial calculations
getcontext().prec = 28

Numeric = Union[float, Decimal, int]


def _to_decimal(value: Numeric) -> Decimal:
    """Convert numeric value to Decimal for precise computation."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _tolerance(digits: int) -> Decimal:
    """Compute tolerance as 0.5 * 10^(-digits)."""
    return Decimal('0.5') * (Decimal('10') ** Decimal(-digits))


def price_equal(a: Numeric, b: Numeric, digits: int) -> bool:
    """Check if two prices are equal within tolerance.

    Args:
        a: First price (float, Decimal, or int)
        b: Second price (float, Decimal, or int)
        digits: Number of decimal digits for the instrument

    Returns:
        True if |a - b| <= tolerance, where tolerance = 0.5 * 10^(-digits)
    """
    da = _to_decimal(a)
    db = _to_decimal(b)
    tol = _tolerance(digits)
    return abs(da - db) <= tol


def price_less(a: Numeric, b: Numeric, digits: int) -> bool:
    """Check if a < b with tolerance.

    Args:
        a: First price (float, Decimal, or int)
        b: Second price (float, Decimal, or int)
        digits: Number of decimal digits for the instrument

    Returns:
        True if a < b - tolerance (i.e., a is strictly less than b)
    """
    da = _to_decimal(a)
    db = _to_decimal(b)
    tol = _tolerance(digits)
    return da < (db - tol)


def price_greater(a: Numeric, b: Numeric, digits: int) -> bool:
    """Check if a > b with tolerance.

    Args:
        a: First price (float, Decimal, or int)
        b: Second price (float, Decimal, or int)
        digits: Number of decimal digits for the instrument

    Returns:
        True if a > b + tolerance (i.e., a is strictly greater than b)
    """
    da = _to_decimal(a)
    db = _to_decimal(b)
    tol = _tolerance(digits)
    return da > (db + tol)


def round_to_tick(price: Numeric, tick_size: Numeric) -> Decimal:
    """Round price to nearest tick size.

    Args:
        price: Price to round (float, Decimal, or int)
        tick_size: Minimum price increment (float, Decimal, or int)

    Returns:
        Price rounded to nearest tick
    """
    dprice = _to_decimal(price)
    dtick = _to_decimal(tick_size)

    if dtick == 0:
        return dprice

    # Round to nearest tick
    ratio = dprice / dtick
    rounded_ratio = ratio.quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return rounded_ratio * dtick


def normalize_price(price: Numeric, digits: int) -> Decimal:
    """Normalize price to instrument precision.

    Args:
        price: Price to normalize (float, Decimal, or int)
        digits: Number of decimal digits for the instrument

    Returns:
        Price quantized to specified decimal places
    """
    dprice = _to_decimal(price)
    quantize_str = '0.' + '0' * digits if digits > 0 else '1'
    return dprice.quantize(Decimal(quantize_str), rounding=ROUND_HALF_UP)