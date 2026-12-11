ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# P1 FinancePy Integration Plan

## Source Inspection Summary

### E:\FinancePy Top-Level Structure
- `financepy/` main package: `utils/`, `models/`, `products/`, `market/`
- `unit_tests/` and `regression_tests/` with 95+ and 115+ tests
- `notebooks/` with 90+ example notebooks
- `docs/` quickstarts + manual PDF
- `pyproject.toml`: version 1.0.2, requires Python 3.10–3.13
- `README.md` describes valuation design: `VALUATION = PRODUCT + MODEL + MARKET`

### License
FinancePy is licensed under **GPL-3.0-or-later**.
This is a strong copyleft license: derivative works that link/modify must generally be released under the same license.
QNA must treat FinancePy as a **separate process boundary** or accept GPL propagation for any combined work.

## Reusable Components (Most Relevant to QNA)

| Component | FinancePy Path | Reuse Target | Notes |
|---|---|---|---|
| Black-Scholes analytic pricing | `financepy/models/black_scholes_analytic.py` | Option pricing | Core greeks, implied vol routines |
| Black / shifted Black | `financepy/models/black.py`, `black_shifted.py` | Rates/vol | Useful for caps/floors, negative rates |
| Equity vol surface | `financepy/market/volatility/equity_vol_surface.py` | Vol surface | Interpolated equity vol |
| FX vol surface | `financepy/market/volatility/fx_vol_surface.py` | FX vol | Currency vol surfaces |
| Discount curves | `financepy/market/curves/discount_curve*.py` | Rates | Flat/polynomial/NSS/bootstrap variants |
| Composite discount | `financepy/market/curves/composite_discount_curve.py` | Multi-currency | Stacking curves |
| Equity option products | `financepy/products/equity/*` | Vanilla/barrier | Valuation entrypoints |
| SABR | `financepy/models/sabr.py`, `sabr_shifted.py` | Vol parameterization | Used in calibration chains |
| Heston | `financepy/models/heston.py` | Stochastic vol | Alternative to Black-Scholes |
| Sobol | `financepy/models/sobol.py` | MC variance reduction | For path-dependent risk |

## Coupling Risks
- **License propagation risk**: GPLv3; cannot simply `pip install` and link in-tree without legal review.
- **Heavy deps**: numpy 2.x, scipy 1.16+, pandas 2.x, numba/llvmlite compile-on-first-import.
- **Maturity/API stability**: FinancePy 1.0.2 is beta; class/function signatures may change.
- **Market data assumptions**: FinancePy uses its own `Date`, calendar, and day-count conventions; must align or translate with QNA date/time series sources.

## Adapter Pattern

Use a **separate adapter process/service** boundary so FinancePy never lives in the same Python import graph as QNA core.

### Proposed QNA Adapter Locations
- `quant_nanggroe/engine/risk/financepy_pricing.py`
- `quant_nanggroe/engine/risk/financepy_greeks.py`
- `quant_nanggroe/engine/data/financepy_fetchers.py`

### Integration Architecture
```
QNA Core
 └─ engine/risk/financepy_pricing.py  →  subprocess/HTTP adapter → isolated FinancePy runtime
 └─ engine/risk/financepy_greeks.py   →  same adapter surface
 └─ engine/data/financepy_fetchers.py →  optional data conversion helpers
```

### Contract Between QNA and FinancePy
1. QNA never imports `financepy` directly.
2. FinancePy runs in an isolated worker; communication via JSON over stdio/HTTP.
3. QNA sends: instrument descriptor + market inputs.
4. FinancePy returns: price/greeks as JSON with `result`, `error`, `model_meta`.
5. Lazy startup with clear errors on missing FinancePy installation or version mismatch.

## What to Port
1. **Pricing adapters** for equity/FX vanilla options using Black-Scholes/Black families.
2. **Greeks extraction** for delta/gamma/vega from FinancePy model outputs.
3. **Curve/vol surface translation**: convert QNA market data into FinancePy curve/surface inputs.
4. **Optional fetchers**: convert QNA OHLCV/vol feeds into FinancePy-compatible formats.

## Acceptance Criteria
1. `financepy_pricing.py` exposes `price_option(market_data, instrument)` without importing FinancePy directly at module load.
2. `financepy_greeks.py` exposes `compute_greeks(...)` with the same boundary.
3. `financepy_fetchers.py` converts standardized QNA data objects into FinancePy inputs.
4. Isolation failure mode is explicit: clear error if FinancePy runtime unavailable.
5. All three adapters have scoped tests using monkeypatching or recorded FinancePy JSON fixtures.

## Test Strategy
- **Unit**: mock FinancePy worker responses; validate QNA contract translation and error handling.
- **Integration**: optional spin-up of FinancePy worker only in `pytest -m financepy`.
- **Fixture-driven**: golden inputs/outputs for Black-Scholes pricing regression.

## Coupling Risks and Mitigation
- **GPL license**: do not vendor FinancePy code; keep it external dependency, run it in isolated process.
- **Dependency footprint**: pin FinancePy runtime requirements independently; do not merge with QNA requirements.
- **API drift**: pin FinancePy version in adapter runtime configuration; add schema validation on adapter IO.
- **Numba compile cost**: pre-warm FinancePy worker at startup, reuse process across requests.
- **Date convention mismatch**: convert all dates to `datetime.date` at boundary; avoid FinancePy `Date` objects in QNA.

## Execution Order
1. License review + legal sign-off on GPL boundary.
2. Implement adapter surface with fail-closed stubs.
3. Add JSON RPC adapter around FinancePy CLI worker.
4. Implement pricing + greeks adapters.
5. Tests + CI gate.

## Implementation Notes

### Files added
- `quant_nanggroe/engine/risk/financepy_pricing.py`: lazy imports `financepy.models.black_scholes_analytic`, exposes `european_option_price`, `american_option_price`, `implied_volatility`.
- `quant_nanggroe/engine/risk/financepy_greeks.py`: lazy imports the same module, exposes `compute_greeks(s, k, t, r, q, v, option_type="call") -> dict` with delta/gamma/vega/theta/rho.
- `quant_nanggroe/engine/data/financepy_fetchers.py`: normalizes OHLCV payloads to QNA schema; fail-closed on empty data.
- `quant_nanggroe/engine/risk/tests/test_financepy_pricing.py` and `test_financepy_greeks.py`: adapter contract tests with monkeypatched availability.

### Error surface
- `FinancePyPricingError`, `FinancePyGreeksError` exported from `quant_nanggroe.engine.risk`.
- `FinancePyFetcherError` exported from `quant_nanggroe.engine.data`.
- Each adapter raises its typed error when FinancePy is unavailable or inputs are invalid.

### License boundary note
- These adapters import FinancePy lazily and only when installed. FinancePy remains GPLv3; QNA does not vendor FinancePy source. Deployment must keep FinancePy as a separately installed dependency with GPL compliance handled by the deployment operator.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
