"""FinancePy curve/surface adapters for QNA.

Thin wrappers around FinancePy market curves/surfaces with optional dependency gate.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from quant_nanggroe.engine.pricing.schedule_utils import generate_schedule, parse_tenor


class FinancepyCurveError(Exception):
    """Raised when FinancePy curve/surface adapter cannot proceed."""


class FinancepyCurveAdapter:
    """Build discount/dividend curves via FinancePy with fail-closed fallback."""

    def __init__(self) -> None:
        self._curve = None

    def build_discount_curve(self, today: pd.Timestamp, dates: list, dfs: list) -> None:
        try:
            import financepy  # noqa: F401 - optional dependency gate
            from financepy.market.curves import DiscountCurve
        except Exception as exc:
            raise FinancepyCurveError(f"FinancePy dependency unavailable: {exc}") from exc

        try:
            self._curve = DiscountCurve(today, dates, dfs)
        except Exception as exc:
            raise FinancepyCurveError(f"Discount curve build failed: {exc}") from exc

    def df(self, target: pd.Timestamp) -> float:
        if self._curve is None:
            raise FinancepyCurveError("Discount curve not initialized")
        try:
            return float(self._curve.df(target))
        except Exception as exc:
            raise FinancepyCurveError(f"Discount factor lookup failed: {exc}") from exc


class FinancepySurfaceAdapter:
    """Build volatility surfaces via FinancePy with fail-closed fallback."""

    def __init__(self) -> None:
        self._surface = None

    def build_vol_surface(self, strikes: list, tenors: list, vol_matrix) -> None:
        try:
            import financepy  # noqa: F401 - optional dependency gate
            from financepy.market.surfaces import VolatilitySurface
        except Exception as exc:
            raise FinancepyCurveError(f"FinancePy dependency unavailable: {exc}") from exc

        try:
            self._surface = VolatilitySurface(strikes, tenors, vol_matrix)
        except Exception as exc:
            raise FinancepyCurveError(f"Vol surface build failed: {exc}") from exc

    def vol(self, strike: float, tenor: str) -> float:
        if self._surface is None:
            raise FinancepyCurveError("Vol surface not initialized")
        try:
            months = parse_tenor(tenor)
            return float(self._surface.vol(strike, months))
        except Exception as exc:
            raise FinancepyCurveError(f"Vol lookup failed: {exc}") from exc


__all__ = ["FinancepyCurveAdapter", "FinancepySurfaceAdapter", "FinancepyCurveError"]
