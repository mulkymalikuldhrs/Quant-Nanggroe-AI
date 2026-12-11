> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Quant Nanggroe Algorithmics — T3.3 — Unresolved exits: where the 340 came from, and what still writes them

**Status:** investigation complete. Task `T3.3` stays `blocked`. No production code was changed.
**Date:** 2026-11-24 · **Branch:** `reconstruct_rust` · **HEAD at time of writing:** `7d09e388`

This document answers one question precisely — *what is the "340 unresolved exits" blocker, and is it still live?* — and deliberately separates three kinds of statement:

- **Measured** — read out of a journal, a test, or a generated report that is still on disk or in git history.
- **Derived** — arithmetic over measured totals plus a code invariant; the derivation is shown.
- **Not derivable** — the row-level fact died with the 904-row journal (`*.db` is gitignored at `.gitignore:42`; no backup and no git copy exists). Do not manufacture a split for it.

---

## 1. Bottom line

1. **340 is a label count, not an evidence count.** It is
   `SELECT COUNT(*) FROM trades WHERE outcome = 'unresolved'` on a 904-row canonical journal
   that existed on 2026-11-12 (`TRUTH.md` at `d91046ea`) and has since been deleted.
   The same snapshot measures **348** rows by evidence
   (`(pnl IS NULL OR pnl=0.0) AND (exit_price IS NULL OR exit_price=0.0)`).
2. **The 8-row difference is open positions, not rot.** `348 = 340 + 8` is forced by the
   two totals plus the migration invariant; proof in §3. Every one of the 340 unresolved
   labels carries no exit evidence, and the 8 residual rows are `outcome='open'`.
3. **No single sanctioned exit function exists.** Four independent writers can put a closed
   trade into the journal, plus a fifth that writes an unrelated DB (§4). `record_close`
   is the nearest thing to a chokepoint and has exactly one caller.
4. **The one live-path writer was defective and is now fixed** (**FIXED**, 2026-11-24):
   `quant_nanggroe/engine/execution/manager.py` used to write
   `outcome='unresolved'` **with a non-zero `exit_price` and `pnl=NULL`** for every
   engine-initiated close (time-stop, session/RR exit, reversal), via a raw
   `INSERT OR REPLACE` at `:725-799` plus an unguarded `record_open` at `:811`.
   Those rows were invisible to the 348 metric, were never re-filed by the
   migration, and were counted as *measured* in the win-rate denominator. The raw
   writer is gone; a manager close now flows through the single helper
   `_journal_close_fill()` (`manager.py:65-180`, called at `:850-851`), which
   computes PnL from the open row's own `entry`/`side` and writes a targeted
   UPDATE through `record_close` (`pnl`, `exit_price`, `outcome`, `close_time`,
   `quantity` only). `entry` is never rewritten, no row is replaced, `record_open`
   runs for entries only, and an unpriced close writes nothing (the row stays
   `open` with `exit_price=NULL` for MT5 sync) instead of claiming `unresolved`.
   Pinned by `tests/test_close_path_outcome.py` (4 tests).
5. **The historical cohorts are fixed in code but unrecoverable in data** (key-change bug
   `1911caab`; fabricated-zero writer `ec5d3144`). Their rows can only be repaired by an MT5
   history backfill, and only if the terminal still holds the deals (**DEFER**).

---

## 2. "Unresolved" has four different definitions in this repo

Confusing them is the root of the number dispute. All four are legitimate for their consumer;
none is a synonym for another.

| # | Name | SQL predicate | 904 snapshot | Consumer |
|---|------|---------------|-------------:|----------|
| 1 | **Label** | `outcome = 'unresolved'` | **340** | `scripts/verify_truth.py:351-353`; TRUTH.md line 24; every doc that quotes 340 |
| 2 | **Evidence (no exit evidence)** | `(pnl IS NULL OR pnl=0.0) AND (exit_price IS NULL OR exit_price=0.0)` | **348** | `quant_nanggroe/engine/journal_sync.py:86-92`, `scripts/verify_truth.py:279-285`, `get_journal_stats()['unresolved_exits']` |
| 3 | **Evidence, open excluded** | #2 `AND COALESCE(outcome,'') != 'open'` | **340** | `scripts/measure_oos_evidence.py:167-183` (`INTEGRITY_SQL`) |
| 4 | **Closed without P&L** | `close_time IS NOT NULL AND pnl IS NULL` | not recoverable | `quant_nanggroe/api/routes/portfolio.py:573-576` (equity curve) |

