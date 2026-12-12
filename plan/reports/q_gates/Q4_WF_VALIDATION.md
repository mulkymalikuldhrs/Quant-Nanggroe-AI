# Q4_WF_VALIDATION.md — Walk-Forward, Purge/Embargo, and Cost Validation

Generated: 2026-11-25

## Harness contract

`scripts/run_wf_validation.py`:

| Constant | Value |
|----------|-------|
| `SYMBOL` | `BTC-USD` |
| Train window | 252 bars |
| `WF_WARMUP` | 5 bars (longest label horizon) |
| `WF_PURGE` | 5 bars (asserted `>= WF_WARMUP`) |
| Test window | 63 bars |
| Cost model | `ExecutionSimulator(ExecutionConfig(market="valetax"))` — commission + slippage on entry and exit |
| Gross vs net | same trade list with raw prices / zero commission kept separately |

`python scripts/run_wf_validation.py --check` → **exit 0**:

```
fold table: 1 folds over 320 bars (train=252, purge=5, test=63)
  source: documented minimum (no readable cache)
check: OK (purge>=warmup, cost model loads, no fit window reaches its test window;
nothing measured, nothing written)
```

The check measures nothing. It proves the fold scheme, cost-model import, and
that no fit window reaches its test window.

## Tests

```
python -m pytest tests/test_wf_null_train_reference.py tests/test_wf_per_fold_fit.py \
  tests/test_wf_regime_anchors.py tests/test_wf_status_null_honesty.py \
  tests/test_no_fabricated_oos_evidence.py -q
74 passed, 13 warnings in 22.98s
```

Notable pinned properties:

- `test_cpcv_folds_refit_on_their_own_in_sample_window` — per-fold fit uses its
  own purged slice, with `purge_gap=3, embargo=2`.
- `test_decision_window_never_reads_a_bar_at_or_after_its_stamp` — no
  look-ahead.
- `test_flat_everywhere_is_reported_not_fabricated` — flat is not zero.
- `test_absent_oos_folds_are_excluded_rather_than_scored_zero`.
- `test_default_output_is_not_the_preserved_evidence_dir`.
- `test_refuses_to_clobber_a_populated_destination`.
- `test_no_fabricated_oos_evidence`.

## Measured artifacts (not regenerated)

`data/strategy_stats_prefix_fix/*.json` — 94 files:

| Status | Count |
|--------|-------|
| `validated` | 20 |
| `ERROR_UNMEASURED` | 61 |
| `insufficient_trades_per_fold` | 6 |
| `oos_not_consistent` | 4 |
| `degenerate_oos` | 3 |

Only 20 have `evidence=MEASURED`; 74 have `evidence=NONE`. The check above does
**not** re-measure them, and this audit did not rerun the 15+ minute batch.
Those files live under `data/`, which is gitignored and unversioned.

## Cost caveat

The runner is net-of-costs, but `docs/GAPS.md` G-47 records slippage as
`measurable: false` for the permission map. The model applies a calibrated
slippage assumption; it is not measured from this broker's fills. Gross and net
are both reported so the cost drag is visible.

## Gate evidence
- Gate: Q4
- Generated: 2026-11-25
- Commands: `python scripts/run_wf_validation.py --check`; `python scripts/permission_evidence_gate.py`; 74-test WF suite
- Result: PASS
