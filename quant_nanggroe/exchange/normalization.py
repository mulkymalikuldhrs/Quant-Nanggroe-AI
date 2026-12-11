"""Independent implementation of standard volume/price normalization.

This module provides normalization utilities for lot/volume and stop-loss/take-profit
price calculations with broker stop-level clamping.

E8: Lot/volume normalization
- normalize_lot(volume, min_lot, max_lot, step_lot) -> float
- Invariant: idempotence - normalize(normalize(x)) == normalize(x)
- Clamp to [min_lot, max_lot], round to step_lot

E9: Pips to price SL/TP with broker stop-level clamping
- pips_to_price(entry_price, pips, is_buy, pip_value) -> price
- price_to_pips(entry_price, sl_price, is_buy, pip_value) -> pips
- clamp_stop_level(sl_price, entry_price, is_buy, stop_level_pips, pip_value) -> adjusted_sl_price
- Invariant: too-close stop is widened to stop level, never left violating it
- Idempotence: clamp(clamp(x)) == clamp(x)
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


def _round_to_step(value: Decimal, step: Decimal) -> Decimal:
    """Round value to nearest step increment."""
    if step == 0:
        return value
    ratio = value / step
    rounded = ratio.quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return rounded * step


def normalize_lot(volume: Numeric, min_lot: Numeric, max_lot: Numeric, step_lot: Numeric) -> float:
    """Normalize lot volume to broker constraints.

    Args:
        volume: Raw volume to normalize
        min_lot: Minimum allowed lot size
        max_lot: Maximum allowed lot size
        step_lot: Lot step increment (e.g., 0.01 for 2 decimal places)

    Returns:
        Normalized volume as float, clamped to [min_lot, max_lot] and rounded to step_lot

    Invariant: normalize(normalize(x)) == normalize(x) (idempotence)
    """
    d_vol = _to_decimal(volume)
    d_min = _to_decimal(min_lot)
    d_max = _to_decimal(max_lot)
    d_step = _to_decimal(step_lot)

    # Clamp to [min_lot, max_lot]
    clamped = max(d_min, min(d_vol, d_max))

    # Round to step_lot
    rounded = _round_to_step(clamped, d_step)

    # Ensure still within bounds after rounding (rounding could push slightly over)
    final = max(d_min, min(rounded, d_max))

    return float(final)


def pips_to_price(entry_price: Numeric, pips: Numeric, is_buy: bool, pip_value: Numeric, is_sl: bool = True) -> float:
    """Convert pips to absolute price for SL/TP.

    Args:
        entry_price: Entry price of the position
        pips: Number of pips (positive for distance from entry)
        is_buy: True for long position, False for short
        pip_value: Value of one pip in price units (e.g., 0.0001 for 4-digit FX)
        is_sl: True for stop loss, False for take profit

    Returns:
        Absolute price level for SL/TP

    For buy: SL = entry - pips * pip_value, TP = entry + pips * pip_value
    For sell: SL = entry + pips * pip_value, TP = entry - pips * pip_value
    """
    d_entry = _to_decimal(entry_price)
    d_pips = _to_decimal(pips)
    d_pip_val = _to_decimal(pip_value)

    distance = d_pips * d_pip_val

    if is_buy:
        # Buy: SL below entry, TP above entry
        result = d_entry - distance if is_sl else d_entry + distance
    else:
        # Sell: SL above entry, TP below entry
        result = d_entry + distance if is_sl else d_entry - distance

    return float(result)


def price_to_pips(entry_price: Numeric, sl_price: Numeric, is_buy: bool, pip_value: Numeric) -> float:
    """Convert absolute SL/TP price to pips distance from entry.

    Args:
        entry_price: Entry price of the position
        sl_price: Stop loss or take profit price
        is_buy: True for long position, False for short
        pip_value: Value of one pip in price units

    Returns:
        Number of pips (always positive, absolute distance from entry)
    """
    d_entry = _to_decimal(entry_price)
    d_sl = _to_decimal(sl_price)
    d_pip_val = _to_decimal(pip_value)

    if d_pip_val == 0:
        return 0.0

    # Absolute distance from entry
    distance = abs(d_entry - d_sl)

    pips = distance / d_pip_val
    return float(pips)


def clamp_stop_level(
    sl_price: Numeric,
    entry_price: Numeric,
    is_buy: bool,
    stop_level_pips: Numeric,
    pip_value: Numeric
) -> float:
    """Clamp stop loss price to respect broker's minimum stop level.

    Args:
        sl_price: Proposed stop loss price
        entry_price: Entry price of the position
        is_buy: True for long position, False for short
        stop_level_pips: Minimum stop level in pips (broker requirement)
        pip_value: Value of one pip in price units

    Returns:
        Adjusted stop loss price that respects minimum stop level

    Invariant: too-close stop is widened to stop level, never left violating it
    Invariant: clamp(clamp(x)) == clamp(x) (idempotence)
    """
    d_sl = _to_decimal(sl_price)
    d_entry = _to_decimal(entry_price)
    d_stop_level = _to_decimal(stop_level_pips)
    d_pip_val = _to_decimal(pip_value)

    min_distance = d_stop_level * d_pip_val

    if is_buy:
        # Buy: SL must be at least min_distance BELOW entry
        current_distance = d_entry - d_sl
        if current_distance < min_distance:
            # Too close - widen to minimum stop level
            adjusted = d_entry - min_distance
        else:
            adjusted = d_sl
    else:
        # Sell: SL must be at least min_distance ABOVE entry
        current_distance = d_sl - d_entry
        if current_distance < min_distance:
            # Too close - widen to minimum stop level
            adjusted = d_entry + min_distance
        else:
            adjusted = d_sl

    return float(adjusted)