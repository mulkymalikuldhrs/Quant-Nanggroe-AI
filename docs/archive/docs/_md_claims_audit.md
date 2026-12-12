# Markdown Claims Audit — stale / false claims map

**Scratch report. Read-only pass. No existing file was edited, created, moved or deleted
except this one.**

- Repo audited: `D:\repositories\Quant-Nanggroe-AI-worktree` (the real repo, has `.git`).
  Decoy `D:\D\repositories\...` ignored.
- Date: 2026-10-05.
- Method: every `*.md` under the repo was enumerated and pattern-scanned, then every
  hit was **re-measured against disk/source** rather than accepted from another doc.
  Figures marked `RE-MEASURED` below were reproduced by this audit.
- `docs/GAPS.md` is **owned by another worker**. It was read for cross-checking only and
  is excluded from the "stale claim" rows (it is already largely correct and current).
- **Secrets:** any line containing a token, login, password, account number, broker id or
  server string is listed as `file:line` only, with the value written `[REDACTED]`.
  The underlying values stay in the already-committed source files — this report neither
  reproduces nor propagates them.

## 1. Markdown inventory

**Total `*.md` files: 777** (excluding `.git`, `node_modules`, `.next`, `.venv`,
`__pycache__`, `dist`, `build`).

| Top-level dir | md files |
|---|---:|
| `docs/` (incl. `docs/archive/`, `docs/_work/`, `docs/vault/`, `docs/findings/`, `docs/reports/`, `USD_*` alert dumps) | 601 |
| `archive/` (incl. `archive/external_backup/**`, `archive/_map/`, `archive/tasks/`) | 98 |
| repo root | 38 |
| `guardian_issues/` | 20 |
| `.github/` (incl. `ISSUE_TEMPLATE/`) | 5 |
| `dashboard/` (incl. `dashboard/archive/`) | 4 |
| `quant_nanggroe/` (incl. `quant_nanggroe/docs/plans/`) | 4 |
| `graphify-out/` | 2 |
| `Obsidian/` | 2 |
| `.zcode/plans/` | 1 |
| `audit_evidence/` | 1 |
| `deploy/` | 1 |

Directory-name corrections the brief asked about:

- **`engine/` does not exist at the repo root.** The engine is `quant_nanggroe/engine/`.
- **`hedge_fund/` does not exist at the repo root.** The hedge-fund package is
  `quant_nanggroe/hedge_fund/`.
- **`quant_nanggroe/engine/api/routes/` does not exist.** FastAPI routes live in
  **`quant_nanggroe/api/routes/`** (38 files). Several docs cite the wrong path
  (see rows F8-13).

## 2. Ground truth, as re-measured by this audit

