# TRACE_UI — 36 pages, ~100 proxy routes, zero mock JSON di api/
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Page→endpoint
| Page | Fetch | Status |
|---|---|---|
| terminal | positions/risk/price/orderbook + WS | LIVE; WS var_95/cvar_95/drawdown fixed ✓ |
| portfolio | summary/performance/equity/risk + brokers | LIVE; hero MT5-first jujur |
| risk | getRisk + risk-config + summary | LIVE; perf 0→— ✓ |
| strategies | backtest strategies + WF + perf batch | LIVE; MSNR mock tab DELETED ✓ |
| architecture | none (static pre) | STATIC MAP badge ✓ |
| market/brokers/committee/evaluator/pipeline/qna-status | proxies + unwrap snake→camel di api-client | LIVE; qna-status defaults FX ✓ |
| sidebar | none | nav statis; footer "see /pipeline" ✓ |

## Sisa
- U1 `api-client.ts:341 num()` → 0 masking → null + —.
- U2 `getStrategies:251` fabrikasi verdict/gate/sharpe → label derived atau pindah backend.
- U3 `strategies:59` weight-50 fake → alokasi nyata atau hapus (push fake ke backend!).
- U4 pola `?? 0` (`portfolio:79`, `market:70`, `strategies:227`) → — + unavailable.

## Verify
tsc ✓ vitest 79/0 ✓ `next build` 0. Tiap halaman backend-mati → —, bukan $0.00.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
