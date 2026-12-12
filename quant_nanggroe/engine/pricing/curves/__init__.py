"""QNA pricing curve interfaces.

This package defines the minimal curve abstraction QNA needs for discounting
and yield projection. It intentionally stays independent of FinancePy because
FinancePy is released under GPL-3.0-or-later, which is incompatible with
proprietary QNA distribution.

See ``README.md`` in this directory for the license rationale and the planned
integration path if FinancePy licensing ever changes or if a permissively
licensed alternative is adopted.
"""

from quant_nanggroe.engine.pricing.curves.base import (
    CurveAdapter,
    DiscountCurve,
    YieldCurve,
)
from quant_nanggroe.engine.pricing.curves.interpolator import (
    FlatForwardInterpolator,
    LinearInterpolator,
)

__all__ = [
    "DiscountCurve",
    "YieldCurve",
    "CurveAdapter",
    "LinearInterpolator",
    "FlatForwardInterpolator",
]
