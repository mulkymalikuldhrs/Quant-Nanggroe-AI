"""Abstract base interfaces for QNA discount and yield curves.

FinancePy provides mature implementations under ``financepy.market.curves``,
but FinancePy is GPL-3.0-or-later. Because QNA is proprietary, importing or
copying FinancePy curve code would force QNA itself under GPL. These ABCs
preserve the *shape* of the curve API QNA needs while keeping the
implementation in-house and permissively licensed.

Reference implementation
-----------------------
* ``financepy.market.curves.discount_curve.DiscountCurve``
* ``financepy.market.curves.yield_curve.YieldCurve``

If FinancePy licensing changes or if a permissively-licensed fork becomes
available, the planned adapter path is documented in ``README.md``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from quant_nanggroe.engine.pricing.curves.interpolator import (
    FlatForwardInterpolator,
    LinearInterpolator,
)


class DiscountCurve(ABC):
    """Discount factor curve :math:`P(t)` from today to maturity ``t``.

    Implementations must be immutable after construction: interpolation
    state and input arrays should be treated as read-only.
    """

    @abstractmethod
    def df(self, t: float) -> float:
        """Return the discount factor for maturity ``t`` in years.

        Parameters
        ----------
        t:
            Time to maturity in years. Must be ``>= 0``.

        Returns
        -------
        float
            Discount factor ``P(t)``. For ``t == 0`` the return value MUST
            be ``1.0`` within floating-point tolerance.
        """

    @abstractmethod
    def df_vector(self, t: Sequence[float]) -> list[float]:
        """Vectorized discount factors for multiple maturities.

        Parameters
        ----------
        t:
            Sequence of maturities in years. Each element MUST be ``>= 0``.

        Returns
        -------
        list[float]
            Discount factors aligned with ``t``.
        """


class YieldCurve(ABC):
    """Zero-coupon yield curve supporting continuously-compounded rates.

    The curve stores zero rates :math:`r(t)` and derives discount factors
    via the standard relation ``P(t) = exp(-r(t) * t)``.
    """

    @abstractmethod
    def zero_rate(self, t: float) -> float:
        """Return the continuously-compounded zero rate for maturity ``t``.

        Parameters
        ----------
        t:
            Time to maturity in years. MUST be ``>= 0``.

        Returns
        -------
        float
            Zero rate as a decimal, e.g. ``0.0325`` for 3.25%.
        """

    @abstractmethod
    def df(self, t: float) -> float:
        """Return the discount factor implied by the zero curve.

        The default implementation computes ``exp(-zero_rate(t) * t)``.
        Subclasses MAY override when a more efficient closed form exists.
        """

    @abstractmethod
    def df_vector(self, t: Sequence[float]) -> list[float]:
        """Vectorized discount factors from the zero curve."""

    @abstractmethod
    def tenor(self) -> str:
        """Return the compounding convention, e.g. ``"CONT"`` or ``"ANNUAL"``."""


class CurveAdapter:
    """Compatibility shim shape for future FinancePy-backed implementations.

    This class is **not** a real adapter. It exists only to document the
    intended constructor contract once licensing permits integration::

        class FinancePyDiscountAdapter(DiscountCurve):
            def __init__(self, financepy_curve) -> None:
                self._curve = financepy_curve

            def df(self, t: float) -> float:
                return float(self._curve.df(t))

            def df_vector(self, t: Sequence[float]) -> list[float]:
                return [float(x) for x in self._curve.df(t)]

    Do **not** import FinancePy inside QNA source files. If integration is
    approved, keep all FinancePy-dependent code behind an optional import
    boundary with a clear license review note.
    """

    # Marker class only; no runtime behavior.
