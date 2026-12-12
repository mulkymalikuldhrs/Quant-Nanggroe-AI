# WEEKLY READINESS DELTA REPORT

**Date**: 2026-12-02
**Command**: `python scripts/readiness_score.py --diff`
**Exit Code**: 0
**Baseline File**: data/readiness_baseline.json

---

## Delta Summary

| Metric | Baseline | Current | Delta |
|--------|----------|---------|-------|
| **Verdict** | CAPITAL: NO-GO | CAPITAL: NO-GO | No change |
| **Score** | 25.0 / 120 | 25.0 / 120 | +0.00 |
| **Verdict Regressed** | — | — | **False** |

---

## Per-Criterion Deltas

| Status | Criterion | Baseline | Current | Delta |
|--------|-----------|----------|---------|-------|
| UNCHANGED | OOS profit-factor margin | 0.0 | 0.0 | +0.00 |
| UNCHANGED | OOS sample depth | 0.0 | 0.0 | +0.00 |
| UNCHANGED | TRUTH.md capital verdict | 0.0 | 0.0 | +0.00 |
| UNCHANGED | admitted strategy clears OOS bar | 0.0 | 0.0 | +0.00 |
| UNCHANGED | circuit-breaker module present | 5.0 | 5.0 | +0.00 |
| UNCHANGED | circuit-breaker test coverage | 5.0 | 5.0 | +0.00 |
| UNCHANGED | kill-switch module present | 5.0 | 5.0 | +0.00 |
| UNCHANGED | kill-switch test coverage | 5.0 | 5.0 | +0.00 |
| UNCHANGED | no open capital-blocking gap | 0.0 | 0.0 | +0.00 |
| UNCHANGED | oos_profit_factor>=1.30 (net basis) | 0.0 | 0.0 | +0.00 |
| UNCHANGED | oos_trades>=200 (net basis) | 0.0 | 0.0 | +0.00 |
| UNCHANGED | plan evidence hygiene | 5.0 | 5.0 | +0.00 |

---

## Hard Gate Status (Current)

| Gate | Status | Detail |
|------|--------|--------|
| OOS profit-factor ≥ 1.30 (net) | **FAIL** | No net-basis OOS evidence in permission map |
| OOS trades ≥ 200 (net) | **FAIL** | No net-basis OOS evidence in permission map |
| Admitted strategy clears OOS bar | **FAIL** | No admitted strategy clears both thresholds on net basis |
| No open capital-blocking gap | **FAIL** | GAPS.md:97 has open capital gap |
| TRUTH.md capital verdict | **FAIL** | TRUTH.md:19 carries NO-GO capital verdict |
| Kill-switch module present | **PASS** | quant_nanggroe/engine/risk/kill_switch.py exists |
| Kill-switch test coverage | **PASS** | tests/test_kill_switch_*.py exists |
| Circuit-breaker module present | **PASS** | quant_nanggroe/engine/core/circuit_breaker.py exists |
| Circuit-breaker test coverage | **PASS** | tests/test_entrypoint_kill_switch.py exists |

---

## Notes

1. **Baseline Score (25)** reflects the state when the baseline was saved — only structural gates (modules + tests + plan hygiene) pass. The 4 OOS/evidence gates and 1 TRUTH/GAPS gate remain FAIL.

2. **Current Score (25)** is identical — no regression, no improvement.

3. **data/readiness.json was stale** (showed 107.53/120 with OOS gates passing). It was regenerated on 2026-12-02 from the live scorer and now matches this report: 25.0/120, all OOS/evidence gates FAIL because `data/trading_permission.json` carries no net-basis OOS evidence.

4. **Next Action**: Update `data/trading_permission.json` with valid net-basis OOS evidence, or regenerate baseline after fixing the hard gates. The score cannot rise without evidence (negative control).

---

## Command Output (Full)

```bash
$ python scripts/readiness_score.py --diff
READINESS DELTA REPORT
============================================================
Baseline verdict: CAPITAL: NO-GO
Current verdict:  CAPITAL: NO-GO
Verdict changed:  False
Verdict REGRESSED: False
Baseline score:   25.0
Current score:    25.0
Score delta:      +0.00

Per-criterion deltas:
------------------------------------------------------------
  UNCHANGED  OOS profit-factor margin: 0.0 -> 0.0 (+0.00)
  UNCHANGED  OOS sample depth: 0.0 -> 0.0 (+0.00)
  UNCHANGED  TRUTH.md capital verdict: 0.0 -> 0.0 (+0.00)
  UNCHANGED  admitted strategy clears OOS bar: 0.0 -> 0.0 (+0.00)
  UNCHANGED  circuit-breaker module present: 5.0 -> 5.0 (+0.00)
  UNCHANGED  circuit-breaker test coverage: 5.0 -> 5.0 (+0.00)
  UNCHANGED  kill-switch module present: 5.0 -> 5.0 (+0.00)
  UNCHANGED  kill-switch test coverage: 5.0 -> 5.0 (+0.00)
  UNCHANGED  no open capital-blocking gap: 0.0 -> 0.0 (+0.00)
  UNCHANGED  oos_profit_factor>=1.30 (net basis): 0.0 -> 0.0 (+0.00)
  UNCHANGED  oos_trades>=200 (net basis): 0.0 -> 0.0 (+0.00)
  UNCHANGED  plan evidence hygiene: 5.0 -> 5.0 (+0.00)
Exit code: 0
```

---

**Next Weekly Delta**: 2026-12-03 (Monday per maintenance.md cadence)