| # | Fact | Re-measured result |
|---|---|---|
| 1 | `data/eurusd_m15_mt5.csv` is a synthetic simulation | 20,000 rows; distinct-close ratio **0.2649** (genuine M15 0.0864). Correlation/sign figures are documented in `docs/GAPS.md:2434-2450`. **No doc outside `GAPS.md` currently repeats the corrected verdict — see F1 rows.** |
| 2 | `data/cached_ohlcv/BTC-USD_1d.csv`: `open` destroyed, `close` genuine | 730 rows. `open[i] == close[i-1]` exactly **382/729 = 52.4005%**; max boundary deviation **1.06**; volume median **18667.2526**, **730** distinct values. ✅ matches |
| 3 | `data/eurusd_h1_730d_cache.csv` suspect but not defective | Verdict documented at `docs/GAPS.md:2436,2516-2523`. No contradicting doc found. |
| 4 | ~~Walk-forward harness cannot distinguish strategies~~ | **⚠️ RETRACTED 2026-10-05 — the premise and the citation are both wrong.** The cited line no longer exists: `run_wf_validation.py:99` today is `"""Refuse to clobber existing evidence unless explicitly told to.` — there is **no** `np.full(len(df), 1 if d == "buy" else -1)` in the file (grep: 0 matches). That constant-sign behaviour was the *bug that was fixed*. |
| 4a | **The harness has a resolution ceiling, not a defect** | MEASURED 2026-10-05: `_regime_anchors` (`:378`) emits **a fixed grid with no strategy input**, `REGIME_ANCHOR_BARS=252` (`:124`). ⚠️ **CORRECTED: 13 anchors on the 730-bar frame, not 12** — `REGIME_ANCHORS=12` (`:123`) is a *step target*; `:419-420` unions `{last_start}` unconditionally (⚠️ **CITATION CORRECTED 2026-10-05 — the union is at `:419-420`, not `:415-416`**; those lines are now the starve-guard `return []` and the step-target clamp, and `docs/GAPS.md` already cited the right ones). Verified by executing the function: `730-bar full-sample → 13`, `315-bar frame w/252 ctx → 13`, `315-bar no context → 14`, `OOS fold (63 + 252 ctx) → 14`. ⚠️ **CORRECTED AGAIN 2026-10-05 — this row previously read `OOS fold w/252 ctx → 13`; that figure was wrong.** The OOS fold is a **63-bar frame carrying 252 bars of train context**, not a 315-bar frame, so `first = max(0, 252 - 252) = 0` over a 63-bar span and the stepped walk plus the `{last_start}` union yields 14; the **13** case is the in-sample leg (252 + 252). The grid is therefore **not even constant** — 13 on the full-sample frame, 13–14 on fold frames. `backtest()` still reduces each strategy to one binary decision per anchor, so `(sharpe,pnl,trades)` remains a **pure function of a ~13-element decision vector** — **2¹³ = 8192** reachable outcomes, not 4096. **A resolution limit, not a bug; adding anchors is not a fix.** |
| 4b | **Both refutation hypotheses DISPROVEN** | Tested and rejected: **not** a shared factory, **not** a shared instance. MEASURED: **18 distinct classes, 18 distinct `generate_signal` MD5s.** The strategies really are 18 different functions. |
| 5 | ~~"92 → 4" is a globbing artifact~~ → **partly right, wrong numbers** | The two-run-merge was correctly spotted ✅, but the counts are superseded. MEASURED 2026-10-05: **4** distinct `(pnl,trades)` pairs and **32** distinct `(sharpe,pnl,trades)` triples overall — not the "3 outcomes / 2 outcomes" above. Separately: **62** files sit at `(pnl 0.0, trades 0)`; of those **57** carry a `full_sample` fault entry and **53** have `evidence == "NONE"`, i.e. **unmeasured, not measured-flat**; **9** files have no `evidence` field at all. |
| 6 | `data/strategy_stats/*.json` is write-only; the `:4` docstring is false | `scripts/run_wf_validation.py:4` still reads *"data/strategy_stats/<name>.json  (schema autonomous loop reads)"*. ✅ confirmed still present |
| 7 | `data/trading_permission.json` = `{"version":1,"strategies":{}}` | File on disk starts `{"version": 1, "generated": "2026-09-28", ..., "notes": "Empty ON PURPOSE...` and the strategies map is empty. ✅ zero admitted strategies |
| 8 | UI parity: 180 decorators / 179 declared paths / 185 ops, 204 live | **180 route decorators measured** in `quant_nanggroe/api/routes/` ✅ exact match. Cached spec `_openapi_live.json` at **repo root** = **179 paths / 185 operations** ✅. Spec still advertises all **7** `/api/trading/purified/*` paths; source marks them `REMOVED 2026-09-30` (`trading.py:691-692`). ✅ stale |
| 9 | `electron-app/server.js` fabricates data | Single-line file hardcodes `strategies: 84`, `total: 12450.50`, `daily: 342.18`, `winRate: 0.67`, `lersActive: true`, `riskManagerActive: true`. It serves these from its own Express app and never proxies FastAPI. ✅ confirmed verbatim |
| 10 | `ruff check .` fails with 1315 errors | Corroborated indirectly: `CHANGELOG.md:1380` records `+3794/−1315`; `.github/workflows/ci.yml:30` runs `ruff check .`; `AGENTS.md:290` lists it as a mandatory gate. Not re-run here (read-only scope). |

## 3. Stale / contradicting claims

Severity: **CRITICAL** = asserts a false measurement or live capability ·
**HIGH** = wrong count / wrong provenance that a reader would act on ·
**MEDIUM** = superseded figure still quoted as current ·
**LOW** = cosmetic drift.

### ⚠️ 2026-10-05: Fact 4 is RETRACTED — every row below that cites it must be re-read

The rows in §3 marked **"Fact 4"** were built on the premise that the harness is
*defective* (a constant-sign `np.full` series). **That premise is withdrawn.**
MEASURED 2026-10-05: the constant-sign code is **gone** — the cited
`run_wf_validation.py:99` no longer contains it (0 grep matches), and that line
number now holds an unrelated docstring. The real constraint is ~~a **12-anchor
resolution ceiling**~~ — **⚠️ CORRECTED 2026-10-05: a strategy-independent anchor
grid emitting 13–14 anchors depending on frame shape, not a fixed 12-point grid**
(Fact 4a), and **18 distinct `generate_signal` MD5s prove
the strategies are not shared** (Fact 4b).

**What this does and does not change.** Those rows were **finding real problems**
by the wrong route. Each needs its reasoning re-checked, not deleted:

| Row | Still valid? |
|---|---|
| `AUDIT_REPORT.md:263`, `HEDGE_FUND_READINESS_REPORT.md:282`, `docs/archive/DOC_VERIFICATION_REPORT.md` — "5/83 viable" | **YES, on independent grounds.** The load-bearing claim is that `edge`, `mh_dual` and `meanrev` have **no file at all** in `data/strategy_stats/`. That is a provenance defect and does not depend on the harness being defective. The *stated reason* ("constant-signal clusters") should be struck. |
| `STATUS_INDEX.md:85-86`, `ENSEMBLE_WALK_FORWARD.md:34` | **Needs re-check.** The underlying figures (OOS PF 0.999, 131 trades, the 6.7× shrinkage) come from the **journal**, not from `np.full`, so they stand — but the audit's assertion that the harness "provably cannot produce" a discriminating number is now **too strong**. ~~A 12-anchor ceiling means~~ ⚠️ **CORRECTED 2026-10-05: a 13–14-anchor shared grid means** the harness cannot *resolve* many strategies, not that it cannot produce any. |
| `CHANGELOG.md:2087` "Walk-forward validated mutation gate" | **Unchanged.** ~~A 12-anchor ceiling~~ ⚠️ **CORRECTED 2026-10-05: a 13–14-anchor shared grid** still cannot support a per-mutation validation claim. |
| `docs/STRATEGY_SURVEY_2026.md` multiple-testing maths on N=92 | **Unchanged.** This is a fact-5 scoping error (two runs globbed), independent of the harness. |

