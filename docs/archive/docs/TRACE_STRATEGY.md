# TRACE_STRATEGY — registry → allocation → evaluation → disable
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Chain
`strategies/__init__.py:34` 139 regs (81 live .py / 58 archive) → `strategy_allocation.py:189` CPCV admission (fail-open non-proven-bad; cover 3/81: kaufman_ama, multi_timeframe, native_smc; escape `QNA_ALLOW_UNVALIDATED:246`) → `autonomous.py:1556/1590` gate → `strategy_evaluator.py:233` Sharpe<0.5/win<35%+n≥5→enabled=0, per-symbol rows ✓ → `review_all:336` disable+log → ??? (tak propagasi ✗).

## Breaks
- T1 3 sistem disable putus: evaluator SQLite vs lifecycle ACTIVE vs sentinel `__disabled__` (zero readers). `registry.py:104` cek lifecycle saja.
- T2 `strategy_lifecycle.py:71` tak panggil `_load:76` → empty → fallback all-strategies `:1547`.
- T3 signal starvation: ticket falsy→skip (`autonomous.py:1356`); miss→"unknown"→"ensemble" → strategi nyata tak capai MIN_TRADES.
- T4 WF triage ompong: MIN_WF_OOS_SHARPE=0.0 blokir hanya all-negatif (7); 53 empty-oos lolos.
- T5 78/81 tanpa CPCV cover → keputusan owner: karantina vs validasi massal.

## Verify
`review_all` di temp DB disable + tulis baris per-symbol (commit c6ec2da). Propagasi ke registry: belum.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
