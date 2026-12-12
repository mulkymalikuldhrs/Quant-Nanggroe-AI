ARCHIVED 2026-11-24 — superseded by docs/AUTHORITY.md

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# Markdown Documentation Manifest — every `.md` in the repo

**Originally verified 2026-09-28; corrected 2026-10-05.** This manifest
categorises the `.md` files so you know what to trust, and records what was
actually verified. The 2026-10-05 pass is a **correction** pass: claims that were
false were struck visibly, not silently overwritten. See §Corrections 2026-10-05
below, and the retracted rows in §Categories.

## The headline

**Five live documents carried a fabricated claim that has now been retracted in
all five.** `DOC_VERIFICATION_REPORT.md` and `FINAL_STATUS_REPORT.md` even marked
it "✅ VERIFIED". Details in §Verified corrections below.

## Corrections 2026-10-05 (MEASURED)

### 1. The walk-forward harness is NOT defective — it has a resolution limit

**RETRACTED** (previously asserted in `docs/GAPS.md` §G-63 and its summary line):
"the harness is defective because 92 strategies reduce to 4 distinct
`(total_pnl, total_trades)` pairs."

Measured 2026-10-05: `_regime_anchors` emits **a fixed grid derived from
`len(df)` only — no strategy input** — `scripts/run_wf_validation.py:378`. On a
730-bar frame it returns
`[252,295,338,381,424,467,510,553,596,639,682,725,729]`, **identical for every
strategy**.

> ⚠️ **CORRECTED 2026-10-05 — 13 anchors, not 12.** `REGIME_ANCHORS = 12` (`:123`)
> is a **step target**, not the emitted count; `:419-420` unions `{last_start}`
> unconditionally (⚠️ **CITATION CORRECTED 2026-10-05 — `:419-420`, not
> `:415-416`**; those lines are now the starve-guard `return []` and the
> step-target clamp, and `docs/GAPS.md` already cited the right ones).
> Verified by executing the function:
> ```
> 730-bar full-sample      -> 13
> 315-bar frame w/252 ctx  -> 13
> 315-bar no context       -> 14
> OOS fold (63 + 252 ctx)  -> 14
> ```
> ⚠️ **CORRECTED AGAIN 2026-10-05 — the OOS-fold figure above was itself
> wrong.** This block previously read
> ~~`730-bar → 13`, `OOS fold w/252 ctx → 13`, `315-bar no ctx → 14`~~. The OOS
> fold is a **63-bar frame carrying 252 bars of train context**, not a 315-bar
> frame, and emits **14**: `first = max(0, 252 - 252) = 0` over a 63-bar span,
> so the stepped walk (step 5) plus the `{last_start}` union yields 14 distinct
> indices. The **13** case is the in-sample leg (252 + 252). Re-executed, not
> inferred; matches `STATUS_INDEX.md` §5.6 and `docs/GAPS.md`.
>
> So the grid is **not even a constant** — 13 on the full-sample frame, 13–14 on
> fold frames — and reachable space is **2¹³ = 8192**, not 4096.
>
> ~~"one fixed 12-point grid" / "12-element decision vector" / "2¹² = 4096"~~ —
> STRUCK. `backtest()` still reduces each strategy to one binary decision per
> anchor, so `(sharpe,pnl,trades)` remains a pure function of that decision
> vector, and two strategies agreeing on the same ~13 decisions remain
> *mathematically indistinguishable*. **Ceiling, not a bug; adding anchors is not
> a fix.** The array was always right; only the label and the arithmetic were
> wrong.

Both refutation hypotheses were tested and **disproven**: not a shared factory,
not a shared instance — 18 distinct classes with 18 distinct `generate_signal`
MD5s.

Also corrected: **"3–4 distinct full-sample tuples" → 4 distinct `(pnl,trades)`
and 32 distinct `(sharpe,pnl,trades)` triples.** And **"the 57-strategy cluster"
→ 62 files at `(pnl 0.0, trades 0)`**, of which **57** carry a `full_sample`
fault entry and **53** have `evidence == "NONE"` — i.e. **unmeasured, not
measured-flat.** 9 files have no `evidence` field at all. Conflating "no trades"
with "measured and flat" is the specific error being retired here.