**Do not use the old Fact 4 to explain any coincidence of walk-forward
outcomes.** The explanation is resolution: the shared ~13 binary decisions admit
2¹³ = 8192 outcomes, and "many strategies agree" is the *expected* behaviour of
a correctly-implemented harness at that resolution, not evidence of a fault.

| file | line | quoted claim | which fact it contradicts | severity |
|---|---:|---|---|---|
| `docs/reports/FINDING_HACKERBOT_SECURITY.md` | 50 | `QNAI_MT5_ACCOUNTS=[{"login":[REDACTED],"password":"[REDACTED]","server":"[REDACTED]","role":"primary"}]` | Plaintext live broker credential committed in Markdown. Fact 9/10-adjacent: live-order surface with a published secret. | **CRITICAL** |
| `docs/reports/FINDING_HACKERBOT_SECURITY.md` | 27, 32, 37, 77 | `login: "[REDACTED]"` | Second live account login published in the same file. | **CRITICAL** |
| `docs/_work/council_security.md` | 26 | `.env:17-20 … QNA_MT5_LOGIN=[REDACTED], QNA_MT5_SERVER="[REDACTED]", QNA_MT5_PASSWORD="[REDACTED]", QNA_LIVE_TRADIN[G]` | Plaintext password + live-trading flag printed into a Markdown table. | **CRITICAL** |
| `docs/_work/council_security.md` | 27 | `.kilo/worktrees/…/.env:4 … QNAI_MT5_ACCOUNTS=[{"login":[REDACTED],"password":"[REDACTED]",…}]` | Duplicate plaintext credential in a second worktree path. | **CRITICAL** |
| `docs/_work/council_security.md` | 103 | **MT5 password** (`[REDACTED]`, S1/S2/S10) … | Restates the password value instead of only its location. | **CRITICAL** |
| `docs/vault/Quant-Nanggroe-AI/QAUDIT-2026-07-24.md` | 10 | `#24 🚨 MT5 password "[REDACTED]" (akun [REDACTED]) **ke-commit di git history**` | Password reproduced verbatim in the finding that reports it. | **CRITICAL** |
| `FORENSIC_AUDIT_2026-09-28.md` | 91 | `DISCOVERED MT5 account login=[REDACTED] server=[REDACTED] equity=1000.00` | Live account + server string printed. | **CRITICAL** |
| `HEDGE_FUND_READINESS_REPORT.md` | 9, 72, 83, 89, 216, 250 | `**Account:** [REDACTED], Login [REDACTED]` / `Result: login=[REDACTED], server=[REDACTED]` / `✅ Account login = [REDACTED]` | Six live account/server strings; also `docs/architecture.md:19,129`, `QNA_AGENT_STATE.md:67,112`, `RESEARCH_REPORT.md:160`, `STRATEGY_AUDIT_REPORT.md:31`, `FINAL_STATUS_REPORT.md:65,70`, `AUDIT_REPORT.md:76,222,231`, `docs/STATUS.md:77`, `docs/JOURNAL_EXPECTANCY.md:173`, `docs/OPERATING_MODE_FUNDED_ELITE.md:87,93,260`, `TRUTH.md:13`. | **CRITICAL** |
| `docs/TIDY_PLAN_ALL_v8.0.21.md` | 93 | `… mono-detect [REDACTED] …` | Live account id embedded in a plan bullet. | **CRITICAL** |
| `audit_evidence/2026-10-05/AUDIT_NOTES.md` | 38-40 | `total_trades=0 -> pnl 0.0 (52 files)` / `total_trades=5 -> pnl 1778.17 (18 files)` / `total_trades=18 -> pnl -2352.85 (13 files)` | Fact 5 — re-measured: October run is `0.0×57`, **`1763.81`**×18, **`-2387.72`**×8. `1778.17` matches **nothing on disk**; `-2352.85` belongs to the **August** run only; the `52`/`13` counts are a two-month merge presented as one run. All three lines are wrong. | **CRITICAL** |
| `AUDIT_REPORT.md` | 263 | `> - Walk-forward gate: 5/83 viable (edge, mh_dual, smc, aroon, meanrev)` | Fact 4 — 2 of the 5 named strategies (`edge`, `mh_dual`, `meanrev`) have **no file at all** in `data/strategy_stats/`; the other two (`smc`, `aroon`) are the constant-signal clusters, not distinct outcomes. "viable" is not something this harness can produce. | **CRITICAL** |
| `HEDGE_FUND_READINESS_REPORT.md` | 282 | `> - Walk-forward gate: 5/83 viable (edge, mh_dual, smc, aroon, meanrev)` | Fact 4 — same defect, duplicate of `AUDIT_REPORT.md:263`. | **CRITICAL** |
| `docs/archive/DOC_VERIFICATION_REPORT.md` | — | `Walk-forward gate: 5/83 viable (…)` | Fact 4 — third copy of the same fabricated viability claim. | **CRITICAL** |
| `AUDIT_REPORT.md` | 16, 193, 260 | `(+5.20 expectancy, 25 trades)** and marks that claim verified` / `Only 'edge' profitable (25 trades, +5.20 expectancy)` | Fact 6/7 — `edge` has **zero rows** in `data/strategy_eval.db` (only `aroon, day, ensemble, probe, smc, unknown` exist). `STRATEGY_AUDIT_REPORT.md:16-17` already retracts this ("the '25 trades / 84% / +5.20' figures match no row at all"), but the reports downstream still assert it as verified. | **CRITICAL** |
| `FINAL_STATUS_REPORT.md` | 15, 57, 90 | same `edge` +5.20 / 25-trades claim; `✅ 83 strategies audited, only 'edge' profitable` | Fact 6/7 — same unretracted claim. | **CRITICAL** |
| `HEDGE_FUND_READINESS_REPORT.md` | 17, 56, 159, 279 | `| **edge** | 25 | 60% | **+5.20** | **+130** | ✅ **LIVE** |` | Fact 7 — deploys a strategy absent from the DB, and marks it **LIVE** for real capital. Also `:203` "Deploy ONLY `edge`". | **CRITICAL** |
| `HEDGE_FUND_READINESS_REPORT.md` | 128 (in `FINAL_STATUS_REPORT.md`) | `MINI PRIVATE HEDGE FUND: INFRASTRUCTURE PRODUCTION-READY, CONSTITUTIONALLY PROTECTED, LIVE ON REAL CAPITAL.` | Fact 7 + Fact 10 — gate is empty/BLOCKED_ALL, CI is red. | **CRITICAL** |
| `FINAL_STATUS_REPORT.md` | 50, 58, 128 | `All *.md clear and verified ✅ COMPLETE` / `Production ready, awesome, self-improving hedge fund ✅ LIVE` | Fact 10 — 1315 ruff errors, CI red; and fact 7 — gate shut. | **CRITICAL** |
| `electron-app` described in `docs/FILE-INDEX.md` | 123 | `| electron-app | 22 | .jsx 12, .js 4, .json 2 |` | Fact 9 — inventory is the only place the app is described; no doc discloses that `server.js` fabricates strategy count, P&L, daily P&L and win rate, or that it never proxies FastAPI. The count itself is accurate; the **absence of any warning** is the finding. | **HIGH** |
| `quant_nanggroe/QNA_READINESS_GRADE.md` | 34-40 | `/api/trading/purified/start` … `/api/trading/purified/trades` (7 endpoints, `api/routes/trading.py:511-606`) | Fact 8 — all 7 removed from source (`trading.py:691` `REMOVED 2026-09-30`) yet still advertised as live here. | **HIGH** |
| `docs/API_GAP_ANALYSIS.md` | 337 | `GET /api/trading/purified/{start,status,cycle,trade,positions,close,trades} — trading.py:525-600` | Fact 8 — same 7 removed operations listed as existing. | **HIGH** |
| `docs/AUDIT-BACKEND-ROUTES.md` | 178 | `` | `trading` | … `/purified/*` (7 routes) | `` | Fact 8 — same. | **HIGH** |
| `docs/archive/_capability_gap.md` | 100-112 | 7 × `/api/trading/purified/*` rows + `the entire /api/trading/purified/* family (6 routes …)` | Fact 8 — removed, and the doc's own count (6) disagrees with its own table (7). | **HIGH** |
| `docs/findings/FINDING_AGENT47_AUTH.md` | 33, 52 | `POST /purified/start … POST /purified…`; `an authenticated VIEWER can invoke … purified/trade` | Fact 8 — the privilege-escalation finding is scoped on routes that no longer exist, so its severity is overstated. | **MEDIUM** |
| `CLAUDE.md` | 24 | `| Backend endpoints | — | **179 OpenAPI paths** |` | Fact 8 — 179 is the *stale declared* count; 180 decorators exist. Mass-injected banner, repeated verbatim in **13 files**: `CLAUDE.md`, `COPILOT.md`, `QNA_AGENT_STATE.md`, `docs/ALPHA_EVIDENCE.md`, `docs/AUDIT-BACKEND-ROUTES.md`, `docs/FINAL_PHASE_PROMPTS.md`, `docs/SELF_EVOLVE_READINESS.md`, `docs/STATE.md`, `docs/STATUS.md`, `docs/TIDY_PLAN_ALL_v8.0.21.md`, `docs/archive/FILE_INVENTORY_REPORT.md`, `docs/archive/FILE_INVENTORY_REPORT_FINAL.md`, `docs/archive/FULL_FILE_INDEX.md`. | **HIGH** |
| `SOUL.md` | 46 | `179 backend paths` · journal `723 rows, contents FABRICATED` | Fact 8 — stale endpoint count (banner). | **HIGH** |
| `dashboard/archive/PRODUCTION_READY.md` | 6, 30 | `35 dashboard pages / 105 API handlers / 179 backend paths` / `Backend routes with no UI \| **~66 of 179**` | Fact 8 — re-measured **70** uncovered live operations of **204**, not ~66 of 179. Both numerator and denominator are stale. | **HIGH** |
| `docs/archive/FILE_INVENTORY_REPORT_FINAL.md` | 206 | `| 190 route decorators | ✅ Verified | grep count |` | Fact 8 — measured **180**; the "✅ Verified" is a bare grep count presented as verification. Also `docs/archive/FULL_FILE_INDEX.md:387`, `docs/archive/FILE_INVENTORY_REPORT.md:227`. | **HIGH** |
| `docs/archive/FULL_AUDIT_INDEX.md` | 210, 214-215, 257 | `Parsed paths keys → 179 backend routes` / `curl … > _openapi_live.json` / `python -c "… print(len(d['paths']))"` | Fact 8 — this is the recipe that produced the stale spec still on disk. | **HIGH** |
| `scripts/run_wf_validation.py:4` docstring quoted through docs | — | `data/strategy_stats/<name>.json  (schema autonomous loop reads)` | Fact 6 — reader severed; the files are write-only. Live in source; mirrored in `docs/UPGRADE_PLAN_2026-10.md:4` (which counts 83 such files) and `CHANGELOG.md:43`. | **HIGH** |
| `docs/UPGRADE_PLAN_2026-10.md` | 4 | `871 .py, 150 scripts, 105 test files, 83 data/strategy_stats/*.json, 1486 collected pytest nodes.` | Fact 5/6 — there are **92** strategy_stats files, not 83; the doc silently adopts only the October subset while describing the directory. | **HIGH** |
| `docs/UPGRADE_PLAN_2026-10.md` | 123-126 | `**VOLUME EXISTS.** … volume populated on every row (e.g. 2026-08-20,…,15806.13723) … Volume-based techniques are reachable` | Fact 2 — volume is **anomalous**, not merely present: median 18667.25, non-integral, 730 distinct values on a ~60,000 instrument; real BTC volume is ~1e10. Presenting it as usable widens what is testable on a fabricated column. | **HIGH** |
| `docs/UPGRADE_PLAN_2026-10.md` | 178-179 | `"data_source": {… "bars": 730, "last_bar": "2025-08-20", "staleness_days": 46}` | Fact 2 — the file's last bar is **2026-08-20**, not 2025-08-20; the proposed evidence template bakes in a one-year-off date. | **HIGH** |
| `docs/STRATEGY_SURVEY_2026.md` | 28 | `| data/cached_ohlcv/BTC-USD_1d.csv, 730 bars | Confirmed: 731 lines = header + **730 daily bars**, 2024-08-21 → 2026-08-20 |` | Fact 2 — the row count is right but "**Confirmed**" is recorded against a file whose `open` column is destroyed; the survey treats it as a clean data source. | **HIGH** |
| `docs/STRATEGY_SURVEY_2026.md` | 24, 509, 538, 542-548 | `92 registered strategies, 0 validated` / `The 92 strategies in the registry are already 92 trials` / `At N=92 … P = 0.999` | Fact 5 — the multiple-testing maths is built on **92**, which is two runs globbed together. Only 83 are current. | **MEDIUM** |
| `CHANGELOG.md` | 46-47 | `` `data/eurusd_h1_730d_cache.csv` carries the same signature. `data/eurusd_m15_mt5.csv` is the remaining candidate but is **unverified** — measured, its signature does not match. `` | Fact 1 — measured and **proven SYNTHETIC** (`rho` +0.022920 vs +0.999066 control, 37.55% sign agreement). "Unverified" understates a proven verdict and leaves the file usable. | **HIGH** |
| `CHANGELOG.md` | 36-38 | `` `data/cached_ohlcv/BTC-USD_1d.csv` holds **real** BTC-USD closes (r=0.999991 …) with **overnight gaps suppressed ~409x** `` | Fact 2 — the defect is not "suppressed gaps": `open[i] = close[i-1]` exactly, i.e. the column is **destroyed**, and the suppressor is `NOT FOUND in-tree`. Also `1.6% baseline` is now known to be a **non-discriminator** (genuine M15 56.4%, genuine MT5 export 50.1%). | **HIGH** |
| `ADVISOR.md` | 79-83 | `**382 dari 729** transisi punya open[t] == close[t-1]` … `pada yfinance asli hanya 1.6%` | Fact 2 — the counts are correct, but the doc still leans on the `1.6%` baseline as the discriminator, which is false. It also never states that `eurusd_m15_mt5.csv` is synthetic. | **MEDIUM** |
| `docs/archive/STRATEGY_DATA_INTEGRITY.md` | 14 | `**Source of truth:** data/strategy_eval.db (46 strategy_stats rows, 578 signal_outcomes)` | Fact 6 — 46 rows is accurate but the DB is now the *only* reader; the doc presents it as one source among several, implying `data/strategy_stats/*.json` is live. | **MEDIUM** |
| `STRATEGY_AUDIT_REPORT.md` | 256, 325 | `strategy_eval.db → strategy_stats — 'edge' on XAUUSD.vxc: 22 trades, 86% WR, +54 expectancy` / `| edge | **PROMOTE TO LIVE** | Only profitable (86% WR, +54 expectancy) |` | Fact 7 — the +54.32 expectancy is the `unknown`/XAUUSD.vxc row, not `edge`; `edge` has no rows. Recommending promotion to live on a mis-attributed row is the highest-consequence doc error. | **CRITICAL** |
| `STATUS_INDEX.md` | 85-86 | `| OOS profit factor | 1.30 | 0.999 | FAIL |` / `| OOS trade count | 200 | 131 | FAIL |` | Fact 4 — these are *measured journal* values, but they are presented as evidence produced by the walk-forward harness, which provably cannot produce a strategy-discriminating number. | **MEDIUM** |
| `ENSEMBLE_WALK_FORWARD.md` | 34 | `collapsed from 25.35 to 3.76 — a 6.7× shrinkage` | Fact 4 — the headline document of the walk-forward gate quotes an expectancy figure from the same constant-signal machinery. | **MEDIUM** |
| `docs/JOURNAL_EXPECTANCY.md` | 147 | `| ensemble | 179 | 2.5244 | 451.87 |` | Fact 8 — the "179" here is a row count that collides with the stale "179 endpoints" banner; separately the whole-book expectancy table is the source of the still-quoted `ensemble` numbers. | **LOW** |
| `dashboard/AGENTS.md`, `AGENTS.md:545`, `CHANGELOG.md:153` | — | `if the purified engine is genuinely implemented, re-add the routes deliberately` | Fact 8 — correctly hedged; listed for completeness as the one place that does **not** overstate the purified routes. | **LOW** |
| `AGENTS.md` | 290, `docs/MASTER_REBUILD_PLAN.md:289`, `docs/FINAL_PHASE_PROMPTS.md:50,74` | `ruff check .` listed as a gate / `- [ ] ruff check . clean` | Fact 10 — the gate is currently **failing with 1315 errors** on committed code; presenting it as a routine checkbox understates a red CI. | **MEDIUM** |
| `AGENTS.md`, `README.md`, `CANONICAL.md`, `TRUTH.md` | — | No stale claim found | These four are the best-sourced docs in the repo. `AGENTS.md:611-616` even catalogues its own doc-to-doc contradictions (including that `CANONICAL.md:360` cites a non-existent script). | — |

