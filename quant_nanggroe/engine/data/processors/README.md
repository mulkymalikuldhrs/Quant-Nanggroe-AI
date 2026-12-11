> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Data Processors

Partial port of `E:\FinRL\finrl\meta\preprocessor\preprocessors.py` for use
inside `quant_nanggroe.engine.data.processors`.

## Scope

* `base.py` — abstract `DataProcessor` interface mirroring `finrl.meta.data_processor.DataProcessor`.
* `features.py` — `data_split`, `GroupByScaler`, and `FeatureEngineer`.
* `indicators.py` — pure-pandas/numpy indicator helpers replacing `stockstats`.

## Constraints

* No TA-Lib dependency.
* No Yahoo/Alpaca backend imports.
* `stockstats` is optional; pandas/numpy fallback is the default.
* Every public symbol retains a provenance docstring citing the original FinRL file:line.

## License

MIT, matching the upstream FinRL license for the original file at
`E:\FinRL\finrl\meta\preprocessor\preprocessors.py`.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