### 2. Zero lookahead IS verified — at all three call sites

**MEASURED 2026-10-05:** 13 / 13 / 14 windows at the full-sample, IS-fold and
OOS-fold call sites respectively; **every window exactly 252 bars**;
**0 strict-order violations.**

An intermediate claim of `0` windows was a **probe failure**, not a result — a
causality probe that observes zero windows must prove its expected anchors were
non-empty before `0` counts as a pass. An earlier `false 0` was also caused by an
exception inside the probe being swallowed as a neutral sentinel
(`docs/GAPS.md` §G-84). Do not reinstate a bare `0` without the control.

### 3. The launchers AGREE on `QNA_LIVE_TRADING`

**RETRACTED:** any claim that `launch.sh` and `launch.bat` disagree. Measured:
both write `QNA_LIVE_TRADING=0` (`launch.sh:46`, `launch.bat:42`), and
`launch.sh:117` documents that this is **deliberate** — the sh mirrors
`launch.bat`'s `:all` target so neither backgrounded trading loop silently.
The earlier claim pointed at `launch.sh:36` vs `launch.bat:30`, which are
unrelated lines.

### 4. CRITICAL — the safety fix set is uncommitted

`git show HEAD:scripts/run_wf_validation.py | grep -c '_regime_anchors'` → **0**.
The 12-anchor mechanism is itself uncommitted. A fresh clone of HEAD **breaks**
(import + test-collection failures), it does not merely regress. Full table and
the `_registry_impl.py:26` "this module is TRACKED" contradiction:
**`AGENTS.md` §CRITICAL**, and `docs/GAPS.md` §G-80 / §G-82. Nothing was staged
by the documentation pass.

## Categories

| Count | Category | Trust |
|---:|---|---|
| ~~239~~ | ~~`docs/_attic/` — **archive**~~ | **⚠️ RETRACTED 2026-10-05: `docs/_attic/` DOES NOT EXIST.** Measured: `ls -d docs/_attic` → no such file or directory. The `README_ARCHIVE.md` it cites does not exist either. The 239 figure is fabricated, not stale. |
| 109 | `archive/` — **archive** | **None.** Includes `archive/external_backup/` (third-party projects) and `archive/session.md`. |
| 495 | `docs/USD_*` — auto-generated market snapshots | Historical timestamped records. Not documentation; each is a point-in-time capture. |
| 19 | `docs/vault/` — ChatGPT/Notion exports | Imports, not authored docs. |
| 28 | `.agents/ .hermes/ .opencode/ .qoder/ .mimocode/ .zcode/ .commandcode/` | Agent tooling config and plans. |
| 24 | `.github/ docs/findings/ docs/reports/ docs/audit-artifacts/ docs/_work/` | PR/issue templates, past agent findings, draft council reports. |
| 38 | **Live root `*.md`** | Mixed — see §Verified corrections below. |
| 566 † | **`docs/*.md` at depth 1** | Mixed. Several are stale. **This directory is actively growing — see †.** |
| 10 | **Live subprojects** — `quant_nanggroe/`, `dashboard/`, `deploy/`, `references/` | Verify before use. |

**Excluded from the counts entirely:** `.git`, `.venv`, `node_modules`,
`__pycache__`, `.next`, `graphify-out`, `.tmp_*`.

> ⚠️ **These figures do NOT all reproduce, and I am not going to relabel a drift
> as a measurement.** Recorded honestly:
>
> | Figure | Published | Status |
> |---|---:|---|
> | repo-wide `.md` (excl. `.git`/`.venv`/`node_modules`) | 2408 | **STALE by my own later count (977).** A concurrent `.tmp_*` tree inflated it. Documented-unverified. |
> | `docs/USD_*` | 495 | **STALE → now 502.** A cron job writes new snapshots continuously. |
> | `docs/` depth-1 | ~~559~~ → **566** | Superseded within the hour by the same churn. |
> | root `*.md` | 38 | **Holds** (38). |
> | live-tree `.py` (`quant_nanggroe` + `tests` + `scripts` + `api`) | 1128 | **METHOD ERROR, not drift.** `api/` **does not exist** (`(root/'api').exists()` → `False`), so this never counted it. The correct figure is **1128** for those three dirs, and `scripts/verify_truth.py::count_python()` → **1079** (it applies its own exclusions). **1079 is the number to quote.** |
>
> **† `docs/` grows on its own.** MEASURED: 15 files modified in the last hour,
> 40 in 1–6h, 77 in 1–24h — a cron job emitting `docs/USD_*` market snapshots.
> `docs/USD_*` went 495 → 502 and depth-1 559 → 566 *within this session*, with
> `git status` showing **zero** untracked `.md` (`.gitignore:126 docs/*` swallows
> them). **Any `docs/` count is a timestamp, not a fact.** State the scope *and*
> the time, or quote none of it.
>
> None of these reconcile to the "871" in the title, and the discrepancy is itself
> the finding: the counts here were never pinned to a scope, which is the same
> error §The archive is a measurement hazard describes. Treat **871** as
> documented-unverified.

