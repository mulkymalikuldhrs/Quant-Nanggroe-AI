ARCHIVED 2026-11-24 — superseded by STATUS_INDEX.md

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# FORENSIC AUDIT — Layer 0 (Runtime Viability) + Layer 5 (Security)
**Date:** 2026-09-28 · **Mode:** direct execution (delegation dead, 20/20) · **HEAD:** `e8ff65ac`

## Method & provenance

Two runnable scripts, committed so the owner can re-run them:

- `scripts/forensic_layer0.py` — compile every `.py`, **import every module through the real package**, resolve entrypoints, enumerate router registration.
- `scripts/forensic_layer5_security.py` — secrets (values never printed), `.env` handling, dangerous execution primitives, SQL built by interpolation, auth surface.

**Deliberately not used:** `importlib.util.spec_from_file_location`. Loading a module
by path bypasses relative imports and produces plausible-but-wrong values. It is
exactly how I nearly "corrected" accurate risk documentation earlier today from a
broken measurement. All findings below come from real package imports or live HTTP.

`delegate_task` was attempted once as a liveness probe (`deleg_ae309336`) and failed:
387s, `Connection error`, zero tool calls. That is the **20th consecutive** failure.
Per the Mode C rule added to the council skill, execution went direct.

---

## L0.1 — Interpreter
Clean. `PYTHONPATH` scrubbed via `env -u`, project `.venv` used, pandas/numpy resolve
from the venv. No shadowing.

## L0.2 — Compile
**803 live `.py` files. 0 compile failures.** No SyntaxError anywhere.

## L0.3 — Import sweep ⚠️ **THE HEADLINE FINDING**

**738 imported · 64 FAILED.** Grouped by cause:

| Cause | Count | Meaning |
|---|---:|---|
| `AssertionError: CONSTANT MISMATCH` | **49** | an internal consistency tripwire is firing |
| `ImportError` | 9 | 1 intentional (REAL-ONLY), 8 real (circular imports) |
| `ModuleNotFoundError` | 6 | missing modules/dependencies |

### F-1 — CRITICAL: the agent layer cannot be imported at all

`quant_nanggroe/agents/state.py:86-110` runs a module-level assertion table
comparing `engine/risk/constants.py` against hardcoded expectations. **6 of 12 fail:**

```
CONSTANT                           ACTUAL   EXPECTED  VERDICT
MAX_DAILY_LOSS                    0.02      0.01      MISMATCH
MAX_WEEKLY_LOSS                   0.1       0.03      MISMATCH
MAX_DRAWDOWN_PCT                  0.15      0.10      MISMATCH
MAX_DAILY_TRADES                  10        5         MISMATCH
KILL_SWITCH_DAILY_PNL             -0.016    -0.008    MISMATCH
KILL_SWITCH_WEEKLY_PNL            -0.0800   -0.025    MISMATCH
```

Consequence: `agents.base`, `agents.colony`, `agents.council`, `agents.council.debate`,
`agents.council.voting`, `agents.crypto`, `agents.browser` — and 41 more — raise
`AssertionError` on import. The entire agent/committee subsystem is **dead at
import time**, not degraded.

**Root cause, dated and attributed.** Two independent sources:

1. **Commit `3ed08cb0`, author `autobot-coordinator <dhaher@autobot.local>`,
   Sun Sep 27 01:10:33 2026** — subject *"autobot-maintenance: config engine risk
   updates"*. Its entire diff to `settings.py` is:
   ```
   -        default=1.0,
   +        default=2.0,
   ```
   A risk constant was **doubled by the maintenance loop without governance** and
   without updating the tripwire that checks it. **53 commits have landed since.**
2. **`config/risk_config.json`** — supplies `maxWeeklyLoss: 0.10`,
   `maxDrawdown: 0.15`, `maxDailyTrades: 10`. It is **gitignored and untracked**
   (`.gitignore` contains `risk_config.json`; `git ls-files` returns 0 files), so
   the looser limits have never existed in version control. `constants.py:42-64`
   reads it at import and overwrites the constitutional settings, then re-derives
   the kill thresholds from the override.