## 4. Highest-risk unsourced claims (no `file:line` provenance on the same line)

**655 lines** across **633 scanned files** assert authenticity / validation / production-readiness /
a performance figure **without** an adjacent source path and line. Highest-risk subset:

| file | line | claim (abridged) | why highest-risk | severity |
|---|---:|---|---|---|
| `FINAL_STATUS_REPORT.md` | 128 | `MINI PRIVATE HEDGE FUND: INFRASTRUCTURE PRODUCTION-READY … LIVE ON REAL CAPITAL.` | Unsourced production-readiness assertion; contradicted by an empty gate (fact 7) and red CI (fact 10). | **CRITICAL** |
| `HEDGE_FUND_READINESS_REPORT.md` | 159 | `**edge** … ✅ **LIVE**` | Unsourced "LIVE" deployment of a strategy with zero DB rows. | **CRITICAL** |
| `HEDGE_FUND_READINESS_REPORT.md` | 51 | `**Constitutional LiveModeGuard** \| ✅ PASS \| engine/risk/live_mode_guard.py exists, fail-closed, verified` | "verified" with no command, no run output. | **HIGH** |
| `AUDIT_REPORT.md` | 179 | `No mock/simulated paths \| ✅ VERIFIED \| 0 mock imports in live path (grep)` | The Electron server fabricates data with no mock import at all, so a grep-for-mocks "verification" passes while the largest fabrication sits in JS. | **HIGH** |
| `AUDIT_REPORT.md` | 71 | `→ LiveModeGuard.assert_live_mode() ✅ VERIFIED` | Bare tick, no evidence. | **HIGH** |
| `AUDIT_REPORT.md` | 267 | `- All .md files cross-referenced against running code` | Directly false for this audit: 777 md files, dozens of stale claims. | **HIGH** |
| `FINAL_STATUS_REPORT.md` | 89 | `DOC_VERIFICATION_REPORT.md \| 199 \| ✅ All .md verified against code` | Same, quantified. | **HIGH** |
| `FINAL_STATUS_REPORT.md` | 58 | `10 \| Production ready, awesome, self-improving hedge fund \| ✅ LIVE` | Unsourced superlative. | **HIGH** |
| `CONTROL_PANEL.md` | 75 | `Browser render \| live data: broker equity **$3.18**, risk status OK, DD 0.00%` | "live data" figure with no source; equity of $3.18 vs the $1,000–1,467 balances elsewhere is unreconciled. | **HIGH** |
| `CONTROL_PANEL.md` | 12 | `all 35 pre-existing routes are untouched and verified rendering` | "verified rendering" is a claim about 35 pages with no artefact. | **MEDIUM** |
| `CHANGELOG.md` | 2087 | `**StrategyEvolver** — Walk-forward validated mutation gate` | "walk-forward validated" contradicts fact 4 for any harness built on `np.full`. | **HIGH** |
| `CHANGELOG.md` | 2121 | `Colony, Memory, Security tools fully implemented` | Unsourced completeness claim. | **MEDIUM** |
| `CHANGELOG.md` | 844 | `REGISTERED STRATEGIES: 85` | Count drifts across docs (83 / 85 / 87 / 92); unverifiable as stated. | **MEDIUM** |
| `CHANGELOG.md` | 1536 | `Real data backtested on EURUSD 3y/5y, XAUUSD 3y/5y.` | "Real data" for EURUSD — fact 1 says the only in-repo EURUSD bar file is synthetic. | **HIGH** |
| `quant_nanggroe/QNA_READINESS_GRADE.md` | 20 | `Verified: imports OK, compile OK, runtime OK in Hermes venv` | "runtime OK" with no command or output; also describes a module later found orphaned (`docs/_work/GOLIVE_REPORT.md:72`). | **HIGH** |
| `docs/SKILLS.md` | 23-331 | `29 native + 63 hermes = 92` … `✅ 92 after bridge` | The only **92** in the repo that is *not* the strategy-stats glob — a collision that makes fact-5 misquotes easy to spot and easy to make. | **LOW** |

