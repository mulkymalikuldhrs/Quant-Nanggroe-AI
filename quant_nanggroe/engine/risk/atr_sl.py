"""ATR-based Stop Loss — from MULKY_OS Indicator.

Implements Wilder's ATR calculation and position sizing for stop losses.
Reference: MULKY_OS_Indicator_v2.pine → get_atr_sl()
"""

from typing import Optional


def wilder_atr(high, low, close, period: int = 14) -> float:
    """Wilder's smoothed ATR from high/low/close arrays."""
    n = len(high)
    if n < period + 1:
        return 0.0

    tr_sum = 0.0
    for i in range(1, period + 1):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr_sum += max(hl, hc, lc)

    atr = tr_sum / period
    for i in range(period + 1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr = max(hl, hc, lc)
        atr = (atr * (period - 1) + tr) / period

    return atr


def calculate_atr_sl(
    high,
    low,
    close,
    entry_price: float,
    side: str = "long",
    atr_period: int = 14,
    atr_multiplier: float = 2.5,  # Phase5 grid 2026-08-28: best=2.5, SR=10.59, DD=-4.7%
    min_sl_distance: Optional[float] = None,
) -> dict:
    """Calculate ATR-based stop loss.

    Args:
        high: Array of high prices
        low: Array of low prices
        close: Array of close prices
        entry_price: Entry price
        side: 'long' or 'short'
        atr_period: ATR lookback (default 14)
        atr_multiplier: ATR multiplier for SL distance (default 1.5)
        min_sl_distance: Minimum SL distance in price units

    Returns:
        dict with stop_loss, sl_distance, atr_value
    """
    atr_value = wilder_atr(high, low, close, atr_period)
    sl_distance = atr_value * atr_multiplier

    if min_sl_distance is not None:
        sl_distance = max(sl_distance, min_sl_distance)

    if side == "long":
        stop_loss = entry_price - sl_distance
    else:
        stop_loss = entry_price + sl_distance

    return {
        "stop_loss": round(stop_loss, 5),
        "sl_distance": round(sl_distance, 5),
        "atr_value": round(atr_value, 5),
        "atr_period": atr_period,
        "atr_multiplier": atr_multiplier,
    }
# >>> rust-anything: qna-atr-sl is on. `rust-anything disable C:/qna_rust/qna-atr-sl (QNA_RUST_ROOT)` removes this block.
def _rust_anything_qna_atr_sl():
    import importlib
    import os
    import sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_QNA_ATR_SL") == "original":
        return
    from quant_nanggroe.rust_runtime import rust_python_path
    at = os.path.normpath(str(rust_python_path("qna-atr-sl")))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("qna_atr_sl")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["wilder_atr", "calculate_atr_sl"]})


_rust_anything_qna_atr_sl()
del _rust_anything_qna_atr_sl
# <<< rust-anything: qna-atr-sl