Why #1 and #3 coincide at 340: `migrate_unresolved_exits`
(`journal_sync.py:270-330`) re-files **every** evidence-less row that is not explicitly
`open` to `outcome='unresolved', pnl=NULL`. So the set {evidence-less, non-open} *is* the
set {label = unresolved}. Why #2 is 8 higher: `_UNMEASURED_EXIT_SQL` does **not** exclude
`open`, so genuinely open positions are counted as "unresolved exits" by the metric that
feeds TRUTH and `/health`. That is a naming/attribution defect, not a counting error, and
it is why `get_journal_stats()['unresolved_exits']` overstates unresolved *exits* by the
number of live positions.

Nothing in the schema records *why* a row is unmeasured. `close_reason` is free text
(sync copies the broker's close comment), which is why the only cause decomposition in the
repo lives in a SQL `CASE` (`scripts/measure_oos_evidence.py:457-478`), not a column.

---

## 3. Reproduction of 340, and the accounting identity

### 3.1 The two archived measurements

The canonical journal was 904 rows on 2026-11-12. The generated `TRUTH.md` at that commit says,
verbatim (`git show d91046ea:TRUTH.md`):

> `quant_nanggroe\data\qna_trade_journal.db`: 340 of 904 rows are `outcome='unresolved'` -- **exits whose P&L was never observed**; 4 carry `pnl` = 0.0; 40 carry no close reason; 122 are `strategy='unknown'`.

> net PnL **+237,123.14**, profit factor **1.201**, max drawdown **-183,103.73** over 904 rows (221 win / 331 loss / 4 measured flat) ... **348 rows carry no exit evidence** (pnl null/0.0 *and* exit_price null/0.0).

A second snapshot exists at `72744ebc` (2026-10-31, 881 rows) with the same structure:
340 unresolved, 348 no-evidence, 40 no close reason, 120 `unknown`, net +237,126.67,
219 win / 312 loss / 2 measured flat.

`data/trading_permission.json:10-13` (regenerated from the journal, 881-row snapshot) records
the same partition from the other side: `journal_trades: 881`, `closed_trades: 533`,
`unresolved_trades: 348`.

Current `TRUTH.md` (HEAD) no longer prints journal counts — it only states
"Single `qna_trade_journal.db`. No split-brain." (`TRUTH.md:19`). Every "340 unresolved"
quoted in `AGENTS.md:205`, `plan/archive/*`, and `plan/opencode/reports/ORCH-WAVE1-RESEARCH.md:40`
is downstream of the `d91046ea` snapshot and describes a journal that no longer exists.

### 3.2 Why the journal cannot be re-queried

- `quant_nanggroe/data/qna_trade_journal.db` today is a **65,536-byte, 35-row test artifact**
  (`breakeven 3 / loss 24 / unresolved 3 / win 5`), mtime 2026-11-24 08:31. It is not the book.
- `*.db` is ignored at `.gitignore:42`; no journal blob is in git history; no copy exists on C:.
  The 904-row row-level split is therefore **not derivable**. Anything that presents one is invented.

### 3.3 The identity

Measured totals at 904: 221 win + 331 loss + 4 measured flat = **556 measured**; **340** label
`unresolved`; hence 904 − 556 − 340 = **8 rows in a third state**. At 881: 219 + 312 + 2 = 533
measured; 881 − 533 − 340 = **8 again**.

Those 8 are **open positions**. Derivation:

- Let `E = 348` (evidence-less), `U = 340` (label unresolved), and let `b` be the number of
  `U` rows that *do* carry exit evidence. Evidence-less rows outside `U` number `348 − (340 − b) = 8 + b`.
- But `U` is the only non-open label the migration leaves evidence-less (any other non-open,
  evidence-less row is re-filed to `unresolved` on the next `_ensure_schema`, which every
  `record_open`/sync runs). So the evidence-less rows outside `U` must be `open` — and there
  are only **8** rows outside `U` in total. Hence `8 + b ≤ 8`, so **`b = 0`**.
- Therefore all 340 unresolved rows are evidence-less, all 8 residual rows are evidence-less
  and not `unresolved`, and the only such label the writers/migration produce is `open`
  (`journal_sync.py:1186-1191`).

Corollary: **the 340 contain no `exit_price` at all.** That matters for §5 — the current live
writer (which always stamps a non-zero exit price) cannot be the source of the 340; it is a
*newer* defect that produces a different, invisible population.

Cross-check in the 723-row era: `tests/test_journal_unresolved.py` docstring records
`('open', 1)` and 364 evidence-less, i.e. open rows grew 1 → 8 between that snapshot and 881
while unresolved labels *fell* 364 → 340. The growth is real, and §4/§5 explain where it comes from.

---

## 4. Every write path that can close a trade

| # | Writer | Entry point | Sanctioned? | What it writes on a close | Failure mode |
|---|--------|-------------|-------------|---------------------------|--------------|
| 1 | MT5 deal sync | `journal_sync.py:727` `sync_mt5_deals`; row build `:848-866`; UPDATE `:924-931`; INSERT `:945-953` | **Yes — SSOT** | broker `exit_price`, broker PnL (profit+commission+swap), `_classify_outcome(pnl)`; no close deal ⇒ `exit_price=NULL, close_time=NULL, pnl=NULL` ⇒ `unresolved` | returns `{"errors":[...]}` if MT5 missing/init fails; no retry queue, only the next scheduler tick |
| 2 | `record_close` | `journal_sync.py:1224`; UPDATE `:1278-1284`; fallback "newest unresolved/open row" `:1264-1285` | **Yes (wrapper)** | caller-supplied `exit_price/pnl/outcome/close_time`; `unresolved` if `pnl is None` | catches every exception, logs `warning`, returns `False` (`:1293`); caller ignores the return |
| 3 | ExecutionManager raw SQL | `engine/execution/manager.py:725-799`, `INSERT OR REPLACE INTO trades` at `:766` | **No — bypass** | see §5 category D | wrapped in `try/except` → `logger.debug("Paper fill journaling skipped")` at `:790-793` |
| 4 | `record_open` on **every fill**, including close fills | `manager.py:806-826`; `journal_sync.py:1157`, INSERT `:1186-1191` | Yes function, **wrong trigger** | if the ticket row is absent: `outcome='open'`, `close_time/exit_price/pnl=NULL` — for a fill that *was a close* | `SELECT 1 FROM trades WHERE ticket=?` at `:1180`; returns True if present |
| 5 | Paper scripts | `scripts/paper_trade_run_all.py:246`, `_canonical.py:244`, `_temp.py:250` | **No** | synthetic rows into canonical `JOURNAL_DB`, `outcome = 'win' if net_pnl >= 0 else 'loss'` | n/a (offline scripts) |
| 6 | `live_engine.py:107` | writes `DATA_DIR/qna_live.db` | n/a | — | **different DB, not the canonical journal** |

Sanctioned callers today: `engine/agentic/autonomous.py:1685-1701` (`record_close`, only when
`exec_decision["closed_trade"]` is a broker-confirmed close), `hedge_fund/multipair.py:253-267`
(`record_open`), `manager.py:811` (`record_open`). There is no path where a close is *required*
to pass through one function: the sync writes rows directly, and the execution manager writes
rows directly.

Test suites write the real canonical path (`tests/test_journal_unresolved.py`,
`test_journal_stats_denominator.py`, `test_journal_evidence_predicates.py`,
`test_measure_oos_evidence.py`, `test_evolution_reads_real_journal.py`,
`test_signal_trade_linkage.py`, `test_scorecard_attribution.py`); the 35-row artifact on disk
is the proof.

So: **the gate fails open.** Journaling is best-effort by design — sync is the only path with a
recovery mechanism, and it silently no-ops when MT5 is unavailable. A close that sync never
sees is lost, not queued.

---

## 5. Category classification

Row counts are given only where they were measured; the 340's internal split is **not derivable**
(the DB is gone), so the total is attributed by *mechanism*, not by a claimed per-row count.

| Cat | Cohort | Mechanism / historical writer | Measured rows (723 snapshot) | Rows in the 904 snapshot | Live today? | Verdict |
|-----|--------|-------------------------------|-----------------------------:|------------------------:|-------------|---------|
| **A** | Never-closed rows — position opened, no close deal ever observed | Pre-`1911caab` row key was the *close* deal ticket when one existed, else the open ticket, so a re-sync inserted a second row; the original open row kept `close_time=NULL` forever. `sync_mt5_deals` now keys on the open-deal ticket (`journal_sync.py:820-848`) and writes `NULL`, never `0.0` (`:855-866`) | **225** (`8043da11`; 197/201 groups have the never-closed ticket strictly below its closed twin) | inside the 340, split unknown | **No** — fixed `1911caab` (2026-10-02) + `ec5d3144` (2026-10-01) | **DEFER (data)** — only an MT5 backfill can pair them |
| **B** | Closed-but-unpriced — "position gone from MT5", `exit_price=0.0, pnl=0.0` | Old disappearance reconciliation fabricated a zero; `_classify_outcome(0.0)` filed it `loss`/`breakeven`. Writer removed; `migrate_unresolved_exits` re-files these to `unresolved, pnl=NULL`, preserving `close_time` | **140** (`8043da11`) | inside the 340, split unknown | **No** — no current writer; string survives only in `scripts/measure_oos_evidence.py:52,437-478` | **DEFER (data)** — the close *time* is real, the price is unrecoverable |
| **C** | Genuinely open positions | `record_open` (`journal_sync.py:1186`) from `manager.py:867` / `multipair.py:254` | **1** (`test_journal_unresolved.py` docstring) | **8** (derived, §3.3) | **Yes, legitimately** | **DEFER** — the `record_open`-on-close trigger is fixed with D (it is entry-only now); historical open rows stay until MT5 sync prices them |
| **D** | Engine-initiated close → `unresolved` **with** an exit price, `pnl=NULL` | **Fixed 2026-11-24.** Old writer: `manager.py:752-763` set `_outcome='unresolved'` when `metadata['entry_price']` was falsy while keeping `_exit_price=fill.price`; no Order in this repo sets `metadata['entry_price']` (`autonomous.py:2959-2966`), so **every** time-stop / session-RR / reversal close took that branch. Now `_journal_close_fill()` (`manager.py:65-180`, called at `:850-851`) closes the open row with a targeted `record_close` UPDATE; `record_open` is entry-only (`:852-889`) | 0 (writer landed 2026-10-07 `9daf5c26`) | **0** — proved in §3.3 (`b=0`) | **No** — fixed, see §5.1 | **FIXED** (`tests/test_close_path_outcome.py`) |
| **E** | Synthetic / scripted / test rows in the canonical DB | `scripts/paper_trade_run_all*.py`; tests writing `JOURNAL_DB` | not derivable | not derivable | **Yes (latent)** | **DEFER (isolation)** — keep synthetic trades out of the canonical ticket space |

### 5.1 Category D — FIXED (2026-11-24)

`quant_nanggroe/engine/execution/manager.py`:

- **Deleted** the raw `INSERT OR REPLACE INTO trades` block (old `:725-799`). On the
  UNIQUE `ticket` it was a DELETE + INSERT, so it discarded `id` and every column it did
  not list, and overwrote `entry` with the exit price.
- **Added** the single close writer `_journal_close_fill(order, fill)` (`:65-180`), called
  from the fill path at `:850-851` when the order is `reduce_only`. It:
  1. reads the open journal row for the symbol (newest `outcome='open'`),
  2. computes realized PnL from **that row's** `entry`/`side` and the fill's
     price/quantity — `Fill` has no PnL field and no Order sets `metadata['entry_price']`,
  3. derives `outcome` with `journal_sync._classify_outcome` (win/loss/breakeven),
  4. writes a targeted UPDATE through the sanctioned `record_close` (only `close_time`,
     `exit_price`, `pnl`, `outcome`, `quantity`; `entry`/`ticket`/`open_time` untouched).
- **Unpriced close** (missing/non-finite/non-positive fill price, no open row, no known
  entry): writes nothing. `exit_price` stays NULL and the row stays `open` for MT5 sync,
  the only writer that can price an exit it observed. It is never labelled `unresolved`.
- **`record_open`** now runs only on non-`reduce_only` fills (`:852-889`), so a close
  cannot create a phantom open row.

Regression test: `tests/test_close_path_outcome.py` — priced close (`win`, correct
`entry`, `pnl == (exit-entry)*size`), priced loss (`loss`), unpriced close
(`exit_price IS NULL`, `outcome='open'`, not `unresolved`), and manager-close + MT5-sync
on the same position (`sync_mt5_deals` insert/update skips the already-priced row, so
exactly one row remains).

### Why category D was the dangerous one (pre-fix)

On a live book, category D is *worse than* the 340:

- The row has `exit_price > 0` and `pnl = NULL`, so it **fails** the evidence predicate in
  §2 #2 — it is not counted as unresolved at all. The 348 disclosure will stay silent while
  these rows accumulate.
- It is `outcome='unresolved'`, so the **label** count grows — which is how a live book can
  show "340 unresolved" with a *rising* number that the evidence metric never explains.
- `get_journal_stats()` computes `measured = total - unmeasured` from evidence, so this row
  counts as **measured** with a NULL PnL: it adds 0 to both gross legs (PF unaffected) but
  inflates `n` and deflates win rate — exactly the distortion `ec5d3144` existed to end.
- `migrate_unresolved_exits` never touches it (`exit_price != 0`), so it is permanent.
- `INSERT OR REPLACE` additionally **deletes and re-inserts** the row on the close-deal ticket,
  overwriting `entry` with `fill.price` (the reduce_only branch at `:776`). Before `1911caab`
  keyed sync rows by the close ticket, this was a direct clobber of the broker row; after it,
  it creates a *duplicate* row for the same economic trade (open ticket = broker row, close
  ticket = synthetic row).

`record_close` is now the writer the manager uses for closes (via `_journal_close_fill`,
§5.1), so this cohort can no longer be produced by the execution engine.

---

## 6. Live-trading impact

- **Order placement is unaffected.** Nothing in the journal write path can block or alter a
  fill: every writer is wrapped in `try/except` and the sync returns an error dict. The
  journal is downstream of execution.
- **Everything that reads the journal is affected**: `TRUTH.md` PnL caveat, `/health`
  `unresolved_exits`, the equity curve's unresolved marker, `measure_oos_evidence`'s disclosed
  bucket, `self_eval`/expectancy and the evolution input (`engine/evolution/trade_journal_source.py`,
  read-only). Category D biases the denominator without appearing in any unresolved count;
  category E can inject trades that never happened.
- **Correctness of the 340 itself**: all 340 are historical and immutable. After the §5.1 fix
  the execution engine can no longer produce the category-D variant, but the historical rows
  still need the data decision in §7; the residual categories (A/B/C/E) remain deferred.

---

## 7. What would settle the data (and what would not)

1. **MT5 backfill**: `sync_mt5_deals(backfill_days=365)` re-reads deals from the terminal. Rows
  whose close deal is still in the terminal's history get a real exit price and PnL; rows
  whose deals have aged out do not. This is the only sanctioned repair mechanism, and it
  cannot invent data.
2. **Grading each unresolved row against a broker statement** (an external export). Not
  available in this repo; if it ever is, grade by `symbol/side/entry/open_time`, never by ticket
  (the tickets are the thing the key-change bug got wrong).
3. **Marking them unusable** — a documented, explicit "this row's PnL is unknown forever"
  disposition — is the only honest alternative to (1). What must **not** happen is writing a
  0.0, an estimate, or a re-filed label that makes the evidence query return 0.

---

## 8. Recommended fixes (item 1 applied; T3.3 stays blocked on the data decision)

1. **FIXED (live):** the raw `INSERT OR REPLACE` block in
   `quant_nanggroe/engine/execution/manager.py` was removed. Closes now go through
   `_journal_close_fill` → `record_close` with PnL computed from the open row's entry;
   an unpriced close writes nothing (`exit_price` stays NULL, never `unresolved`), and
   `record_open` runs for entries only. See §5.1; pinned by
   `tests/test_close_path_outcome.py`.
2. **FIX (metric):** either exclude `outcome='open'` from `_UNMEASURED_EXIT_SQL`'s consumers
   that are named "unresolved exits" (`get_journal_stats`), or rename the published field.
   TRUTH's caveat should state "348 rows carry no exit evidence, of which 8 are open
   positions" instead of implying 348 unresolved exits.
3. **FIX (invariant):** make `record_close` reject `outcome='unresolved'` with a non-null
   `exit_price` unless the caller also supplies an unpriced-close reason; and add a test that
   no writer can create `(outcome='unresolved', exit_price>0, pnl IS NULL)`.
4. **DEFER (data):** the 340. Backfill, then freeze. Do not re-label to make a gate green.
5. **DEFER (isolation):** paper scripts and tests must not write `JOURNAL_DB`. Use a temp path
   or a dedicated `paper_tickets` namespace.

---

## 9. Tests that pin the honest behaviour

- `tests/test_close_path_outcome.py` — pins the fixed execution-manager close path: a
  priced close stores the realized PnL and a win/loss outcome with `entry` unchanged;
  an unpriced close stores `exit_price=NULL` and never `unresolved`; a later
  `sync_mt5_deals` on the same position does not duplicate the row. These fail against
  the pre-fix `INSERT OR REPLACE` writer.
- `tests/test_journal_unresolved.py` — pins `unresolved` vs fabricated zero, the migration,
  and the reader NULL handling; its docstring is the 723-row measurement quoted above.
- `tests/test_journal_stats_denominator.py` — pins the evidence-based denominator
  (`unresolved_exits`), and explicitly warns that running the migration is not a fix.
- `tests/test_journal_evidence_predicates.py` — pins that `exit_price`, not `pnl`, is the
  discriminator, and that a measured 0.0 exit stays a breakeven.
- `tests/test_unmeasured_exits_causes.py` — pins the exhaustive two-cause decomposition
  against the real journal (skips when the journal is absent).
- `tests/test_measure_oos_evidence.py`, `test_evolution_reads_real_journal.py`,
  `test_signal_trade_linkage.py`, `test_scorecard_attribution.py` — consumer-side guards.

---

## Appendix — commands used

```sql
-- Q1: the 340 (label)
SELECT COUNT(*) FROM trades WHERE outcome = 'unresolved';

-- Q2: the 348 (evidence; includes 'open')
SELECT COUNT(*) FROM trades
 WHERE (pnl IS NULL OR pnl = 0.0)
   AND (exit_price IS NULL OR exit_price = 0.0);

-- Q3: drift (evidence-less rows not yet labelled)
SELECT COUNT(*) FROM trades
 WHERE (pnl IS NULL OR pnl = 0.0)
   AND (exit_price IS NULL OR exit_price = 0.0)
   AND COALESCE(outcome, '') NOT IN ('unresolved', 'open');

-- Q4: cause split (measure_oos_evidence.py:457-478)
SELECT CASE
  WHEN close_time IS NULL
    THEN 'never closed (key-change bug, fixed 1911caab)'
  WHEN (pnl IS NULL OR pnl = 0.0) AND close_reason LIKE '%position gone%'
    THEN 'position gone from MT5 (migration artifact)'
  WHEN outcome = 'unresolved' AND close_time IS NOT NULL AND exit_price = 0.0
    THEN 'unresolved (closed but never priced)'
  ELSE 'other / unrecorded cause' END AS cause, COUNT(*)
FROM trades
WHERE (pnl IS NULL OR pnl = 0.0) AND (exit_price IS NULL OR exit_price = 0.0)
GROUP BY 1 ORDER BY 2 DESC;

-- Q5: open rows (measured 1 at the 723-row snapshot; 8 at the 904 snapshot by
-- the derivation in §3.3 -- never directly observed, the journal was deleted)
SELECT COUNT(*) FROM trades WHERE outcome = 'open';
```

All five were last run against the 904-row journal; it no longer exists. `git show d91046ea:TRUTH.md`
is the surviving measurement.