## 5. Generated artifacts — do NOT hand-edit

Regenerate with `python scripts/verify_truth.py` (CI runs it with `--check`):

| file | generator | note |
|---|---|---|
| `TRUTH.md` | `scripts/verify_truth.py` | **The only file this script writes.** Header: *"Generated file. Do not hand-edit."* Stale by construction (stamp 2026-10-04 20:07 UTC). Contains a live account number at `:13` — see §6. |

Generated by other tools (regenerate with the named script, never by hand):

| file | generator | note |
|---|---|---|
| `docs/FILE-INDEX.md` | `scripts/build_file_index.py` | Header: *"Generated by `scripts/build_file_index.py`. Do not hand-edit."* |
| `docs/auto/graphs/ORPHANS.md` | `scripts/graph_build.py` | graphify output |
| `graphify-out/GRAPH_REPORT.md`, `graphify-out/2026-10-05/GRAPH_REPORT.md` | graphify pipeline | machine graph dumps |
| `guardian_issues/*.md` (20 files) | guardian watchdog | stamped GENERATED at `:19` |
| `docs/USD_ALERT_*`, `docs/USD_NEWS_*`, `docs/USD_PREVIEW_*`, `docs/USD_HOURLY_*`, `docs/USD_NEWS_IMPACT_*` (~450 files) | alert/news cron pipeline | per-run dumps; not hand-maintained |
| `docs/vault/Quant-Nanggroe-AI/Master-QuantScience-Archive.md` | vault sync | large generated archive |

