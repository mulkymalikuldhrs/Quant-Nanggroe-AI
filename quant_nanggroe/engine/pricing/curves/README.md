> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# QNA Pricing Curves

## License blocker: FinancePy is GPL-3.0-or-later

FinancePy (`E:\FinancePy`) is released under **GPL-3.0-or-later**. QNA is
proprietary software. Importing or copying FinancePy code into QNA would
infect QNA's distribution under GPL, which is unacceptable for the project's
license. This package therefore contains QNA-owned curve interfaces and a
minimal interpolator implementation.

## What this package provides

| File | Purpose |
| --- | --- |
| `base.py` | Abstract `DiscountCurve` and `YieldCurve` interfaces plus a docstring adapter sketch. |
| `interpolator.py` | `LinearInterpolator` and `FlatForwardInterpolator` implemented with NumPy only. |
| `__init__.py` | Package exports. |

These interfaces are designed so that a future FinancePy adapter can replace
the local interpolator without changing QNA's pricing engine.

## Planned FinancePy integration path

The reference implementations are:

* `financepy.market.curves.discount_curve.DiscountCurve`
* `financepy.market.curves.yield_curve.YieldCurve`

If FinancePy licensing changes, or if the legal team approves a permissively
licensed fork, integration steps are:

1. Make FinancePy an *optional* dependency, never a hard requirement.
2. Implement adapters in a separate file, e.g. `financepy_adapter.py`, kept
   behind a feature flag or environment variable.
3. Run a full license review before merging any FinancePy-bound code.
4. Add tests that exercise the adapter path only when FinancePy is installed.

Until then, QNA's pricing engine MUST NOT import FinancePy modules directly.

## Usage

```python
from quant_nanggroe.engine.pricing.curves import (
    DiscountCurve,
    LinearInterpolator,
)

interp = LinearInterpolator(t=[0.0, 1.0, 2.0], df=[1.0, 0.97, 0.94])
print(interp.df(0.5))
```

## Style notes

* Type hints and ``Optional`` fields follow QNA conventions.
* No magic numbers; interpolation math is explicit and unit-tested elsewhere.
* This module intentionally avoids FinancePy-style API surface beyond the
  small set QNA actually needs.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