## ⚠️ The archive-count claim was the whole hazard, and the hazard was the claim

~~`docs/_attic/.audit-memory/` alone contains **502 `.py` files — 54% the size of
the live tree** (924 `.py`).~~ **RETRACTED 2026-10-05.** Both halves are false:
there is no `.audit-memory` directory anywhere in the tree (measured: a
recursive directory search for `.audit-memory` returns nothing), and `924` is
not the live `.py` count either. The authoritative figure is
`scripts/verify_truth.py::count_python()` → **1079** (it excludes `archive/`,
`docs/_attic/`, `node_modules` and the venv), and `TRUTH.md:31` publishes the
same 1079. The component sub-counts are `quant_nanggroe` **885** + `tests`
**113** + `scripts` **130** = **1128**, which the collector reduces by its own
exclusions.
>
> ⚠️ **My own first correction here was wrong and is itself struck.** I had
> written "16,160 `.py` repo-wide… of which 1,128 are the live tree proper
> (`quant_nanggroe/` + `tests/` + `scripts/` + `api/`)". Two errors: **`api/`
> does not exist** at the repo root — `(root/'api').exists()` → `False` — so the
> 1128 never included it; and the 16,160 was taken **with** `.tmp_*` included,
> which is why it does not reconcile. **Neither figure should be quoted.** Use
> `count_python()` → 1079.

**The lesson survives the retraction, and it is the reason the retraction is
here rather than a silent edit.** The original paragraph used a fabricated
directory to explain why auditors disagreed — "the auditors were not wrong, the
scope was never pinned." That explanation is seductive precisely because it
forgives everyone. A **retracted** explanation must be struck as loudly as a
retracted fact, or the next reader inherits a confident mechanism that was never
checked.

## The archive is a measurement hazard — restated against measured facts

`archive/` genuinely holds 98 `.md` including third-party projects
(`archive/external_backup/`) and a 1.5 MB `session.md`. A repo-wide `find`
without an exclude list counts all of it, which is enough to explain divergent
totals on its own — the *symptom* was real even though the `_attic` mechanism
invented to explain it was not. Exclude `.git`, `.venv`, `node_modules`,
`__pycache__`, `.next`, `graphify-out` and `.tmp_*`, then state the scope in
the same sentence as the number.


## Verified corrections made 2026-09-28

These five documents asserted that **`edge` is the only profitable strategy
(+5.20 expectancy, 25 trades)**:

| Document | Was | Now |
|---|---|---|
| `DOC_VERIFICATION_REPORT.md` | marked **✅ VERIFIED** | retraction banner added |
| `FINAL_STATUS_REPORT.md` | "only `edge` profitable", "Production ready" | retraction banner added |
| `HEDGE_FUND_READINESS_REPORT.md` | "Only `edge` profitable (+5.20)" | retraction banner added |
| `RESEARCH_REPORT.md` | "Only `edge` profitable (+5.20)" | retraction banner added |
| `AUDIT_REPORT.md` | "only 1 profitable" | retraction banner added |

**`edge` does not exist** — not in `qna_trade_journal.db`, not in
`data/strategy_eval.db`, not in any strategy module. The Sharpe 11.16 behind it
belonged to an `unknown` row on a malformed `XAUUSD.vxc` symbol.

