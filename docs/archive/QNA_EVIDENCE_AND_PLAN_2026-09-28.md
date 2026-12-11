> **ARCHIVED QNA_EVIDENCE_AND_PLAN_2026-09-28.md — do not act on this file at the repo root.**
>
> Dated plan. Superseded by docs/PLAN_F0-F11.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `QNA_EVIDENCE_AND_PLAN_2026-09-28.md`.

---

# QNA — EVIDENCE PACK + PRIORITISED RECOVERY PLAN
**Date:** 2026-09-28 · **HEAD:** `a283013b` · **Mode:** direct (delegation 20/20 dead)

Evidence for every claim: `scripts/evidence_q1_q2_q3.py`, `scripts/forensic_layer0.py`,
`scripts/forensic_layer5_security.py`, `scripts/forensic_phantom_imports.py`,
`scripts/verify_risk_constants.py`. All static or read-only; none import the package
(importing binds a live MT5 account).

---

## ⚠️ STALE INPUT CORRECTION FIRST

The pasted ChatGPT/Claude briefs describe **CANONICAL.md v7.0.0 dated 2026-08-20**. That
is five weeks stale. Measured today:

| Claim in the brief | Measured reality |
|---|---|
| 83 strategies | **141** `@StrategyRegistry` registrations |
| 156 trades | **723** rows (contents fabricated — see `P4_JOURNAL_VERDICT.md`) |
| account [REDACTED], $1,122.05 | **MT5 is on [REDACTED] "QNA2", $1,000.00** |
| daily loss 1% | constitution now **2%** (your decision today) |
| 47 API routes | 47 registered, **179** handler paths |
| 342 passing tests | **106 passing** in `quant_nanggroe/tests` (the 342 figure is not reproducible) |

Those briefs also recommend "add another strategy" and treat the WF-gate prefix bug as
P0. The prefix bug is real but **moot**: the permission gate built earlier today
denies every strategy regardless of provider name, so no strategy — negative Sharpe or
otherwise — can reach execution. That is a stronger control than the prefix fix.

---

## Q1 — "we lost so many scorers". **Nothing was lost. Two were renamed.**

19 scorer files exist and are wired. `quant_nanggroe/core/scoring/*` holds the real
implementations; `quant_nanggroe/engine/*_scorer.py` are 217–422 B re-export shims.

| You named | Reality | Importers |
|---|---|---:|
| `volatility_scorer` | PRESENT `core/scoring/volatility_scorer.py` (1171 B) | 5 |
| `positioning_scorer` | PRESENT `core/scoring/positioning_scorer.py` (8901 B) | 6 |
| `economic_scorer` | PRESENT `core/scoring/economic_scorer.py` (5610 B) | 5 |
| `technical_scorer` | PRESENT `core/scoring/technical_scorer.py` (1546 B) | 5 |
| `sentiment_scorer` | PRESENT `core/scoring/sentiment_scorer.py` (2531 B) | 5 |
| `macro_scorer` | PRESENT `core/scoring/macro_scorer.py` (1921 B) | 5 |
| **`geopolitical_scorer`** | **RENAMED → `geo_scorer.py`** (1392 B) | 5 |
| **`_verify_scoring`** | **MOVED → `scripts/verify_scoring.py`** | 2 |

Also present and wired: `bond_scorer`, `crypto_scorer`, `confluence_scorer`,
`news_scorer`.

Runtime consumption is real, not decorative: **30** `Scorer(` instantiations,
**72** score computations, **47** `from …scorer import`. Wiring runs through
`core/pipeline.py` and `core/scoring/__init__.py`.

**UNVERIFIED:** whether `core/pipeline.py` is reachable from the live path
(`qna.py → scheduler → engine/agentic/autonomous.py`). Given the lesson from today —
*presence is not wiring* — this needs an importer/reachability check before calling
the scorers "live". Not yet done.

---

## Q2 — Three strategy directories. **Two are unregistered duplicates.**

| Directory | `.py` | strategy modules | `@StrategyRegistry` |
|---|---:|---:|---:|
| `quant_nanggroe/strategies` | 5 | 4 (`pairs_trade`, `trend_follow`, `tsmom`, `xgboost_alpha`) | **0** |
| **`quant_nanggroe/engine/strategies`** | **150** | **147** | **141** ← authoritative |
| `quant_nanggroe/engine/strategy` | 7 | 5 (`base_strategy`, `crypto_specific`, `mean_reversion`, `pairs_trading`, `registry`) | **0** |

**Two registries exist**: `engine/strategies/registry.py` (the live one, 141 regs) and
`engine/strategy/registry.py` (unregistered). Three filenames are duplicated across the
two engine dirs: `crypto_specific`, `mean_reversion`, `registry`.

So the consolidation you asked for is real but small: **3 duplicate files + 9
unregistered modules**, not a wholesale merge. Recommended direction (needs a decision,
not just a merge): make `engine/strategies` the single registry; either delete
`engine/strategy/registry.py` or turn it into a compatibility shim; and decide whether
the 4 `strategies/` modules and 4 `engine/strategy/` modules earn registration or
archival. **Do not delete before importer counts** — I have not run them per-module yet.

---

## Q3 — Accounts. **Your account is not the one MT5 has open.**

Read-only query of the live terminal, right now:

```
terminal : C:\Program Files\MetaTrader 5
login    : [REDACTED]          <-- NOT [REDACTED]
server   : [REDACTED]
name     : QNA2
balance  : 1000.00   equity: 1000.00   margin_free: 1000.00
```

Three different account identities are in play across the system:

| Source | Login | Note |
|---|---|---|
| **MT5 terminal (reality)** | **[REDACTED]** "QNA2" | what execution would use |
| `.env` `QNA_MT5_LOGIN` | [REDACTED] | **stale** |
| your report of the Exness bug | 999 | the bug you saw, already fixed |

