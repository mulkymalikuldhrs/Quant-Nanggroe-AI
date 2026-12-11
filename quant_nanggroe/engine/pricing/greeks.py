"""FinancePy greeks adapter for QNA.

Computes delta/gamma/vega/theta via FinancePy with optional dependency gate.
Maps outputs to QNA risk/sensitivity format.
"""

from __future__ import annotations

from typing import Dict, Optional

import pandas as pd

from quant_nanggroe.engine.pricing.financepy_pricer import FinancepyPricer, FinancepyPricerError


class FinancepyGreeksError(Exception):
    """Raised when FinancePy greeks adapter cannot proceed."""


class FinancepyGreeksAdapter:
    """FinancePy greeks computation with fail-closed fallback."""

    @staticmethod
    def delta(option_type: str, strike: float, expiry: str, valuation_date: str, **kwargs) -> float:
        try:
            result = FinancepyPricer.price_vanilla(option_type, strike, expiry, valuation_date, **kwargs)
            return float(result.get("delta", 0.0))
        except FinancepyPricerError:
            raise
        except Exception as exc:
            raise FinancepyGreeksError(f"Delta computation failed: {exc}") from exc

    @staticmethod
    def gamma(option_type: str, strike: float, expiry: str, valuation_date: str, **kwargs) -> float:
        try:
            import financepy  # noqa: F401 - optional dependency gate
            from financepy.market.curves import DiscountCurve
            from financepy.market.surfaces import VolatilitySurface
            from financepy.products import Option

            today = pd.Timestamp(valuation_date)
            maturity = pd.Timestamp(expiry)
            dates = __import__("quant_nanggroe.engine.pricing.schedule_utils", fromlist=["generate_schedule"]).generate_schedule(today.date(), maturity.date(), frequency_months=3)
            dfs = [1.0 / (1.0 + 0.01) ** ((d - today.date()).days / 365.0) for d in dates]
            curve = DiscountCurve(today, dates, dfs)
            vol = kwargs.get("vol", 0.2)
            surface = VolatilitySurface([strike], [3], [[vol]])

            option = Option(strike_price=float(strike), expiry_date=maturity, option_type=str(option_type).lower())
            g = option.gamma(today, curve, surface)
            return float(g)
        except Exception as exc:
            raise FinancepyGreeksError(f"Gamma computation failed: {exc}") from exc

    @staticmethod
    def vega(option_type: str, strike: float, expiry: str, valuation_date: str, **kwargs) -> float:
        try:
            import financepy  # noqa: F401 - optional dependency gate
            from financepy.market.curves import DiscountCurve
            from financepy.market.surfaces import VolatilitySurface
            from financepy.products import Option

            today = pd.Timestamp(valuation_date)
            maturity = pd.Timestamp(expiry)
            dates = __import__("quant_nanggroe.engine.pricing.schedule_utils", fromlist=["generate_schedule"]).generate_schedule(today.date(), maturity.date(), frequency_months=3)
            dfs = [1.0 / (1.0 + 0.01) ** ((d - today.date()).days / 365.0) for d in dates]
            curve = DiscountCurve(today, dates, dfs)
            vol = kwargs.get("vol", 0.2)
            surface = VolatilitySurface([strike], [3], [[vol]])

            option = Option(strike_price=float(strike), expiry_date=maturity, option_type=str(option_type).lower())
            v = option.vega(today, curve, surface)
            return float(v)
        except Exception as exc:
            raise FinancepyGreeksError(f"Vega computation failed: {exc}") from exc

    @staticmethod
    def theta(option_type: str, strike: float, expiry: str, valuation_date: str, **kwargs) -> float:
        try:
            import financepy  # noqa: F401 - optional dependency gate
            from financepy.market.curves import DiscountCurve
            from financepy.market.surfaces import VolatilitySurface
            from financepy.products import Option

            today = pd.Timestamp(valuation_date)
            maturity = pd.Timestamp(expiry)
            dates = __import__("quant_nanggroe.engine.pricing.schedule_utils", fromlist=["generate_schedule"]).generate_schedule(today.date(), maturity.date(), frequency_months=3)
            dfs = [1.0 / (1.0 + 0.01) ** ((d - today.date()).days / 365.0) for d in dates]
            curve = DiscountCurve(today, dates, dfs)
            vol = kwargs.get("vol", 0.2)
            surface = VolatilitySurface([strike], [3], [[vol]])

            option = Option(strike_price=float(strike), expiry_date=maturity, option_type=str(option_type).lower())
            t = option.theta(today, curve, surface)
            return float(t)
        except Exception as exc:
            raise FinancepyGreeksError(f"Theta computation failed: {exc}") from exc


__all__ = ["FinancepyGreeksAdapter", "FinancepyGreeksError"]
