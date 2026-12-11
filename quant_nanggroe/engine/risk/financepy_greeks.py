
from __future__ import annotations

from typing import Any, Literal

from quant_nanggroe.engine.risk import FinancePyGreeksError

_OptionType = Literal["call", "put"]

_FINANCEPY_CACHE: dict[str, Any] = {}


def _financepy_symbols() -> dict[str, Any]:
    """Load FinancePy symbols on first use. Import never happens at module load."""
    if "loaded" not in _FINANCEPY_CACHE:
        try:
            from financepy.models.black_scholes_analytic import (  # type: ignore[import]
                bs_delta,
                bs_gamma,
                bs_rho,
                bs_theta,
                bs_vega,
            )
            from financepy.utils.global_types import OptionTypes  # type: ignore[import]
            from financepy.utils.global_vars import G_SMALL  # type: ignore[import]

            _FINANCEPY_CACHE.update(
                loaded=True,
                bs_delta=bs_delta,
                bs_gamma=bs_gamma,
                bs_vega=bs_vega,
                bs_theta=bs_theta,
                bs_rho=bs_rho,
                OptionTypes=OptionTypes,
                G_SMALL=G_SMALL,
                error=None,
            )
        except Exception as exc:
            _FINANCEPY_CACHE.update(loaded=True, error=exc)

    if _FINANCEPY_CACHE.get("error") is not None:
        raise FinancePyGreeksError(
            "FinancePy is not available. Install FinancePy and its dependencies "
            "(numpy, scipy, numba, llvmlite, pandas) to use greeks adapters."
        ) from _FINANCEPY_CACHE["error"]
    return _FINANCEPY_CACHE


def _require_financepy() -> dict[str, Any]:
    return _financepy_symbols()


def _option_type_value(option_type: _OptionType, option_types: Any) -> int:
    option_type = option_type.lower().strip()
    if option_type == "call":
        return option_types.EUROPEAN_CALL.value
    if option_type == "put":
        return option_types.EUROPEAN_PUT.value
    raise FinancePyGreeksError(
        f"Unsupported option_type={option_type!r}. Use 'call' or 'put'."
    )


def compute_greeks(
    s: float,
    k: float,
    t: float,
    r: float,
    q: float,
    v: float,
    option_type: _OptionType = "call",
) -> dict[str, float]:
    """Compute Black-Scholes greeks for a European option.

    Returns dict with keys: delta, gamma, vega, theta, rho.
    Raises FinancePyGreeksError if FinancePy is unavailable or inputs are invalid.
    """
    if t <= 0 or v <= 0:
        zero: dict[str, float] = dict(gamma=0.0, vega=0.0, theta=0.0, rho=0.0)
        if option_type.lower().startswith("c"):
            return {"delta": 1.0 if s > k else 0.0, **zero}
        return {"delta": -1.0 if s < k else 0.0, **zero}
    syms = _require_financepy()
    opt = _option_type_value(option_type, syms["OptionTypes"])
    try:
        t_clamped = max(t, syms["G_SMALL"])
        v_clamped = max(v, syms["G_SMALL"])
        return {
            "delta": float(syms["bs_delta"](s, t_clamped, k, r, q, v_clamped, opt)),
            "gamma": float(syms["bs_gamma"](s, t_clamped, k, r, q, v_clamped, opt)),
            "vega": float(syms["bs_vega"](s, t_clamped, k, r, q, v_clamped, opt)),
            "theta": float(syms["bs_theta"](s, t_clamped, k, r, q, v_clamped, opt)),
            "rho": float(syms["bs_rho"](s, t_clamped, k, r, q, v_clamped, opt)),
        }
    except Exception as exc:
        raise FinancePyGreeksError(f"Greeks computation failed: {exc}") from exc
