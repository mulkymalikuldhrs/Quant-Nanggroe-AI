"""VIX Gate — Volatility regime filter for trade entry.

Blocks or reduces position size when VIX indicates extreme fear/complacency.
Fail-closed: if VIX unavailable, allows trade (no block).
"""
from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# VIX thresholds (CBOE VIX index)
VIX_LOW = 12.0      # Complacency — reduce size
VIX_NORMAL = 20.0   # Normal range
VIX_HIGH = 30.0     # Elevated fear — reduce size
VIX_EXTREME = 40.0  # Panic — block new entries


def get_vix_regime(vix: float) -> str:
    """Classify VIX level into regime."""
    if vix >= VIX_EXTREME:
        return "panic"
    elif vix >= VIX_HIGH:
        return "fear"
    elif vix >= VIX_NORMAL:
        return "normal"
    elif vix >= VIX_LOW:
        return "complacent"
    else:
        return "extreme_complacency"


def vix_gate(
    vix: Optional[float],
    direction: str,
    base_volume: float,
) -> tuple[float, str]:
    """Apply VIX gate to position sizing.

    Args:
        vix: Current VIX level (None = unavailable)
        direction: "buy" or "sell"
        base_volume: Base position size before VIX adjustment

    Returns:
        (adjusted_volume, reason)
    """
    if vix is None or vix <= 0:
        return base_volume, "VIX unavailable — no adjustment"

    regime = get_vix_regime(vix)

    if regime == "panic":
        # Block new entries in panic
        return 0.0, f"VIX {vix:.1f} = PANIC — blocking new entries"

    elif regime == "fear":
        # Reduce to 50%
        return base_volume * 0.5, f"VIX {vix:.1f} = FEAR — size reduced 50%"

    elif regime == "normal":
        # Full size
        return base_volume, f"VIX {vix:.1f} = NORMAL — full size"

    elif regime == "complacent":
        # Reduce to 75% (complacency = risk of reversal)
        return base_volume * 0.75, f"VIX {vix:.1f} = COMPLACENT — size reduced 25%"

    else:  # extreme_complacency
        # Reduce to 50%
        return base_volume * 0.5, f"VIX {vix:.1f} = EXTREME COMPLACENCY — size reduced 50%"


def vix_gate_dict(data: dict) -> tuple[float, str]:
    """Dict-based interface."""
    return vix_gate(
        vix=data.get("vix"),
        direction=data.get("direction", "buy"),
        base_volume=data.get("volume", 0.0),
    )


def fetch_vix_from_provider() -> Optional[float]:
    """Fetch VIX from data provider (placeholder for integration).
    
    In production, integrate with:
    - MT5 symbol (VIX, VIX.cfd, etc.)
    - Polygon.io
    - Alpha Vantage
    - CBOE direct
    """
    # This is a stub — real implementation needs data provider integration
    logger.debug("VIX fetch not implemented — returning None")
    return None
# >>> rust-anything: qna-vix-gate is on. `rust-anything disable C:/qna_rust/qna-vix-gate (QNA_RUST_ROOT)` removes this block. (newline added)
def _rust_anything_qna_vix_gate():
    import importlib
    import os
    import sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_QNA_VIX_GATE") == "original":
        return
    from quant_nanggroe.rust_runtime import rust_python_path
    at = os.path.normpath(str(rust_python_path("qna-vix-gate")))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("qna_vix_gate")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["get_vix_regime", "vix_gate", "vix_gate_dict", "fetch_vix_from_provider"]})


_rust_anything_qna_vix_gate()
del _rust_anything_qna_vix_gate
# <<< rust-anything: qna-vix-gate
