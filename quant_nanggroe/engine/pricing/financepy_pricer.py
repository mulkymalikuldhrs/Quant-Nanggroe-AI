"""FinancePy pricer adapter for QNA.

Thin wrappers around FinancePy product/pricer interfaces with optional dependency gate.
No FinancePy source code is copied; this module only delegates at runtime.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from quant_nanggroe.engine.pricing.schedule_utils import generate_schedule, parse_tenor


class FinancepyPricerError(Exception):
    """Raised when FinancePy pricer adapter cannot proceed."""


class FinancepyPricer:
    """FinancePy pricing adapter with fail-closed behavior."""

    @staticmethod
    def price_vanilla(option_type: str, strike: float, expiry: str, valuation_date: str, **kwargs) -> Dict[str, Any]:
        try:
            import financepy  # noqa: F401 - optional dependency gate
            # FinancePy API surface varies by version; keep adapter permissive.
            # Caller may pass model params via kwargs.
        except Exception as exc:
            raise FinancepyPricerError(f"FinancePy dependency unavailable: {exc}") from exc

        try:
            from financepy.market.curves import DiscountCurve
            from financepy.market.surfaces import VolatilitySurface
            from financepy.products import Option

            today = pd.Timestamp(valuation_date)
            maturity = pd.Timestamp(expiry)
            dates = generate_schedule(today.date(), maturity.date(), frequency_months=3)
            dfs = [1.0 / (1.0 + 0.01) ** ((d - today.date()).days / 365.0) for d in dates]
            curve = DiscountCurve(today, dates, dfs)

            strikes = [strike]
            tenors = [parse_tenor("3M")]
            vol_matrix = [[kwargs.get("vol", 0.2)]]
            surface = VolatilitySurface(strikes, tenors, vol_matrix)

            option = Option(
                strike_price=float(strike),
                expiry_date=maturity,
                option_type=str(option_type).lower(),
            )
            price = option.price(today, curve, surface)
            greeks = getattr(option, "delta", None)
            return {
                "price": float(price),
                "delta": float(greeks) if greeks is not None else 0.0,
                "source": "financepy_pricer",
            }
        except Exception as exc:
            raise FinancepyPricerError(f"Vanilla pricing failed: {exc}") from exc

    @staticmethod
    def price_fixed_income(valuation_date: str, maturity: str, coupon: float, frequency: str = "3M", **kwargs) -> Dict[str, Any]:
        try:
            import financepy  # noqa: F401 - optional dependency gate
        except Exception as exc:
            raise FinancepyPricerError(f"FinancePy dependency unavailable: {exc}") from exc

        try:
            from financepy.market.curves import DiscountCurve
            from financepy.products import Bond

            today = pd.Timestamp(valuation_date)
            end = pd.Timestamp(maturity)
            dates = generate_schedule(today.date(), end.date(), frequency_months=parse_tenor(frequency))
            dfs = [1.0 / (1.0 + kwargs.get("yield_rate", 0.01)) ** ((d - today.date()).days / 365.0) for d in dates]
            curve = DiscountCurve(today, dates, dfs)

            bond = Bond(maturity, coupon=coupon, frequency=frequency)
            price = float(bond.price(today, curve))
            return {"price": price, "source": "financepy_pricer"}
        except Exception as exc:
            raise FinancepyPricerError(f"Fixed income pricing failed: {exc}") from exc

    @staticmethod
    def price_fx(spot: float, domestic_rate: float, foreign_rate: float, expiry: str, valuation_date: str, **kwargs) -> Dict[str, Any]:
        try:
            import financepy  # noqa: F401 - optional dependency gate
        except Exception as exc:
            raise FinancepyPricerError(f"FinancePy dependency unavailable: {exc}") from exc

        try:
            today = pd.Timestamp(valuation_date)
            maturity = pd.Timestamp(expiry)
            dates = generate_schedule(today.date(), maturity.date(), frequency_months=3)
            from financepy.market.curves import DiscountCurve
            dom_curve = DiscountCurve(today, dates, [1.0] * len(dates))
            for_curve = DiscountCurve(today, dates, [1.0] * len(dates))

            from financepy.products import FXOption
            option = FXOption(strike=kwargs.get("strike", spot), expiry_date=maturity)
            price = float(option.price(today, spot, dom_curve, for_curve, kwargs.get("vol", 0.2)))
            return {"price": price, "source": "financepy_pricer"}
        except Exception as exc:
            raise FinancepyPricerError(f"FX pricing failed: {exc}") from exc


__all__ = ["FinancepyPricer", "FinancepyPricerError"]
