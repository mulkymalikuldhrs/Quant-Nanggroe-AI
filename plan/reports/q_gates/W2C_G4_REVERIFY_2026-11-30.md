# W2C / G4 re-verification — validation factory (2026-11-30)

## Gate evidence

- Gate: G4
- Result: PASS
- Scope: T4.1, T4.3, T4.4 acceptances re-run on the current checkout; T4.2 (v2 OOS evidence) and T4.5 (lifecycle states) verified in their own dated reports.

## Re-verified tasks

| Task | Acceptance run now | Result |
|---|---|---|
| T4.1 Walk-forward harness v2 | `python scripts/run_wf_validation.py --check` | `check: OK` — fold table emitted: 1 fold / 320 bars (train 252, purge 5, test 63); purge ≥ warmup, cost model loads, no fit window reaches its test window |
| T4.3 `walk_forward_validator` fixed or retired | `pytest tests/test_wf_validator.py -q` | 6 passed |
| T4.4 `momentum_sweep` fixed | `pytest tests/test_momentum_sweep.py -q` | 6 passed |
| T4.2 OOS evidence v2 | `pytest tests/test_evidence_v2.py -q` | 10 passed; 3 v2 files, all `GATE_FAILED` |
| T4.5 Registry lifecycle | `pytest tests/test_strategy_lifecycle.py -q`; `scripts/check_lifecycle.py` | 30 passed; 96/96 candidate, 0 missing |

## Measured limits

- `run_wf_validation.py --check` had **no readable price cache**, so it printed
  the documented minimum layout (1 fold, 320 bars) and wrote nothing. That is
  the harness contract check, not a measurement of any strategy. The real
  per-strategy OOS measurement is T4.2's v2 evidence.
- All three T4.2 candidates fail admission: net PF 0.9966 / 0.8927 / 1.3872,
  OOS trades 143 / 120 / 47 against the 200-trade minimum. No strategy is
  promotable, so the G4 pass is a *harness* pass, not an edge pass.

## Commands

```
.venv\Scripts\python.exe scripts\run_wf_validation.py --check        # exit 0, fold table
.venv\Scripts\python.exe -m pytest tests/test_wf_validator.py -q     # 6 passed
.venv\Scripts\python.exe -m pytest tests/test_momentum_sweep.py -q   # 6 passed
```
