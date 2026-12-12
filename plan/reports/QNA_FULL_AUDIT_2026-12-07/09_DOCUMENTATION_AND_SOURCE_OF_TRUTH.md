# Documentation & Source-of-Truth Audit

**Status:** NOT YET VERIFIED

## Known context requiring re-verification

A previous audit found a mismatch between `TRUTH.md` and the current journal snapshot (previously reported as 145 vs 146 records and slightly different P&L / profit factor). Those values are historical leads only and must be recalculated from the current canonical journal before this report treats them as current facts.

## Required work

- Identify the canonical source for trade records, account identity, realized PnL, win/loss outcomes, strategy attribution, and equity.
- Identify every duplicate metric snapshot in `TRUTH.md`, dashboard, reports, generated JSON, and plan files.
- Recompute metrics from the canonical journal with a documented command and exact snapshot timestamp.
- Compare all published figures and correct stale documents without overwriting unrelated user edits.
- Verify that strategy status labels distinguish registry state, validation, admission, and actual tradability.
- Verify all docs describe the same live-trading permission state and safety gates.
- Mark stale docs with a date or superseded status rather than silently deleting history.

No historical metric value is asserted as current in this audit until it has been recalculated.

## Permission ledger note correction — 2026-12-07

The current `data/trading_permission.json` had an empty `strategies` map and two withdrawn strategy entries, but its `notes` string incorrectly said two strategies were admitted. The note has been corrected to state 0 admitted, both previous entries withdrawn, and the `measured` block is a historical 2026-10-18 snapshot rather than current evidence. The empty map and historical metric values were preserved. No strategy promotion, trading permission, or capital GO decision was made. JSON parsing passed and `permission_evidence_gate.py` returned `No strategies in ledger.` `verify_truth.py --check` is being re-verified after this edit.