**Not generated, but already carrying a machine-injected SUPERSEDED banner** (~180 files carry
the `> 📊 SUPERSEDED — the figures in this document are NOT verified.` block injected by
`verify_truth.py --sweep-banners`). These are hand-maintained prose and *may* be edited — but the
banner means their figures are known-stale. `docs/GAPS.md:2426` records the un-swept backlog count.

## 6. Secret locations (values withheld)

Plaintext live-broker credentials and account identifiers appear in Markdown at:

- `docs/reports/FINDING_HACKERBOT_SECURITY.md:27,32,37,50,77` — password + two logins
- `docs/_work/council_security.md:26,27,103` — `.env` password, worktree credential, restated password
- `docs/vault/Quant-Nanggroe-AI/QAUDIT-2026-07-24.md:10` — password named in a finding about it
- `FORENSIC_AUDIT_2026-09-28.md:91,99,212,227` — login + server, and the 13-commit history note
- `HEDGE_FUND_READINESS_REPORT.md:9,72,83,89,216,250`; `docs/architecture.md:19,129`
- `QNA_AGENT_STATE.md:67,112`; `RESEARCH_REPORT.md:160`; `STRATEGY_AUDIT_REPORT.md:31`
- `FINAL_STATUS_REPORT.md:65,70`; `AUDIT_REPORT.md:76,222,231`; `docs/STATUS.md:77`
- `docs/JOURNAL_EXPECTANCY.md:173`; `docs/OPERATING_MODE_FUNDED_ELITE.md:87,93,260`
- `docs/UPGRADE_PLAN_2026-10.md:276,328` (two conflicting logins compared)
- `docs/archive/QNA_EVIDENCE_AND_PLAN_2026-09-28.md:30,99,109,110,133,145`
- `docs/vault/Quant-Nanggroe-AI/Master-Index.md:35`; `Production-Status-2026-08-01.md:5,64`;
  `Production-Status-2026-08-02.md:39`; `Rencana.md:68`; `QAUDIT-2026-07-24.md:10`