The replacement numbers, computed directly from 723 journal trades, are in
`TRADING_CAPITAL_VERDICT.md` and `ENSEMBLE_WALK_FORWARD.md`. The short version:
**no strategy here has a validated edge.** `ensemble` is the only candidate and
it fails walk-forward with an out-of-sample PF of 0.999.

## Anomaly found

**`d/repositories/Quant-Nanggroe-AI-worktree/docs/USD_NEWS_2026-09-22.md`** — a
single file at a path that reproduces the repo's own absolute path *relative to
the repo root*. This is a path bug: some script wrote an absolute Windows path
after `cd`ing into the repo. It also means any tool globbing `**/USD_*` matches
the same document twice.

Not deleted — it is a market snapshot, and removing files is the owner's call.

## Also worth knowing

- **`session.md` is 1.5 MB** at the repo root (and a second copy exists at
  `archive/session.md`). It is a session log, not documentation, and it
  dominates any full-text search of the repo.
- **`STATUS_INDEX.md`** is the one document that should be read first. It was
  rewritten this session because the previous version claimed
  **"ALL SYSTEMS OPERATIONAL — 100/100 ALL-CLEAR"** and **"Security: CLEAN"**,
  both false at the time.
- **Kill-switch claims are time-sensitive.** `HEDGE_FUND_READINESS_REPORT.md`
  lists `kill_switch_active=false` as a ✅ HEALTHY indicator. That is not a health
  signal — as of 2026-09-28 07:25 it is `false` with reason `AUTO_EXPIRED`, and
  that is the reason to be *concerned*, not reassured. An armed system with no
  validated edge is the worst state, not the best.

## What is genuinely verified

| Document | Basis |
|---|---|
| `STATUS_INDEX.md` | measured live this session |
| `TRADING_CAPITAL_VERDICT.md` | 723-row SQL, all numbers computed |
| `ENSEMBLE_WALK_FORWARD.md` | 262-trade chronological walk-forward |
| `RISK_CONSTANTS_VERIFIED.md` | read from `constants.py` / `settings.py` |
| `STRATEGY_DATA_INTEGRITY.md` | queried both databases directly |
| `TRADE_ATTRIBUTION_FINDINGS.md`, `ATTRIBUTION_ROOT_CAUSE.md` | journal queries |
| `SYMBOL_SUFFIX_DEFECT.md` | 73 live MT5 symbols queried |
| `CONTROL_PANEL.md` | tsc 0, vitest 99/99, next build 0 |
| `_ui_inventory.md` | generated from the real route tree |
| `SOUL.md` | authoritative **only** for risk limits; otherwise stale |

### ⚠️ That table cites six files by bare name; all six live under `docs/archive/`

MEASURED 2026-10-05. `STRATEGY_DATA_INTEGRITY.md`, `TRADE_ATTRIBUTION_FINDINGS.md`,
`ATTRIBUTION_ROOT_CAUSE.md`, `SYMBOL_SUFFIX_DEFECT.md`, `_ui_inventory.md` and
`DOC_VERIFICATION_REPORT.md` are **all in `docs/archive/`**, **none at repo
root**. Verified by direct existence check. A reader who follows these as
written finds nothing, and an unresolvable path is the same defect that
`docs/agents/domain.md` has — it points at `CONTEXT.md`, `CONTEXT-MAP.md` and
`docs/adr/`, all three absent.

`CONTROL_PANEL.md`'s row cites `vitest 99/99`. That is long superseded — the
dashboard suite is now **420 across 43 files** with a known flake
(`STATUS_INDEX.md` §3 caveat (b)). Treat that row as historical. (This line
previously read `388 across 38 files`, also superseded, and struck here rather
than silently overwritten; `338/30` and `39/389` are struck at the same sites.)

**And a claim about reliability is itself unverified:** the last row asserts
`SOUL.md` is "authoritative **only** for risk limits". That is a policy
statement, not a measurement, and `AGENTS.md`'s Documentation Authority
explicitly says otherwise — it reads as authoritative and carries **no banner**
(MEASURED: zero matches), and diverging from `config/risk_config.json` is
"governance, not a bug fix" (`scripts/verify_risk_constants.py` reports it
OPEN). Keep that row only as the historical note it is.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
