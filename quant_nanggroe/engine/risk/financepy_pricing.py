
from __future__ import annotations

from typing import Any, Literal

from quant_nanggroe.engine.risk import FinancePyPricingError

_OptionType = Literal["call", "put"]

_FINANCEPY_CACHE: dict[str, Any] = {}


def _financepy_symbols() -> dict[str, Any]:
    """Load FinancePy symbols on first use. Import never happens at module load."""
    if "loaded" not in _FINANCEPY_CACHE:
        try:
            from financepy.models.black_scholes_analytic import (
                bjerksund_stensland_value as baw_value,
            )
            from financepy.models.black_scholes_analytic import (  # type: ignore[import]
                bs_implied_volatility,
                bs_value,
            )
            from financepy.utils.global_types import OptionTypes  # type: ignore[import]
            from financepy.utils.global_vars import G_SMALL  # type: ignore[import]

            _FINANCEPY_CACHE.update(
                loaded=True,
                bs_value=bs_value,
                bs_implied_volatility=bs_implied_volatility,
                baw_value=baw_value,
                OptionTypes=OptionTypes,
                G_SMALL=G_SMALL,
                error=None,
            )
        except Exception as exc:
            _FINANCEPY_CACHE.update(loaded=True, error=exc)

    if _FINANCEPY_CACHE.get("error") is not None:
        raise FinancePyPricingError(
            "FinancePy is not available. Install FinancePy and its dependencies "
            "(numpy, scipy, numba, llvmlite, pandas) to use pricing adapters."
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
    raise FinancePyPricingError(
        f"Unsupported option_type={option_type!r}. Use 'call' or 'put'."
    )


def european_option_price(
    s: float,
    k: float,
    t: float,
    r: float,
    q: float,
    v: float,
    option_type: _OptionType = "call",
) -> float:
    """Price a European option using FinancePy Black-Scholes analytic model.

    Parameters
    - s: spot price
    - k: strike price
    - t: time to expiry in years
    - r: risk-free rate
    - q: dividend yield / financing rate
    - v: volatility
    - option_type: 'call' or 'put'
    Returns option price as float. Raises FinancePyPricingError on bad input or
    if FinancePy is unavailable.
    """
    if t <= 0 or v <= 0:
        return max(s - k, 0.0) if option_type.lower().startswith("c") else max(k - s, 0.0)
    syms = _require_financepy()
    try:
        return float(
            syms["bs_value"](
                s,
                max(t, syms["G_SMALL"]),
                k,
                r,
                q,
                max(v, syms["G_SMALL"]),
                _option_type_value(option_type, syms["OptionTypes"]),
            )
        )
    except Exception as exc:
        raise FinancePyPricingError(f"European option pricing failed: {exc}") from exc


def american_option_price(
    s: float,
    k: float,
    t: float,
    r: float,
    q: float,
    v: float,
    option_type: _OptionType = "call",
) -> float:
    """Price an American option using an analytic approximation."""
    syms = _require_financepy()
    try:
        phi = _option_type_value(option_type, syms["OptionTypes"])
        return float(
            syms["baw_value"](
                s,
                max(t, syms["G_SMALL"]),
                k,
                r,
                q,
                max(v, syms["G_SMALL"]),
                phi,
            )
        )
    except Exception as exc:
        raise FinancePyPricingError(f"American option pricing failed: {exc}") from exc


def implied_volatility(
    s: float,
    k: float,
    t: float,
    r: float,
    q: float,
    price: float,
    option_type: _OptionType = "call",
) -> float:
    """Calculate Black-Scholes implied volatility for a European option.

    Returns NaN if the market price is below intrinsic value or solver fails.
    """
    syms = _require_financepy()
    try:
        return float(
            syms["bs_implied_volatility"](
                s,
                max(t, syms["G_SMALL"]),
                k,
                r,
                q,
                price,
                _option_type_value(option_type, syms["OptionTypes"]),
            )
        )
    except Exception as exc:
        raise FinancePyPricingError(f"Implied volatility calculation failed: {exc}") from exc