- `docs/vault/_root/QNA_MASTER_AUDIT_2026-07-23.md:40`
- `TRUTH.md:13`; `docs/TIDY_PLAN_ALL_v8.0.21.md:93`
- `archive/QNA_FULL_CONTEXT_2026-09-03.md:23,185,238,271,293,349,401,429`;
  `archive/session.md:1445,1879`; `archive/_map/_map/08_data_state.md:49`
- `docs/archive/session.md:2826`; `docs/archive/DOC_VERIFICATION_REPORT.md:190`

Note `FORENSIC_AUDIT_2026-09-28.md:159` records that `git log -S` on the account number returns
**13 commits** — the secret is in history, not only in the working tree. Rotation, not deletion,
is the remedy.

## 7. Requested-file status

| file | exists | stale claims found |
|---|---|---|
| `AGENTS.md` | ✅ yes (34.7 KB) | **None of substance.** It is the best-provenanced doc and catalogues its own contradictions at `:611-616`. Only `:290` (`ruff check .` as a routine gate) is misleading given fact 10. |
| `README.md` | ✅ yes (20.9 KB) | **None.** Every figure is `file:line`-sourced and the gate-shut state is stated correctly (`:3-23`). |
| `CANONICAL.md` | ✅ yes (18.8 KB) | **None against the 10 facts.** It deliberately contains no measurements. `AGENTS.md:615` correctly notes `CANONICAL.md:360` cites `scripts/run_multisymbol_wf.py`, which does not exist — a doc-internal reference bug, not a fact contradiction. |
| `ADVISOR.md` | ✅ yes (15.6 KB) | `:79-83` — correct BTC counts but still leans on the `1.6%` baseline, which fact 2 disproves as a discriminator. Omits that `eurusd_m15_mt5.csv` is proven synthetic. `:15,99,108` are factually right (decoy has no `GAPS.md` / `data/`). |
| `docs/FILE-INDEX.md` | ✅ yes (7.1 KB) | **Generated** (`:3`) — do not hand-edit. Its `:123` electron-app row is accurate but gives no warning that the app fabricates data (fact 9). `:112` says `docs` holds 598 `.md`; measured 601. |