**Today's "2% daily" decision did not cause this and did not fix it.** `settings.py`
already said `default=2.0` when I began. The decision *ratified* an
already-unilateral change. Four of the six mismatches come from the override file
and would persist at daily=1%.

**Fail-closed by design, and that part is correct.** The tripwire raises rather than
trading on unrecognised limits — the right failure direction. The defect is that
nobody noticed for ~45 hours across 53 commits, because no import sweep existed.

### F-2 — CRITICAL: importing the API attaches to a LIVE MT5 account

The import sweep produced this before any order code ran:

```
DISCOVERED MT5 account login=[REDACTED] server=[REDACTED] equity=1000.00
ACCOUNT AUTO-DETECT active — trading the live terminal account(s) ONLY
MT5 live — PaperBroker DISABLED (all trades via MT5)
```

Merely `importlib.import_module("quant_nanggroe.api.app")` binds a real broker
connection. Two problems:

- **The account is `[REDACTED]`, not `[REDACTED]`.** The account in every prior record
  and in my persistent notes is different. Either the terminal is logged into a
  different live account, or the documented identity is stale. **UNVERIFIED which** —
  needs an owner answer, and it is the kind of mismatch that must never be assumed away.
- Import-time broker attachment is a side effect in the module import graph. Any
  tool, test, linter, or agent that imports the app — including the audit script
  above — reaches a live account.

**No money moved.** Verified immediately after: `trading_permitted: false`,
`status: halted_no_validated_edge`, journal **723 rows / net UNKNOWN — the +197.69 recorded here was later shown fabricated; see `P4_JOURNAL_VERDICT.md`**, the
permission file still `"strategies": {}`. The gate held.

### F-3 — HIGH: missing dependency breaks a gated money path

`ModuleNotFoundError: No module named 'mtf_framework'` takes down
`hedge_fund.hedge_fund` and `hedge_fund.multipair`.

**CORRECTED after a reachability check.** I first wrote that `multipair.py` is "one of
the four position-opening sinks carrying the permission gate", implying a live money
path. It is not live. `hedge_fund/__init__.py:5` says *"Legacy mtf.py / multipair.py
are excluded (they import E:/trading deps)"*; `multipair.py:20-21` imports
`mtf_framework` (not installed) and `risk_module` (**absent** — `hedge_fund/tools/`
contains `risk_guard.py`, not `risk_module.py`); its only importer `hedge_fund.py` is
itself unimportable and nothing imports that. Dead island. The `multipair` strings in
`autonomous.py:1079,2009` and `journal_sync.py:23,30` are journal keys, not imports.

Reachability of the four gated sinks: `connectors/mt5_broker.py` 3 live importers,
`exchange/mt5_broker.py` 2, `hedge_fund/execution/orders.py` 2, `multipair.py` 0
reachable. **3 live sinks are gated; 1 dead sink is gated for defence in depth.**
Gating it is still correct — it must not become a bypass if `mtf_framework` is ever
installed.

Also missing: `engine.event_engine`, `visualization.dashboard`.

### F-4 — MEDIUM: circular imports
8 `ImportError`s from partially-initialised modules — `providers.proxy`,
`engine.pattern_recorder` (`matrix_profile`), `engine.trading_loop`
(`AutonomousAgent`). Real import-graph defects, currently masked because the
importing parents also fail.

### F-5 — LOW / expected: REAL-ONLY guard working
`ImportError: PaperBroker is DISABLED (REAL-ONLY mode). Set QNA_ALLOW_PAPER=1` is
**correct, intended behaviour** — the REAL-ONLY mandate is enforced, not a defect.

## L0.4 / L0.5 — Wiring
- `quant_nanggroe/api/app.py` imports; real `fastapi.applications.FastAPI`; **47 registered routes**.
- **38 `include_router()` calls** in `app.py`.
- `quant_nanggroe/main.py` — **ABSENT**.
- **`scripts/qna-paper-daemon.py` — ABSENT**, yet it is cited as a prep file in the council skill and referenced in prior documentation. Doc/reality mismatch.
- Route-method census shows only `GET: 11, HEAD: 4` against 47 routes, meaning ~32 entries are mounts/websockets or carry non-GET methods via a different attribute — **not yet fully reconciled, UNVERIFIED.**

