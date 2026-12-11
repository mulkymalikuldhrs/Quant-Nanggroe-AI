# W2C Re-verify — Walk-Forward Harness v2 and Evidence (2026-11-27)

Scope: T4.1–T4.5. Evidence is a real pytest run plus the three machine-written OOS evidence files.

## Gate evidence

- Gate: G4
- Result: PASS
- Command: `flock .tmp_qna_pytest.lock env PYTHONPATH= QNA_LIVE_TRADING=0 QNA_MT5_LIVE=0 QNA_SCHEDULER_ENABLED=0 .venv/Scripts/python.exe -m pytest --basetemp=<tmp> quant_nanggroe/tests/test_evidence_v2.py tests/test_wf_validator.py tests/test_momentum_sweep.py tests/test_strategy_lifecycle.py tests/test_wf_per_fold_fit.py tests/test_wf_null_train_reference.py -q`
- Exit code: 0
- Output: `103 passed, 2 warnings in 12.94s`

## Task coverage

| Task | Evidence | Result |
|------|----------|--------|
| T4.1 harness v2 | `tests/test_wf_per_fold_fit.py`, `tests/test_wf_null_train_reference.py` | 103-passed set includes both |
| T4.2 evidence v2 re-run | `quant_nanggroe/tests/test_evidence_v2.py` (path was `quant_nanggroe/tests/`, not `tests/`) | included |
| T4.3 validator repaired | `tests/test_wf_validator.py` | included |
| T4.4 momentum_sweep fixed | `tests/test_momentum_sweep.py` | included |
| T4.5 registry lifecycle | `tests/test_strategy_lifecycle.py` | included |

## OOS evidence as written by the runner

Source: `data/oos_evidence/*.json`, schema `qna.oos_evidence.v1`, `produced_by=scripts/paper_trade_new_quant.py`, BTC-USD 1h, 17,317 bars, net of `per_side_cost=0.00013`.

| Strategy | PF gross | PF net | Trades | Net PnL | Win rate | Verdict |
|----------|----------|--------|--------|---------|----------|---------|
| amihud_reversal | 1.036987 | 1.015875 | 96 | +1,633.07 | 0.3854 | GATE_FAILED |
| hawkes_momentum | 0.882989 | 0.865496 | 229 | -36,212.16 | 0.3013 | GATE_FAILED |
| vol_managed_momentum | 1.041009 | 1.020302 | 270 | +6,071.54 | 0.3370 | GATE_FAILED |

Gate reference is `min_oos_profit_factor=1.3`, `min_oos_trades=200`, `required_basis=net`. All three fail; the artifact is a refusal, not an admission. No number was edited to change a verdict.