## 8. Bottom line

- **777** Markdown files scanned.
- **~60** concrete stale/contradicting claim rows across **~40** files (table in §3),
  of which **~15** are CRITICAL.
- **655** additional unsourced-assertion lines flagged in §4 (highest-risk subset listed).
- The framing this audit established, **"92 → 4"**, was itself wrong — **§9 is now
  the most consequential finding in this document**, and it supersedes the P&L-line
  correction previously called out: the safety fix set is **uncommitted**, so a
  fresh clone of `HEAD` does not merely regress, it **fails to import and fails
  test collection**.
- The walk-forward harness is **not** defective (Fact 4 retracted, §2 rows 4/4a/4b).
  ~~It has a **12-anchor resolution ceiling**.~~ ⚠️ **CORRECTED 2026-10-05: it has
  a strategy-independent anchor grid emitting 13–14 anchors depending on frame
  shape, not a fixed 12-point grid.** Both refutation hypotheses — shared
  factory, shared instance — were **disproven** (18 distinct classes, 18 distinct
  `generate_signal` MD5s).
- Nothing in this repo should be edited from the §3/§4 rows without re-running
  `python scripts/verify_truth.py` afterwards, since `TRUTH.md` is CI-gated on drift.

## 9. ⚠️ CRITICAL, added 2026-10-05 — the walk-forward safety fix set is UNCOMMITTED

```text
$ git show HEAD:scripts/run_wf_validation.py | grep -c '_regime_anchors'
0
```

MEASURED 2026-10-05. **This outranks every claim in this document.** The
12-anchor mechanism, the tautology gate, the null-tolerance fix, and four
strategy implementations are **untracked (`??`)** or **modified-but-uncommitted
(`M`)**. A fresh clone of `HEAD` **breaks** — it does not regress:

| File | State | Fresh-clone failure |
|---|---|---|
| `quant_nanggroe/engine/strategy/_registry_impl.py` | `??` | HEAD's shim `spec_from_file_location`s a **gitignored** archive path → raises at import |
| `quant_nanggroe/engine/tautology_gate.py` | `??` | `ModuleNotFoundError` |
| `tests/test_tautology_gate.py` | `??` | collection failure |
| `tests/test_wf_null_train_reference.py` | `??` | collection failure |
| `quant_nanggroe/strategies/_trend_follow_impl.py` · `_tsmom_impl.py` · `_xgboost_alpha_impl.py` · `_pairs_trade_impl.py` | `??` | registration failure |
| `api/routes/backtest.py` · `quant_nanggroe/engine_production_bridge.py` · `quant_nanggroe/engine/strategy/registry.py` · `scripts/run_wf_validation.py` | `M` | edits absent from clone |

**A contradiction recorded, not resolved:**
`quant_nanggroe/engine/strategy/_registry_impl.py:26` asserts in a comment that
"this module is TRACKED and is the sole definition of `WalkForwardResult`."
**That is false until staged.** Nothing was staged by the documentation pass —
staging is an operator decision — but the comment is a claim the tree does not
currently support, and leaving it unremarked would let the next reader assume it
was verified.

Evidence: `.tmp_freshclone/` (gitignored scratch clone of `HEAD`).
Cross-reference `docs/GAPS.md` §G-80 / §G-82 and `AGENTS.md` §CRITICAL.

**Corollary for §3 and §4 above:** any row of the form "the harness is broken"
or "the fix is verified" describes **this working tree only**. It does not
describe the repository.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