---

## L5 — Security

### L5.1 Secrets — no live exposure, one hygiene problem
8 candidates, all false positives or archive-only:
- `docs/_attic/.audit-memory/quant_naggroe|quant_nanggroe/api/routes/brokers.py:37,39,114` are `os.environ.get("MT5_LOGIN", "<9 chars>")` — a **hardcoded account-number fallback**, but the directory is **untracked** (`git ls-files docs/_attic/.audit-memory/` → 0). Note it is a typo-squat: `quant_naggroe` (3 g's) alongside `quant_nanggroe`.
- `macro_surprise_index.py:27` is a `YOUR_…` placeholder.

**Hygiene finding:** `git log -S [REDACTED]` returns **13 commits** — the MT5 account
number is in version-control history. The live brokers module no longer hardcodes it.
Worth rotating/scrubbing; not urgent, and the value is not reproduced here.

### L5.2 `.env` hygiene — good
`.gitignore` covers `.env`, `.env.local`, `risk_config.json`, `*.db`.
Gap: `*.env` is **not** covered, so a file named e.g. `prod.env` would not be ignored.

### L5.3 Dangerous execution
| Primitive | Count | Location |
|---|---:|---|
| `exec` | 5 | `quant_nanggroe/agents/coder.py:223`, `docs/gen_run.py:6` |
| `eval` | 2 | `scripts/security_audit.py:29` |
| `os.system` | 2 | **`quant_nanggroe/agents/security.py:161`**, `scripts/security_audit.py:32` |
| unsafe `yaml.load` | 2 | `scripts/security_audit.py:36` |
| `verify=False` | 1 | `scripts/security_audit.py:40` |

`agents/security.py` and `agents/coder.py` are in the LIVE agent package. `os.system`
in an agent is a command-injection surface. **Not yet assessed for whether the input
is attacker-influenced — UNVERIFIED, flagged for follow-up.**

### L5.4 SQL by string interpolation — 7 sites
`quant_nanggroe/engine/trade_history.py:141,169` · `quant_nanggroe/security/audit.py:403` ·
`qna_journal_analysis.py:23` · `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py:710` (+3 in
`docs/_attic`, ignored). The two in `trade_history.py` are in the trade-history read
path and warrant injection review.

### L5.5 Authentication — **VERIFIED WORKING** (a false alarm I raised and corrected)

My first pass reported "no auth on the API". **That was wrong** — my regex missed the
middleware. Corrected by testing the live service:

```
/api/risk-config            -> 401
/api/risk-config/effective  -> 401
/api/trading/positions      -> 401
/health                     -> 200   (public, by design)
bad X-API-Key               -> 401
```

`app.py:308-313` installs `AuthMiddleware(auth=jwt_auth, api_key_auth=api_key_auth,
exclude_paths=set())` — zero public `/api/*` paths. `api/routes/risk_config.py` adds
`_require_admin()` on PUT and `_check_safe_ceiling()` on every key. Auth is real and
enforced. **`/health` being public discloses permission state and journal totals to
anyone who can reach the port — low severity, deliberate-looking.**

---

## Verified truth table

| # | Area | State | Evidence |
|---|---|---|---|
| F-1 | agent layer import | **BROKEN** | 49 modules, `AssertionError`, `agents/state.py:86-110` |
| F-2 | import→live MT5 | **DANGEROUS** | L0.3 log, login `[REDACTED]` |
| F-3 | `mtf_framework` | **MISSING** | `ModuleNotFoundError` ×2 |
| F-4 | circular imports | **BROKEN** | 8 `ImportError`s |
| — | compile | **VERIFIED OK** | 803 files, 0 failures |
| — | auth | **VERIFIED OK** | live 401s |
| — | REAL-ONLY guard | **VERIFIED OK** | PaperBroker refuses |
| — | permission gate | **VERIFIED OK** | deny-all, journal 723 |
| — | risk constants | **DIVERGENT** | override vs constitution, see `RISK_CONSTANTS_VERIFIED.md` |
| — | `scripts/qna-paper-daemon.py` | **MISSING (doc says exists)** | `os.path.exists` → False |
| — | delegation | **DEAD** | 20/20 `Connection error` |
| — | 47 routes | **UNVERIFIED** | method census incomplete |

## Highest-leverage next actions

1. **Fix the `agents/state.py` tripwire → RISK GATE (see separate message).** 49 modules are dead until the 6 expectations are reconciled with the owner-chosen values.
2. **Reconcile the MT5 account identity** `[REDACTED]` vs documented `[REDACTED]` — owner answer required; do not assume.
3. **Decide weekly / drawdown / max-daily-trades** — constitution 3%/10%/5 vs override 10%/15%/10.
4. Install `mtf_framework` or delete the two modules that import it (one is a gated money sink).
5. Add `scripts/forensic_layer0.py` to CI — it would have caught F-1 on 2026-09-27.
6. Review `os.system` in `agents/security.py:161` and SQL interpolation in `trade_history.py:141,169`.
7. Add `*.env` to `.gitignore`; scrub account number from history.

## What I did NOT verify
Route-method reconciliation (32 of 47 routes unclassified). Whether
`agents/security.py:161` input is attacker-influenced. Whether `mtf_framework` is
installed elsewhere on a different interpreter. Whether the 8 circular imports are
benign. Full behavioural test of `AuthMiddleware` beyond 401/200 status codes.


---

## ADDENDUM — phantom-import & reachability audit (same day, later)

`scripts/forensic_phantom_imports.py` — static AST, deliberately never imports,
because importing reaches a live MT5 account (F-2).

**Tool defect found and fixed first.** v1 omitted the stdlib from its known-module
set and reported **3,936 phantom imports** that were `json`, `os`, `typing`,
`datetime`. Fixed to use `sys.stdlib_module_names`. Recorded because the corrected
number (239) is the only one worth anything, and a buried signal is worse than none.

### Real result — 935 `.py` scanned, 0 parse failures, 239 phantom imports
Missing and **not installed**: `mtf_framework` (×2, kills the `hedge_fund` island),
`ib_insync` (×8, `exchange/ibkr_broker.py`), `alpaca` (×7).
Installed, therefore not currently breaking: `yfinance`, `langchain_core`,
`langchain_openai`, `ccxt`.

**128 optional-dependency imports are guarded** by `try/except ImportError`.
**33 are unguarded** — latent failures if the dep is ever removed. Most consequential:

- `api/routes/signal_generator.py:187` — `import yfinance as yf` **inside the
  `POST /batch-generate` handler**. Works today because yfinance is installed; would
  500 at request time if not. A live API route carrying a runtime-only failure.
- `hedge_fund/multipair.py:20` — `mtf_framework` (see F-3 correction above).
- `data/providers/yahoo.py:15`, `data/correlation_provider.py:15`,
  `data/providers/binance.py:16`, `data/providers/crypto_provider.py:97,108`,
  `exchange/ccxt_broker.py:26`, `engine/agentic/autonomous.py:1757`, `llm/jeumpa.py:8-9`.
- ~20 more in `scripts/` research/backtest entrypoints — those backtests cannot run.

### Reachability correction to my own earlier claim
I had described `hedge_fund/multipair.py:198` as one of four live gated money sinks.
A direct-importer count shows it has **no reachable importer**. The correct statement
is **3 live gated sinks + 1 dead sink gated for defence in depth**. Corrected in both
`WAVE1_COUNCIL_REPORT.md` and F-3 above.

This is the `vector_manifold.py` / `grid_executor.py` class the directive named: a
file that exists, is documented, and is cited in audit findings — but is unreachable.
Presence is not wiring.

> **⚠️ 2026-09-29 — the figures on this line are VOID.** The journal was
> later found fabricated (364 rows have `pnl`=0.0, incl. rows labelled *loss*
> at `exit_price`=0.0). Recorded here as a point-in-time observation only.
> See `P4_JOURNAL_VERDICT.md`.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
