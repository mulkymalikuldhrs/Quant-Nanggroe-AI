# T12.3 Guard-Only Tuning — Minimal Diff

**Date**: 2026-11-25
**Scope**: guard/risk layer only. No strategy re-admission, no `data/trading_permission.json` write.
**Acceptance**: `diff` minimal + documented; walk-forward re-measured.

---

## 1. The diff is empty, and that is the justified outcome

```
$ git diff --stat quant_nanggroe/engine/risk/ scripts/run_wf_validation.py
(no output)
```

T12.3 authorises changing *only* parameters that are individually justified, and
rejects curve-fitting. A parameter is justified when a measurement shows the
current value is wrong. No such measurement exists on this machine:

| candidate parameter | current | why it is NOT changed |
|---|---|---|
| `MAX_RISK_PER_TRADE_PCT` | 0.5% | constitutional ceiling, derived from `Settings` `le` bound (`engine/risk/constants.py`); lowering it without an OOS sample is a guess |
| `MAX_DAILY_LOSS_PCT` | 2.0% | same derivation; no losing-day sample large enough to fit |
| `MANDATORY_STOP_LOSS_PCT` | 2.0% | ATR-based stop already adapts (`engine/risk/atr_sl.py`); a fixed change would fight it |
| `MIN_RISK_REWARD` | 2.0 | raising it cuts trade count below the 200-trade gate; that is gate-gaming, not tuning |
| fold scheme (252/63, 5-bar purge) | 7 folds | chosen for the 730-bar cache; changing it to manufacture more folds is curve-fitting by construction |

Changing any of these to improve a metric measured on **one asset over 730 daily
bars** is exactly the curve-fit T12.3 rejects. The honest minimal diff is zero
lines, and the honest measurement is the re-run below.

## 2. Walk-forward re-measured (isolated, non-destructive)

Command (writes only to a scratch dir; `data/strategy_stats_prefix_fix` and
`data/walk_forward_registry_prefix_fix.json` are untouched — verified 94 files
before and after):

```bash
cd /c/qna_main && WF_STATS_DIR='C:/qna_tmp_t133/stats' \
  WF_REGISTRY_PATH='C:/qna_tmp_t133/reg.json' \
  PYTHONPATH= .venv/Scripts/python.exe scripts/run_wf_validation.py
```

Provenance line emitted by the runner:

```
Data: BTC-USD 730 daily bars 2024-11-25 .. 2026-11-24
Provenance: source=validated_cache file=C:\qna_main\data\cached_ohlcv\BTC-USD_1d.tradeable.csv audit=CLEAN redownload=False
Strategies registered: 94
WF folds: 7
```

Result: recorded in `plan/reports/T13_WALK_FORWARD_V2_MEASURED.md` (T13.3), which
carries the per-strategy PF / trade-count / net-basis table this task's
acceptance requires.

## 3. What would change this verdict

A parameter becomes justified only with (a) an OOS sample from
`data/oos_evidence/` produced by `scripts/run_wf_validation.py` on more than one
asset, and (b) a per-fold dispersion small enough that the change is not one
fold's luck. Neither input exists (T4.2 blocked: `data/oos_evidence/` is empty).
Until then the guard constants stay as derived, and T12.3 closes on a **null
diff with a measured re-run**, not on a tuned parameter.