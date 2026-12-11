> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# QuantMuse Strategy Framework Import

This subtree ports the QuantMuse strategy interface contracts into QNA.

## Provenance
- Source repo: `E:\QuantMuse`
- Original package: `E:\QuantMuse\data_service\strategies`
- Original files:
  - `strategy_base.py:1`
  - `strategy_registry.py:1`
  - `strategy_runner.py:1`
  - `builtin_strategies.py:1`
- License: MIT

## Contents
- `base.py` — `StrategyBase`, `StrategyResult`
- `registry.py` — `StrategyRegistry`, `strategy_registry`
- `runner.py` — `StrategyRunner`
- `builtin.py` — QNA-wrapped builtins:
  - `QuantmuseMomentumStrategy`
  - `QuantmuseValueStrategy`
  - `QuantmuseQualityGrowthStrategy`
  - `QuantmuseMultiFactorStrategy`
  - `QuantmuseMeanReversionStrategy`

## Notes
- Interfaces are preserved, but implementation is QNA-native.
- No QuantMuse dependencies (`FactorScreener`, `StockSelector`) are imported.
- Builtins are designed for QNA broker connectors, not QuantMuse execution paths.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