**The features you asked for already exist and are better than you specified:**

1. **Attach-to-active-session-first** — `connectors/mt5_broker.py:50-62` initialises
   the terminal with *no credentials*, reads `account_info()`, adopts the live account,
   and **returns early**. Credential login (lines 71-95) is only a fallback, reached
   when the terminal is not authenticated. The comment at lines 44-49 names your exact
   bug: *"Prevents QNA from switching/logging-into the wrong account (e.g. Exness #999
   or the stale config server name)"*. This was built in a prior session; do not
   rebuild it.
2. **Broker suffix auto-detect** — `mt5_broker.py:99+` (`GATE-2`) snapshots **every**
   symbol the terminal reports via `symbols_get()` and resolves internal names against
   that real list. Handles `.vx`, `.vxc`, `.m`, `.r`, and bare symbols with no
   hardcoding. **This is strictly better than a per-broker suffix table** — there is
   nothing to build.

**Real defect found:** `mt5.accounts_get()` **does not exist** in this MT5 Python API
(`AttributeError` on live call). Any multi-account enumeration design built on it would
fail. Multi-account must come from the terminal's own account list, separate terminals
under different `terminal_path` values, or `config/mt5_accounts.yaml`.

**Also:** `.env` has `QNA_LIVE_TRADING=1` with a **stale login ([REDACTED])**. If the
terminal is ever unauthenticated, the fallback would attempt to log into an account
that is not the one you have open. That is the one path that can still reproduce your
"wrong account" complaint.

---

## PRIORITISED PLAN

### P0 — money safety (BLOCKED on you, see risk gate)
| # | Item | Why |
|---|---|---|
| 0.1 | **Confirm which account is real: [REDACTED] "QNA2" or [REDACTED]** | Everything downstream depends on it |
| 0.2 | `agents/state.py` tripwire — 6/12 assertions fail, **49 modules unimportable** | root: `3ed08cb0` doubled daily 1→2 without governance; 53 commits since, undetected |
| 0.3 | Weekly/drawdown/trades: constitution `3/10/5` vs untracked override `10/15/10` | live divergence, weekly kill trips at −8% not −2.4% |
| 0.4 | `.env` stale login + `QNA_LIVE_TRADING=1` | only remaining path to the wrong-account bug |

### P1 — verify before building (evidence gaps, no code)
| # | Item | Method |
|---|---|---|
| 1.1 | Is `core/pipeline.py` reachable from the live path? | reachability from `qna.py`; if not, the 19 scorers are dark code |
| 1.2 | Importer counts for the 9 unregistered strategy modules | decides merge vs archive |
| 1.3 | Which of 4 MT5 accounts exist / ever transacted | terminal account list + journal attribution |
| 1.4 | Reconcile 47 registered routes vs 179 handler paths | method census currently incomplete |

### P2 — what you asked for that is NOT built
| # | Item | Note |
|---|---|---|
| 2.1 | System tray (online/running/offline/error, open dashboard, log, exit) | not found; needs a Windows tray + launcher `.bat` |
| 2.2 | Dashboard export (date/time-range trades, history, stats → xlsx/pdf/md/docx) | not found |
| 2.3 | Trailing SL / breakeven / ATR-based SL / structure-capped SL | needs audit of what exists in `HARD_STOP_ATR_MULTIPLIER` etc. first |
| 2.4 | Day-trading / scalping / swing modes | needs a definition before code |
| 2.5 | Per-symbol long/short committee view | journal has attribution; the *view* is missing |
| 2.6 | Strategy signal → entry/TP/SL recorded per trade | journal has strategy attribution; TP/SL provenance needs a check |
| 2.7 | Lot-size floor vs capital (0.01 lot on $1000) | `MAX_POSITION_SIZE_PCT=0.10` exists; the min-lot interaction needs measuring |

### P3 — hygiene
Dot-dirs `.agents .circleci .github .hermes .mimocode .opencode .qoder .zcode
.coderabbit.yaml`; stray root scripts (`check_manager.py`, `check_manager2.py`,
`clean_locks.py`, `test_live_gate.py`, `check_git.py`, `test_lock.py`,
`test_singleton.py`); `dashboard/next.config.mjs` **and** `next.config.ts` (duplicate);
`docs/.hermes-tmp.obM497`. **Not deleted** — each needs an importer/consumer check first,
and `.github`/`.gitlab-ci.yml` are probably load-bearing.

### Explicitly NOT doing
- **No new strategies.** 141 registered, 0 validated. The brief's "add strategies" advice
  is the wrong move; the permission gate correctly admits none.
- **Not switching the dashboard to Reflex.** The existing Next.js app is 35 pages,
  builds clean, 106 tests green, and `/control` exists. A framework rewrite would
  destroy working, tested wiring to chase a preference. Recommend keeping Next.js.
- **Not deleting anything** without dependency verification first.

## Reflection vs the pasted brief
The brief's instinct — REDUCE → VERIFY → CONSOLIDATE → PROVE — is right, and the
platform is further along than it believes. But its P0 list is stale. The actual P0 is
not "negative-Sharpe strategies are voting": the permission gate already prevents that
entirely. The actual P0 is that **49 modules including the whole agent/council layer
cannot import**, and that has been true for ~45 hours across 53 commits because nobody
ran an import sweep. That is now `scripts/forensic_layer0.py`, and it belongs in CI.

> **⚠️ 2026-09-29 — the figures on this line are VOID.** The journal was
> later found fabricated (364 rows have `pnl`=0.0, incl. rows labelled *loss*
> at `exit_price`=0.0). Recorded here as a point-in-time observation only.
> See `P4_JOURNAL_VERDICT.md`.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
