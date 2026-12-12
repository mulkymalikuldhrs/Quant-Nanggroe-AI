# TRACE_DATA — tiap sumber: live / cached / stub / dead
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


| Source | File | Status |
|---|---|---|
| MT5 OHLCV | `autonomous.py:1956`, `candle_scheduler.py:404` | LIVE suffix-resolved, fail-closed |
| News Finnhub | `data_pipeline.py:120-169` | key hilang→None ✓; net-fail→cache; DB-err→[] (jujur: empty, downstream conf-0 cover) |
| COT CFTC | `data_pipeline.py:171-245`, `engine/cot/` | LIVE-berat; 4 jalur fetch (cot/ vs data/cot_provider vs positioning_scorer vs cot_position_guard) ✗ satu owner |
| Sentiment | `data_pipeline.py:247-314` | LIVE; conf 0 tanpa input ✓; DXY/VIX 0.0 permanen (ponytail, mati) |
| Scheduler | `candle_scheduler.py:204-453` | LIVE 1s tick; `is_running` flag-only ✗; self-heal re-init ✓ |
| CandleEvents | `candle_events.py:25-70` | LIVE ring-200, drop counter |
| TickStore 5s | `candle_scheduler.py:347`, `data/tick_store.py:49` | LIVE replay `market.py:361` |
| FeedRouter | DELETED | zero callers |
| FallbackChain | `data/fallback_chain.py:35` | STUB unwired |
| Calendar | `context_gate.py:82-95` | <3 fail → neutral (fail-open ✗, klaim fail-closed) |

## Verify
Matikan tiap sumber satu-per-satu → committee baca unavailable (conf<0.3 drop), bukan netral.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
