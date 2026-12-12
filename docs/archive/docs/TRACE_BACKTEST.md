# TRACE_BACKTEST — validity engine vs registry
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Valid (engine inti)
- `engine.py:147,169` shift(1) next-bar; vol shift(1). `walk_forward.py:338` refit per-fold; `:206` warning precomputed; `:620` purge+embargo. `cpcv.py:451` purge, `:495` embargo.
- Costs engine: `execution.py:52,61` tabel + valetax; `engine.py:104` wire; `backtest.py:162` commission+slippage.

## Invalid (plumbing)
- W1 WF registry cost-free: `run_wf_validation.py:95-123` tanpa commission/slippage → Sharpe inflated; CPCV script pakai engine → registries incomparable.
- W2 venue/TF mismatch: daily Yahoo/Binance vs live MT5 intraday `.vxc` spread/rollover; `auto_adjust` False vs True inkonsisten.
- W3 PSR/DSR/MC orphan: `psr.py:80,153,195`, `monte_carlo.py:108` tak dipanggil run/admission.
- W4 stats holes: CPCV win_rate null (probe attrs salah `build_cpcv_entry:122`); WF entries `walk_forward_results:[]` tapi status active; `under_sampled` diabaikan admission; endpoint batch pakai rolling bukan CPCV.
- W5 data: WF yfinance daily + cache; CPCV yfinance 2y; tanpa MT5 loader di `loaders/`.

## Verify
Re-run dengan costs → Sharpe jujur turun. Registry baru bertimestamp.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
