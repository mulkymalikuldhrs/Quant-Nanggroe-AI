> **ARCHIVED STRATEGY_DATA_INTEGRITY.md — do not act on this file at the repo root.**
>
> Consumed by the unmeasured-exit audit; see docs/SESSION-SYNC-2026-10-02-UNMEASURED-CAUSES.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `STRATEGY_DATA_INTEGRITY.md`.

---

# Strategy Evaluation — Data Integrity Findings

**Date:** 2026-09-27
**Source of truth:** `data/strategy_eval.db` (46 `strategy_stats` rows, 578 `signal_outcomes`)
**Code:** `quant_nanggroe/engine/agentic/strategy_evaluator.py`

These findings correct `STRATEGY_AUDIT_REPORT.md`, which is **not** reliable
on strategy profitability. Every claim below was re-derived from the database
and the writer code.

---

## F1 — CRITICAL: the "only profitable strategy" does not exist

`STRATEGY_AUDIT_REPORT.md` states:

> Strategies Profitable (Live) | 1 (`edge`) | `strategy_eval.db` — +5.20 expectancy, 25 trades

**`edge` is not a strategy.** Verified three ways:

- Not present in **any** `.db` in the repo (searched every table/column for `%edge%`) — 0 hits.
- Not a module in `quant_nanggroe/strategies/` (5 modules; none match).
- The strategies that actually have data are exactly:
  `aroon, day, ensemble, probe, smc, unknown`.

The strategy-level aggregate rows in the DB carry an **empty symbol**, i.e. they
are per-strategy rollups. A rollup with a blank symbol is easy to misread as a
strategy named after its own key.

**The numbers do not match either.** Sharpe `11.16` is real, but it belongs to
`unknown` / **`XAUUSD.vxc`** — 22 trades, 86.4% win rate, expectancy **54.32**.
The report's "25 trades / 84% / +5.20" matches no row in the table.

> `XAUUSD.vxc` / `XAGUSD.vxc` carry a malformed `.vxc` suffix (vs the real
> `XAUUSD.vx`). Treat both rows as suspect input, not as performance evidence.

**Consequence:** there is currently **no verified profitable strategy**. The
headline claim of the strategy report is unsupported.

---

## F2 — `profit_factor = inf` defeats any profit-factor gate

```python
stats.profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
```

**15 of 46 rows store `inf`** — every strategy with no losing trade in the window.
`inf` compares greater than *any* threshold, so any downstream `pf > x` gate
passes trivially. Worst observed:

| strategy | symbol | trades | wins | losses | PF | enabled |
|---|---|---|---|---|---|---|
| `probe` | `PROBE` | 1 | 0 | 0 | **inf** | **1** |
| `ensemble` | `ETHUSD.vx` | 6 | 0 | 0 | **inf** | 0 |
| `day` | *(none)* | 1 | 1 | 0 | **inf** | 1 |

`probe` is **enabled** with a single trade, zero wins and `pf=inf`.

**Fix direction:** a strategy with insufficient loss data must be
`None`/unrated, not `inf`. Never let "no losses yet" read as "excellent".

---

## F3 — Sharpe is annualised from raw trade PnL, so it is not comparable

```python
stats.sharpe = mean_ret / std_ret * np.sqrt(252)
```

`mean_ret`/`std_ret` are **per-trade PnL in account currency**, not returns,
and the `sqrt(252)` factor assumes daily observations. A Sharpe of `11.16`
from 22 trades, and `-292.57` for `ensemble/BTCUSD.vx`, are artefacts of that
mismatch — not risk measurements. The gate `MIN_SHARPE = 0.5` is being applied
to a number with no defined units.

---

## F4 — the disable gate only runs once a strategy already has trades

```python
if stats.total_trades >= MIN_TRADES:   # MIN_TRADES = 5
    ... disable ...
```

`stats.enabled` defaults to enabled. A strategy below 5 trades is **never
evaluated**, so `day` (1 trade) and `probe` (1 trade) stay enabled indefinitely
on no evidence. Combined with F2 this is the worst case: a brand-new strategy
with one breakeven trade is enabled with `pf=inf`.

---

## F5 — `outcome` column disagrees with `pnl`

`record_outcome` derives `outcome` from the sign of `pnl`
(`"loss" if pnl < 0 else "breakeven"`). But `probe` is stored as
`outcome='loss'` with `pnl = 0`. Any consumer that counts outcomes directly
rather than re-deriving from `pnl` will misclassify it.

---

## Correction to my own earlier claim

I initially flagged "25 of 46 rows have `wins + losses != total_trades`" as a
counter bug. **That was wrong.** `total_trades` includes trades with
`pnl == 0`, which are neither wins nor losses by definition, and the aggregate
rows are a 30-day window (`REVIEW_WINDOW_DAYS = 30`) while raw totals are
all-time. The arithmetic is consistent. No bug here.

---

## What is actually true right now

- 723 trades in `quant_nanggroe/data/qna_trade_journal.db`; **690 (95.4%) carry
  `strategy='unknown'`** — so per-strategy performance cannot be trusted
  regardless of the above.
- Of the 46 stat rows, the largest clean sample is `ensemble` (344 trades,
  Sharpe 0.79, expectancy 0.02, **disabled**).
- Genuinely enabled with a decent sample: `ensemble/USDJPY.vx`
  (49 trades, 57.1% win, Sharpe 8.72) and `ensemble/USDCAD.vx`
  (26 trades, 53.8% win, Sharpe 3.03) — but see F3 before trusting those
  Sharpe magnitudes.

**Bottom line: criterion #3 ("hedge fund ready") cannot be honestly signed off
on this data.** The blockers are F1 (fabricated headline), F2 (risk gate hole),
F3 (meaningless Sharpe units) and the 95.4% unknown attribution.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
