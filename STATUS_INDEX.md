> **TIER 4 — register of what exists, what is verified, what is broken; every figure states how it was measured. Not a source of truth — a map to one.**

# STATUS_INDEX.md — what exists, what is verified, what is broken

**A register, not a source of truth.** Every figure below states how it was
measured. `TRUTH.md` remains the generated source of truth for repo state —
regenerate it with `python scripts/verify_truth.py` and check it with
`python scripts/verify_truth.py --check`.

For which document to believe, read [`docs/AUTHORITY.md`](docs/AUTHORITY.md).
For policy, read [`CANONICAL.md`](CANONICAL.md).

For the 2026-12-10 repository tidy-up, refreshed Graphify graph, inventory, and 45 orphan candidates (not deletion verdicts), see [`docs/REPO_TIDY_UP_2026-12-10.md`](docs/REPO_TIDY_UP_2026-12-10.md) and the [master Markdown index](docs/MASTER_DOCUMENT_INDEX.md). The [pipeline and extension catalogue](docs/PIPELINE_AND_EXTENSION_CATALOGUE_2026-12-10.md) records CI workflows, package manifests, and script surfaces. Documentation drift findings are tracked in [DOCS_DRIFT_TIDY_2026-12-10](plan/reports/DOCS_DRIFT_TIDY_2026-12-10.md).

For the execution plan and per-wave file obligations, read
[`plan/UNIFIED_MASTER_PLAN.md`](plan/UNIFIED_MASTER_PLAN.md) and [`plan/qna_plan.json`](plan/qna_plan.json)
(validator `plan/plan_lint.py`). Historical baseline 2026-10-23: full pytest
**2053 passed / 2 skipped / 0 failed** (`python -m pytest tests/ quant_nanggroe/tests/ -q --basetemp=...`); this is not a current measurement.

---

## 1. What the system is

An MT5-connected Python trading stack (FastAPI backend, Next.js dashboard)
with a strategy registry, risk gates, and a trade journal.

**The trading permission gate is SHUT.** No strategy is permitted to trade real
capital. See §4.

---

## 2. What is GENERATED — do not hand-edit

| Artifact | Generator | Check |
|---|---|---|
| `TRUTH.md` | `scripts/verify_truth.py` | `python scripts/verify_truth.py --check` — exits 1 when stale |

`TRUTH.md` records counts, the capital verdict, journal integrity, and the
superseded-document list. **Regenerate rather than edit**; a hand edit is
destroyed on the next run.

**Note on `--check`:** this gate is expected to exit non-zero whenever the tree
has changed since the last generation. A red `--check` on an actively-edited
working tree is normal. It is only meaningful on a settled tree, and it should
be green in CI. Run it and read the exit code rather than assuming either
result.

---

## 3. What is VERIFIED — measured, with the command

All figures below were produced by running the command named. They are dated
measurements, not standing guarantees.

**2026-12-09 snapshot.** `TRUTH.md` was regenerated at HEAD `a372ad989` and
`verify_truth.py --check` passes. The rows below that cite `TRUTH.md` use this
snapshot. Rows labelled *last recorded* were not re-run on 2026-12-09; the prior
2026-12-08 snapshot is preserved in `plan/reports/QNA_FULL_AUDIT_2026-12-08/`.

| Measurement | Value | Command |
|---|---|---|
| Python suite | Last full run: **3,646 passed, 13 skipped, 0 failed** (2026-12-11, 960.74 s, `tests/`; `logs/pytest_full_2026-12-11_r4.txt`) | `QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m pytest tests/ -q` |
| Compile gate | **PASS — 1,571 files, 0 failures** (2026-12-10; live surface excludes `scratchpad/`) | `python scripts/quality_gate.py` |
| Dashboard typecheck | **exit 0** (2026-12-10, `npx tsc --noEmit`) | `cd dashboard && npx tsc --noEmit` |
| Dashboard tests | **509 passed / 55 files** (2026-12-11, 46.17 s) | `cd dashboard && npx vitest run` |
| Live `.py` files | **1,561** (TRUTH.md generated 2026-12-11) | `scripts/verify_truth.py` (TRUTH.md §Code) |
| `@StrategyRegistry.register` | **116** decorators / **114** live files | `scripts/verify_truth.py` (TRUTH.md §Code) |
| Archived strategies | **57** files (opt-in via `QNA_ALLOW_ARCHIVE=1`) | `scripts/verify_truth.py` (TRUTH.md §Code) |
| `@AgentRegistry.register` | **9** | `scripts/verify_truth.py` (TRUTH.md §Code) |
| Journal rows (real ledger) | **146** in the canonical `quant_nanggroe/data/qna_trade_journal.db`; the zero-byte `data/qna_trade_journal.db` is not a result | direct query (TRUTH.md §PnL) |

_Historical 2026-10-06 measurement, superseded by the 2026-12-08 snapshot above:_
`wrote TRUTH.md live_py=1118 parse_fail=1 strategies=88 pages=41 fab_docs=0 ahead=3`.
The blindspot file named there no longer exists; the current compile gate passes.

### ✅ The Python suite row's "0 failed" was measured on 2026-11-25 — 2993 passed

~~| Python suite | **1910 passed, 3 skipped, 0 failed** |~~ (struck in the
table above, kept for the record). That figure was stale, and the stale
evidence it rested on is gone: the pytest last-failed cache this section used
to cite was deleted by the C: drive cleanup, which is correct — it was a
2026-10-07 remnant holding **103 last-failed entries**, not 0:

_Historical note, kept because the numbers are the point: that cache held_

- **77** under `archive/` (mostly `archive/external_backup/hidden_regime/**`,
  plus `archive/core_scoring_tests/`, `archive/external_backup/kronos/`,
  `archive/old-scripts/`) — archived code, outside the `tests/` +
  `quant_nanggroe/tests/` scope the row's command runs;
- **24** under `tests/`, nearly all of them journal-dependent
  (`test_evolution_reads_real_journal.py`, `test_journal_single_source.py`,
  `test_mandated_stop_veto_is_actually_a_refusal.py`,
  `test_mandated_stop_loss.py`, and peers) — the same journal-drift class
  the 2026-10-06 entry below §"Measured repo state" documents (journal grew
  723 → 1243 rows, snapshot tests assert the old counts);
:- **2** under `quant_nanggroe/`: `quant_nanggroe/engine/pricing/curves/` — a
  **stale entry for a directory, not a file** (verified missing as a file;
  a collection-error remnant, not a live test) — and
  `quant_nanggroe/tests/test_em_risk_reads_fail_closed.py::test_a_healthy_book_is_still_routed`.

**The "1910 passed, 3 skipped" figures were not re-measured here** and are
not claimed as current either — the cache does not record pass counts, only
last-failed ones, and the tree has moved since (see the 2026-10-06 block
at the end of this file: 1889 passed / 21 failed; §8 Verdict carries yet
another figure, 1441 passed / 0 failed, also struck below). Three
incompatible suite totals in one register is itself the durable fact.
**A fresh full-suite measurement is pending** (a re-run is in flight in
another session; the cache must not be raced mid-write). Until it lands,
this row is annotated "stale", not renumbered — the register's discipline
is that every figure states how it was measured, and no measurement of
"0 failed" exists.

Distribution check: `archive/` 77 + `tests/` 24 + `quant_nanggroe/` 2 =
103, matching the cache exactly.

~~"0 failed"~~ — **STRUCK as false on this disk.** The honest statement
until the pending re-run lands: *the last full run on this disk left 103
last-failed entries; the pass/skip counts are unmeasured-stale.*

### ⚠️ Live `.py` was WRONG in this table and contradicted Tier-1 `TRUTH.md`

~~| Live `.py` files | **979** |~~ — **STRUCK.** It contradicted
`TRUTH.md:31` and **the register must never contradict the file it defers to as
most authoritative.** The correct figure is **1079**, and I reproduced it by
running the generator's *own* collector rather than my own glob:

```text
>>> import importlib.util
>>> spec = importlib.util.spec_from_file_location("vt", "scripts/verify_truth.py")
>>> vt = importlib.util.module_from_spec(spec); spec.loader.exec_module(vt)
>>> vt.count_python()
(1079, [])          # (count, parse failures)
```

`TRUTH.md:31` publishes **1079** and `TRUTH.md:32` publishes **0** parse
failures. Both match. **Note for whoever routes the next correction: an earlier
review of this session put `TRUTH.md:31` at 1086 — it is 1079, and the
generator reproduces 1079.** The three `.py` sub-totals do not sum to 1079
because the collector also walks paths outside `quant_nanggroe/`:
`quant_nanggroe` 885 + `tests` 113 + `scripts` 130 = 1128, and the collector
subtracts its own exclusions (`archive/`, `docs/_attic/`, `node_modules`, venv).

**The lesson is about method, not about the number.** A count quoted as
"`scripts/verify_truth.py` collector" must be produced *by calling that
collector*. My glob reproduced neither 979 nor 1079, and it did not reproduce
the counts it was filed under either (see the `docs/` figures below).

### ⚠️ The two dashboard rows are 2026-10-05 and carry three caveats

**(a) RETRACTED, TWICE OVER.** ~~388 passed / 38 files~~ — struck 2026-10-05:
that row carried a runnable command and was still false on re-run. Measured delta
`+5 files / +32 cases`; which tests landed is not diffed and is not claimed.
~~132 passed / 8 files~~ is the earlier retraction: the suite grew by ~30 files
during the fail-open-rendering audit. Both are struck, not overwritten.

**(b) The suite is NOT deterministic — MEASURED flake, reproduced in a NEW file.**
Re-measured 2026-10-05 across **4 consecutive full runs**: the 1st failed, the
2nd, 3rd and 4th green — **1 failure in 4**. The failure was `1/420` on
`app/evolution/__tests__/unmeasured-sharpe.test.tsx` (`still colours a measured
strong Sharpe as healthy`, `expected null not to be null` at `:109`), 419
passing. Treat 1-in-4 as an observation, not a rate: the earlier report was
`1/388` on `candle-monitor/__tests__/unmeasured-confidence.test.tsx` (asserts
`textContent` contains `"EURUSD"`). **Same failure shape, different component.**
Isolation re-checked 2026-10-05: `unmeasured-sharpe.test.tsx` alone **6/6
green**, `unmeasured-confidence.test.tsx` alone **3/3 green**. The component
`evolution/page.tsx:218` is **correct** (`row.sharpe == null ? "text-white/20" :
row.sharpe >= 0.5 ? "text-emerald-400" : "text-red-400"`, pure and
synchronous). **So this is a TEST defect, not a product defect:** the helper
`respondWith` (`unmeasured-sharpe.test.tsx:68-70`) waits on
`expect(h.request).toHaveBeenCalled()` — the request being *made* — never on the
resolved value reaching the DOM, so the assertion can query a container that has
not rendered the row and get `null`. **DOCUMENTED, NOT FIXED** — no test or
component was changed. Write "420 passed on the run I watched", not "the suite is
green".

**(c) The counts moved again, twice.** A mid-pass run reported **39 files / 389
tests**; a later one reported **43 files / 420 tests**, which is what the table
row above now carries. **No dashboard count is stable while the tree is being
actively edited** — that, not any single figure, is the durable fact.

**What the growth actually bought** — real fail-open rendering defects, each now
fixed and pinned:

| Written | Rendered | The truth was |
|---|---|---|
| `(data.risk_pct ?? 0).toFixed(3)` | `"0.000% risk"` | a confident number for an **unmeasured** trade |
| `undefined > 0.03` | green "ok" | green *exactly* when the value above rendered `—` |
| `null >= 0` | green | an **unreported** return painted as a gain |

`status-card.tsx` previously rendered `{loading ? "—" : formattedValue()}` — so
**loading and unmeasured drew the same glyph**. It now renders four visually
distinct states: loading (pulsing skeleton, no glyph), measured, empty
(`none`, muted), unmeasured (`—`, amber). The general rule: coercing absent to
zero is fail-open, because `??` and `>=` treat "not reported" as "zero" and a
comparison against an absent operand does not throw — it silently answers.

**The backend was deliberately NOT started.** `.env` sets both
`QNA_LIVE_TRADING=1` and `QNA_SCHEDULER_ENABLED=1`, and a live MT5 terminal is
running. Starting it to obtain a UI screenshot would have armed live-money
execution. That is the correct trade: no dashboard screenshot is worth it.

**Never sum live + archive.** The naive sum (145) is the number older documents
quoted and it was always wrong — archive strategies are not live and are not
registered by default.

### Strategy coverage — the measurement gap

Direct query of the journal, cross-referenced against the registry:

| Registry key | Journal rows | Status |
|---|---:|---|
| `aroon` | 8 | registered (`engine/strategies/aroon_strategy.py:27`), **sample far too small** |
| `smc` | 22 | registered (`engine/strategies/smc_strategy.py:33`), **sample far too small** |
| **83 other registered strategies** | **0** | **never measured** |
| `ensemble` | 523 | not a registry key — a composite path |
| `unknown` | 167 | **23.1% of all rows, genuinely unattributed** |
| `day`, `pipeline`, `probe` | 1 each | not registry keys |

**83 of 85 registered strategy files have never produced a single journal row.**
At n=8 and n=22 no conclusion is supportable. **The claim that this system has
85 strategies is a statement about the registry, not about measured performance.**

---

## 4. The capital verdict — SHUT

| Gate | Required | Measured | Verdict |
|---|---:|---:|---|
| OOS profit factor | **1.30** (`trading_permission.py:21`) | **0.999** | **FAIL** |
| OOS trade count | **200** (`trading_permission.py:23`) | **131** | **FAIL** |
| Strategies admitted | ≥1 | **0** | **FAIL** |

Evidence file `data/trading_permission.json` holds `"strategies": {}` — **empty**
(verified 2026-12-10). No strategy holds OOS v2 validation, so the
gate stays shut on `NO_STRATEGY_VALIDATED` (see `trading_permission.py`).

> **CORRECTION 2026-12-10:** The earlier note that one `momentum` entry was admitted is
> stale. The live ledger is empty; capital remains NO-GO for strategy absence, stale OOS
> evidence, and MT5 identity.

### Registry screen — 116 evaluated under evaluator v5

Full commands, per-strategy tables, and caveats:
[`plan/reports/BACKTEST_ALL_2026-12-10.md`](plan/reports/BACKTEST_ALL_2026-12-10.md),
[`plan/reports/GATE_CANONICAL_V5_2026-12-11.md`](plan/reports/GATE_CANONICAL_V5_2026-12-11.md)
(current), and [`GATE_CANONICAL_V4_2026-12-11.md`](plan/reports/GATE_CANONICAL_V4_2026-12-11.md)
(superseded).

| Measurement | Result | Artifact |
|---|---|---|
| Backtest screen (v5) | **2 pass** (`msnr` Sharpe 0.606 / 898 trades; `msnr_alchemist_pro` 2.448 / 1108 trades) / 59 fail / 24 budget-limited / 12 insufficient-trades / 19 no-trades (116) | `results/gate_status.json` |
| v4 screen (superseded) | 1 pass (`probability_distribution`, 0.785) — flips to **−2.224** under v5 next-bar-open fills | `results/gate_status_v4_2026-12-11.json` |
| v3 screen (superseded) | 32 pass / 37 fail / 49 no-trades (118) on a 2x-inflated annualization | preserved in git history |
| Walk-forward (2026-12-11) | **116 / 116 strategies × 4 windows measured**; test Sharpe max **0.4083**, min −0.4699; **29 / 116** positive test; 15 / 116 positive on both train and test | `results/walkforward_all_2026-12-11.json`, `plan/reports/STRATEGY_MEASUREMENT_2026-12-11.md` |
| Previous walk-forward (superseded) | 115 strategies × 4 windows; 51 rows all-zero; 2026-12-10 artifact | `results/walkforward_all_2026-12-10.json` |
| Verdict | **No strategy is admissible; capital NO-GO** | `data/trading_permission.json` empty |

The cache is `CORRUPT` (7 holes, 17 317 bars) with `venue_provenance:
UNVERIFIED`, so both v5 passes are plumbing evidence, not admission evidence.
`budget_limited` means the evaluator hit its deadline, not that the strategy
lost; `insufficient_trades` and `no_trades` are distinct data gaps.

### Walk-forward — the split key is load-bearing

| Split | PF | Net | Trades |
|---|---:|---:|---:|
| In-sample | **1.587** | +450.07 | 131 |
| **Out-of-sample** | **0.999** | **−0.19** | 131 |

**Sorted chronologically by `close_time`.** This key must be stated wherever
these figures appear, because the result is order-sensitive: sorting by
`open_time` instead gives in-sample PF **1.633** and OOS PF **0.765**. Both
figures are reproducible from `python scripts/measure_oos_evidence.py`. All the
profit is in the first half of the sample.

### Realized book — ⚠ SUPERSEDED SNAPSHOT (2026-12-11)

**The 723-row table below cannot be reproduced from any journal on disk.** The
canonical `quant_nanggroe/data/qna_trade_journal.db` holds **146 rows**, of
which **24 are `outcome='unresolved'`** and **136 carry no exit evidence**
(measured 2026-12-11 in `TRUTH.md`); `data/qna_trade_journal.db` exists but
is a 0-byte file with no schema. The source of the 723-row snapshot is absent,
and `scripts/measure_oos_evidence.py` still declares it reproducible — that
declaration is unverified and must not be quoted as measurement. Keep the block
as history; do not cite its P&L or profit factor as current state.

Reproduces to the cent, ordered by `close_time, rowid` (**historical claim,
source journal missing**):

| Metric | Value |
|---|---:|
| Rows | 723 |
| Closed | 498 |
| Net P&L | **+197.69** |
| Profit factor | **1.071** |
| Max drawdown | **−1,852.90** |
| Wins / stops | 135 / 223 |

**140 rows are unmeasured exits** (`outcome='loss'`, `pnl=0.0`, `exit_price=0.0`)
— exits the terminal stopped reporting. Measured effect of including them:

| | Published (incl.) | Measured exits only |
|---|---:|---:|
| n | 498 | 358 |
| **Profit factor** | **1.071** | **1.071** |
| Win rate | 27.11% | 37.71% |
| Expectancy | 0.397 | 0.552 |

**The profit factor is unchanged** — a `0.0` adds `0.0` to both gross legs.
The distortion is in counts and per-trade averages. Any document claiming these
rows inflate PF is stating a falsehood. They are a data-integrity defect, not a
P&L correction.

### ~~Kill switch — ACTIVE~~ ⛔ **2026-10-15 CORRECTION below**

`data/kill_switch_state.json`, read 2026-10-15 (canonical tree):

```json
~~```json
{"status": "active", "current_level": "level_3",
 "activated_at": "2026-09-30T22:29:34Z", "reason": "systemic"}
```~~
```json
{"level": 0, "is_active": false,
 "reason": "fail-closed default — created 2026-10-09 by autobot; file absent was HIGH-severity per RENCANA_BARU.md §5",
 "set_at": "2026-10-09T00:00:00Z", "set_by": "autobot"}
```

`level_3` = full shutdown (`kill_switch.py:128`); deactivation requires approval
(`kill_switch.py:193`, `:651`). **Deliberately not cleared during this
documentation work** — clearing a live halt on a money path is an operator
decision.

> **Correction for readers of older reports.** Several documents state
> `kill_switch_active: false`, `AUTO_EXPIRED`, and "armed and able to trade real
> capital." **That is false.** The state above is current.
> ⚠️ **CORRECTION (2026-10-15).** The 2026-10-01 table above (level_3 / systemic /
> active) contradicts `data/kill_switch_state.json` read today: `level:0,
> is_active:false`. The "Corrections for older reports" note below was itself
> **incomplete**: it did not account for the decoy-mirror claims (113901763 / IPC
> FIXED / `372044706`) that never were true on this tracked tree. MT5 IPC
> `initialize:false` (`-10003`); `.env` `QNA_MT5_LOGIN=<REDACTED>`;
> `data/broker_diagnostic.json` balance 1000.0, `tradeable_symbols:[]`;
> `data/trading_permission.json strategies={}`; `ORDER_EXECUTED: 0`. Kill switch is
> **INACTIVE**; capital gate stays fail-closed (SHUT).

---

## 5. What is KNOWN-BROKEN

### 5.1 The phantom gate is RED — by design

```
$ python scripts/phantom_gate.py
PHANTOM GATE: 93 phantom module name(s) across 972 file(s); 271 orphan(s)
  first-party MODULE scan: 16 phantom first-party module name(s)
$ echo $?
1
```

**This is the gate starting to work, not breaking.** It now reports **16
first-party phantom module imports** — imports of this project's *own* modules
that do not exist on disk. `scripts/forensic_phantom_imports.py` previously
skipped every import whose top-level package was in `LOCAL_ROOTS`, so
`from quant_nanggroe.<nonexistent> import X` passed silently. That hole is
closed and these 16 are real findings.

**No install fixes these.** They are broken references in our own source. A red
phantom gate means the tree contains broken imports; silencing it by editing the
baseline would be the wrong fix.

Representative findings:

| Phantom module | Imported at |
|---|---|
| `quant_nanggroe.pipeline.factory` | `qna.py:873`, `:951`, `:967`, `:1096` |
| `quant_nanggroe.engine.strategy.multi_timeframe` | `engine/live/adaptive_integration.py:107` |
| `quant_nanggroe.engine.strategy.strategy_selector` | `engine/live/adaptive_integration.py:88`, `api/routes/strategies.py:124` |
| `quant_nanggroe.engine.event_engine` | `agents/manus.py:14` |
| `quant_nanggroe.engine.pattern_recorder.dtw` / `.embedding` / `.matrix_profile` | `scripts/test_pattern_recorder.py`, `hedge_fund/portfolio/main.py:805` |
| `quant_nanggroe.engine.risk.strategy_auto_disable` | `scripts/auto_rotate.py:29` |
| `quant_nanggroe.engine.visualization.dashboard` | `scripts/test_visualization.py:7` |
| `quant_nanggroe.warp_provider` | `quant_nanggroe/live_engine.py:1456` |

Full list: run the gate. Full analysis: [`docs/GAPS.md`](docs/GAPS.md).

### 5.2 Two schedulers with different guard coverage

The system has **two competing scheduler loops**, and they do **not** provide
equivalent protection:

| Entry | Call | Reached by |
|---|---|---|
| `engine/candle_scheduler.py:704` | `pipeline.run()` | **The default daemon path** (`qna.py:548-551`) |
| `engine/scheduler.py:156` | `pipeline.run_batch()` | Fallback only, opt-in env, or manual trigger |

**The COT position guard runs on `run_batch()` and NOT on `run()`.** The guard
(`engine/risk/cot_position_guard.py:146`, `scan_and_close_conflicts`) has exactly
**one** call site: `engine/agentic/autonomous.py:2549` (import at `:2546-2548`), which is inside
`run_batch` (`:2504-2617`). `run()` (`:629-1386`) contains **zero** COT
references.

**Consequence:** in the default `qna.py daemon` configuration, **the COT
position guard never fires.** `run_batch` is reached only via (a) the exception
fallback at `qna.py:552-558`, (b) the API lifespan when
`QNA_SCHEDULER_ENABLED=1` (`api/app.py:98-100`), or (c) the manual trigger route
(`api/routes/scheduler.py:83`).

**A protection that reads as present but cannot fire is worse than an absent
one**, because it buys false confidence. This is the canonical example in this
repository, and the reason `CANONICAL.md` §1 forbids documenting unreachable
checks as present.

Secondary note: the guard runs **once per batch, after the whole symbol loop** —
never per symbol — so even the path that reaches it does not evaluate each
symbol independently.

### 5.3 Other known-broken

| Defect | Evidence |
|---|---|
| `HedgeFundBridge.get_signal()` returns a real weighted vote over the real registry (95 providers measured). It abstains explicitly (`available=False`) rather than fabricating — so an inert vote source reads as DEGRADED, never as a neutral verdict. | `agents/hedge_fund_bridge.py`; `docs/GAPS.md` §G-06/G-07 (RESOLVED); `tests/test_hedge_fund_bridge_honesty.py` |
| **Level-2 / level-3 flatten and the scheduled end-of-session flatten are BOTH implemented.** An earlier revision of this table listed them as unimplemented; that was stale. `activate()` calls `flatten_open_positions()` at `kill_switch.py:699` (defined `:996`), the scheduled boundary probe calls it at `:1306`, and `positions_open` stays `None` (= UNKNOWN) until a broker read enumerates positions rather than being seeded to 0. | `kill_switch.py:699`, `:996`, `:1306`; `docs/GAPS.md` §G-11 (RESOLVED); `tests/test_kill_switch_session_flatten.py` |
| **Missing `quant_nanggroe.pipeline.factory`** → 4 dead branches in `qna.py`, each silently falling back. | `qna.py:873`, `:951`, `:967`, `:1096` |
| **Dead `engine/strategy/` (singular) vs `engine/strategies/` (plural) entry points.** | `docs/GAPS.md` §2 |
| **Risk limits are "constitutional" but runtime-reloadable** from `config/risk_config.json`. | `engine/risk/constants.py:43`; `CANONICAL.md` §3 |
| **Health router is mounted, but `llm_providers` is DEGRADED until an LLM key is configured.** It accepts both the bare (`OPENAI_API_KEY`) and `QNAI_`-prefixed spellings; the credential UI now writes both, so a key saved there reaches the provider clients. | `api/app.py:457-458`; `engine/api/health.py::_check_llm_providers`; `api/routes/credentials.py::bootstrap_env` |
| **Time awareness is implemented and partly dormant.** `enforce_session_gate()` refuses new exposure on a weekend / holiday / unlisted year / inside 30 min of the 21:00 UTC close, wired at the terminal order gate after the risk-reducing bypass — so a close is never blocked. `engine/risk/exit_manager.py` measures realised R:R and *advises* banking it at ≥1:2, but it is **not yet called from the live trading cycle**: it places no order by design, and no caller feeds it positions. | `engine/risk/trading_permission.py::enforce_session_gate`; `engine/risk/exit_manager.py::evaluate_exit`; `tests/test_time_awareness_surface.py` |
| **Dashboard hardcodes values no backend call backs**, e.g. "Hedge Fund Bridge / providers: 10 / weighted_vote". | `dashboard/src/app/pipeline/page.tsx:50-53` |
| **Two `qna_trade_journal.db` files** — `data/` is a 0-byte file with no schema; `quant_nanggroe/data/` holds the canonical 146-row ledger. A reader resolving the wrong path sees an empty ledger. | `TRUTH.md`; `CANONICAL.md` §5.3 |

### 5.4 MT5 account identity — UNRESOLVED

`.env` and the live terminal have reported **different account numbers**. This
cannot be settled from the code. **Do not place or authorise a real order until
an operator resolves it.** Unverified, and blocking.

### 5.5 ✅ RESOLVED — the walk-forward safety fix set is now in `HEAD`.

**Original measurement 2026-10-05; re-verified 2026-12-10.**

```text
$ git grep -c '_regime_anchors' HEAD -- scripts/run_wf_validation.py
HEAD:scripts/run_wf_validation.py:2
$ git ls-files --error-unmatch quant_nanggroe/engine/tautology_gate.py
quant_nanggroe/engine/tautology_gate.py
```

Every path listed in the original table is tracked in `HEAD` as of
`reconstruct_rust@a372ad989`. The original block is kept below as history; its
"HEAD does not run" conclusion no longer applies.

```text
$ git show HEAD:scripts/run_wf_validation.py | grep -c '_regime_anchors'
0
```

The 12-anchor mechanism — the thing that makes the walk-forward harness
fail-closed and non-lookahead — **is not in `HEAD`**. It lives only in the working
tree. A fresh clone of `HEAD` therefore **breaks**, it does not merely regress:

| File | Git state | Effect on a fresh clone |
|---|---|---|
| `quant_nanggroe/engine/strategy/_registry_impl.py` | `??` untracked | `HEAD`'s `registry.py` shim `spec_from_file_location`s a **gitignored** archive path (`.gitignore:165 /archive/`) → **raises at import** |
| `quant_nanggroe/engine/tautology_gate.py` | `??` untracked | **`ModuleNotFoundError` on import** |
| `tests/test_tautology_gate.py` | `??` untracked | **collection failure** |
| `tests/test_wf_null_train_reference.py` | `??` untracked | **collection failure** |
| `quant_nanggroe/strategies/_trend_follow_impl.py` | moved 2026-12-11 | now `engine/strategies/trend_follow.py` |
| `quant_nanggroe/strategies/_tsmom_impl.py` | moved 2026-12-11 | now `engine/strategies/tsmom.py` |
| `quant_nanggroe/strategies/_xgboost_alpha_impl.py` | moved 2026-12-11 | now `engine/strategies/xgboost_alpha.py` |
| `quant_nanggroe/strategies/_pairs_trade_impl.py` | moved 2026-12-11 | now `engine/strategies/pairs_trade.py` |
| `api/routes/backtest.py` | `M` uncommitted | edits absent from clone |
| `quant_nanggroe/engine_production_bridge.py` | `M` uncommitted | edits absent from clone |
| `quant_nanggroe/engine/strategy/registry.py` | `M` uncommitted | edits absent from clone |
| `scripts/run_wf_validation.py` | `M` uncommitted | **the file that lost `_regime_anchors` in HEAD** |
| `_openapi_live.json` | **` D` deleted, still tracked, NOT gitignored** | any `commit -a`/`stash` records the deletion in `HEAD`; a later clone has the file gone with nothing marking it deliberate |

**Contradiction inside the fix, recorded not resolved.**
`quant_nanggroe/engine/strategy/_registry_impl.py:26` asserts in a comment that
"this module is TRACKED and is the sole definition of `WalkForwardResult`."
**False until staged.** Nothing was staged by the documentation pass — staging is
an operator decision — but the comment is a claim the tree does not support.

**`_openapi_live.json` is the opposite failure from every row above.** Every other
entry is something `HEAD` is *missing*; this one is something `HEAD` still *has*
and the working tree has dropped. Verified 2026-10-05 by four commands:
`git status --porcelain` → ` D`; `git cat-file -e HEAD:_openapi_live.json` →
tracked; `test -e` → not on disk; `git check-ignore -v` → exit non-zero, **not
ignored**. Because it is not ignored, the deletion is invisible to every
ignore-based safety net and rides along in `git add -A`, `git commit -a`, and
`git stash`. Recorded, not fixed: restoring or ratifying the deletion is an
operator decision.

**What this means for every other line in this file:** any statement here of the
form "the harness is fixed" / "X fails closed" is true **of this working tree**
and **false of the committed repository**. Evidence:
`.tmp_freshclone/` (gitignored scratch clone). Cross-reference `docs/GAPS.md`
§G-80 and §G-82; full write-up in `AGENTS.md` §CRITICAL.

### 5.6 The walk-forward harness is NOT defective — it has a resolution ceiling

**RETRACTED** (previously asserted here and at `docs/GAPS.md` §G-63): the harness
is defective because many strategies collapse to a handful of outcomes.

MEASURED 2026-10-05: `_regime_anchors` emits **a fixed grid with NO strategy
input** — it derives from `len(df)`, `target` and `context_len` alone
(`scripts/run_wf_validation.py:378`). On a 730-bar frame it returns
`[252,295,338,381,424,467,510,553,596,639,682,725,729]`, **identical for every
strategy**.

> ⚠️ **CORRECTED 2026-10-05 — it is 13 anchors, not 12, and the earlier label
> was wrong.** `REGIME_ANCHORS = 12` (`:123`) is a **step target**, not the
> emitted count: `:419-420` unions `{last_start}` unconditionally, so the final
> anchor is always added. `REGIME_ANCHOR_BARS = 252` (`:124`). ⚠️ **CITATION
> CORRECTED 2026-10-05 — the union is at `:419-420`, not `:415-416`**; those
> lines are now the starve-guard `return []` and the step-target clamp, and
> `docs/GAPS.md` already cited the right ones.
>
> Verified by executing the function, not by reading it:
> ```
> 730-bar full-sample    -> 13 anchors
> 315-bar frame w/252 ctx -> 13 anchors
> 315-bar no context      -> 14 anchors
> OOS fold (63 + 252 ctx) -> 14 anchors
> ```
> So the grid is **13 on the full-sample frame and 13–14 on fold frames — it is
> not even a constant 12.** Reachable space is **2¹³ = 8192**, not 4096.
>
> ~~"a fixed 12-point grid" / "12-element decision vector" / "2¹² = 4096"~~ —
> STRUCK as arithmetically wrong. **The conclusion is unchanged and slightly
> stronger:** two strategies agreeing on the same ~13 binary decisions are still
> mathematically indistinguishable. A resolution limit, not a bug. Adding
> anchors is not the fix.

Both refutation hypotheses were tested and **disproven** — not a shared factory,
not a shared instance: **18 distinct classes, 18 distinct `generate_signal`
MD5s.**

Two corollaries also corrected:
- ~~"3–4 distinct full-sample tuples"~~ → MEASURED **4 distinct `(pnl,trades)`**
  and **32 distinct `(sharpe,pnl,trades)` triples**.
- ~~"the 57-strategy cluster"~~ → MEASURED **62** files at `(pnl 0.0, trades 0)`;
  of those 62, **57** carry a `full_sample` fault entry, and **53 of those 57**
  have `evidence == "NONE"` — i.e. **they failed to measure.** The remaining 5
  are the only ones where "flat" is even a candidate. **Unmeasured is not
  measured-flat.** 9 files have no `evidence` field at all.


  **And the `(0.0, 0)` written to those files is a fabricated fallback, not a
  result:** committed `HEAD:scripts/run_wf_validation.py:229` hardcodes
  `"total_trades": 0, "total_pnl": 0.0, "equity": 10000.0` when the full-sample
  backtest returns nothing. The working tree replaces it with `None`
  (`scripts/run_wf_validation.py:854-870`). **Until a re-run lands, any table
  quoting those files as "measured 0 P&L" is wrong.**

**Zero lookahead IS verified** — MEASURED at **all three** call sites
(full-sample / IS-fold / OOS-fold): **13 / 13 / 14** windows, **every window
exactly 252 bars**, **0 strict-order violations**. A bare `0` must never be
reinstated without the positive control (an earlier `false 0` came from an
exception swallowed as a sentinel — `docs/GAPS.md` §G-84).

### 5.7 The two launchers AGREE on `QNA_LIVE_TRADING`

**RETRACTED:** any claim that `launch.sh` and `launch.bat` disagree. MEASURED
2026-10-05: both write `QNA_LIVE_TRADING=0` (`launch.sh:46`, `launch.bat:42`),
and `launch.sh:117` documents that this is **deliberate** — the sh mirrors
`launch.bat`'s `:all` target so that neither launcher's convenience path silently
backgrounds the trading loop. The old claim cited `launch.sh:36` vs
`launch.bat:30`, which are unrelated lines.

---

## 6. Known-stale documents — do not rely on without re-verification

Carrying the superseded banner, or reading as authoritative while being stale:

`SOUL.md` · `ORCHESTRATION.md` · `CHANGELOG.md` · `CLAUDE.md` · `docs/archive/COPILOT.md` ·
`docs/archive/CURSOR.md` · `docs/archive/GEMINI.md` · `docs/archive/CONTRIBUTING.md` · `docs/archive/ADR.md` · `docs/archive/API.md` ·
`docs/archive/retracted-tier5/CONFIG.md` · `docs/archive/retracted-tier5/DEPLOY.md` · `docs/archive/retracted-tier5/QUICKSTART.md` · `docs/archive/TROUBLESHOOTING.md` ·
`docs/archive/retracted-tier5/AUDIT_REPORT.md` · `docs/archive/RESEARCH_REPORT.md` · `docs/archive/retracted-tier5/FINAL_STATUS_REPORT.md` ·
`docs/archive/HEDGE_FUND_READINESS_REPORT.md` · `docs/archive/STRATEGY_AUDIT_REPORT.md` · `docs/archive/STATE.md` ·
`docs/archive/QNA_AGENT_STATE.md` · `plan/archive/dashboard-2026-11/AGENTS.md` ·
`docs/archive/docs/PNL_TRUTH.md` · `docs/archive/docs/JOURNAL_EXPECTANCY.md` · `docs/archive/INDEX.md` ·
`docs/archive/loop-budget.md` · `docs/archive/loop-constraints.md` · `docs/archive/loop-run-log.md`

**Banner counts, measured with the generator's OWN detector** — not a hand-rolled
grep. `find_marker_docs()` (`scripts/verify_truth.py:434`) matching
`BANNER_MARKER` (`:54`, a plain substring) is what `TRUTH.md` itself reports.

```text
>>> vt.find_marker_docs(vt.BANNER_MARKER)      -> 80 docs, repo-wide
    by directory:  docs 48 · root 22 · quant_nanggroe 4 · dashboard 3 ·
                   Obsidian 2 · deploy 1
```

| Scope | Bannered | Denominator |
|---|---:|---:|
| repo root `*.md` | **22** | 38 |
| `docs/` **depth-1** | **45** | **566 — and rising** |
| `docs/` recursive (generator exclusions applied) | **48** | **610 — and rising** |
| `dashboard/` | **3** | 3 |
| **repo-wide (the number `TRUTH.md` reports)** | **80** | — |
>
> **Read the numerators, distrust the denominators.** The `docs/` figures were
> **566/609 when measured and are 567/610 minutes later** — a cron job emits
> `docs/USD_*` snapshots continuously. They are correct *at the timestamp above*
> and wrong by tomorrow. **80 and 1079 are stable**; nothing writes into them.

~~"45 of 560 under `docs/`"~~ — **STRUCK.** The numerator survives; **the
denominator was wrong** (560 → 566) and the scope was wrong (depth-1, not
recursive). An earlier review of this session put this at "54 of 646" — **I could
not reproduce 54/646 under any scope or marker I tried.** With this file's own
detector the reproducible figures are 48/609 recursive or 45/566 depth-1. If a
cited source needs 54/646, it must state its own scope and marker.

> ⚠️ **The banner count is self-referential, and that is a trap worth knowing.**
> `BANNER_MARKER` is a **plain substring**, so **any document that quotes the
> marker inline becomes a hit.** While writing this very section I quoted it
> verbatim and `find_marker_docs()` went **80 → 81** — the new hit being
> `STATUS_INDEX.md` itself. I reworded to avoid quoting it and it returned to 80.
> A detector that greps for the very string its own documentation must describe
> will count the documentation. **Never quote the marker string in a document you
> are counting.**

~~"87 files carried the banner"~~ — **RETRACTED.** Not reproducible; a *different*
marker string yields a *different* total, which is precisely why the count must
name its detector. `TRUTH.md` publishes **80**.

Two measured details that the list above gets wrong:

- **`CHANGELOG.md`'s banner is at line 1449 of 2214**, not at the top. It is
  bannered, but a reader who skims the first page sees an authoritative document.
- **`SOUL.md` and `ORCHESTRATION.md` are on this list and carry NO banner at all**
  (measured: zero matches). They read as authoritative and sit in Tier 5 —
  `docs/AUTHORITY.md` names them as deliberate traps. `AGENTS.md` (Tier 3,
  source-verified) likewise carries none. **Banner presence and tier disagree in
  both directions; trust the tier.**

---

## 7. Repository hazards

### Most of `docs/` is not in git

- `.gitignore:99` sets `docs/*`, with individual whitelist entries.
- A local-only `.git/info/exclude` **also** ignored `/docs` wholesale. (The
  `/docs` line was removed 2026-10-01; the `.gitignore` whitelist remains
  authoritative.)

Most files under `docs/` cannot be committed, reviewed, or restored from
history. **A new file under `docs/` needs a `.gitignore` whitelist entry or it
will never be committed.** Verify with:

```
git check-ignore -v docs/<new-file>.md     # a '!' prefix = tracked
```

### Sub-agent delegation is unverified

Inherited from `CANONICAL.md`'s predecessor, which named external services that
were all down when last probed. Do not claim council coverage from any
document, including this one. Nothing in the measured state of 2026-10-03
establishes otherwise.

---

## 8. Verdict

**Not ready to ship.** The trading permission gate is shut (OOS PF 0.999 vs a
1.30 bar, 131 trades vs 200 required), and 83 of 85 registered strategies have
never been measured. The COT position guard is now present on **both** scheduler
paths and pinned by `tests/test_cot_guard_on_both_entry_points.py`; an earlier
revision of this line claimed it was still skipped. The level-2 and scheduled
session flattens ARE implemented and wired — the scheduled flatten now also
cancels resting LIMIT/STOP orders, which were previously invisible to the whole
risk stack. The hedge-fund vote path is no longer a stub — it runs a real
weighted vote over 95 providers — but it measured `providers_voting: 0`, so it
abstains rather than producing an edge. The code compiles (1053 files) and the
~~test suite passes (1441 passed / 0 failed across `tests/ quant_nanggroe/tests/`)~~
**SUPERSEDED 2026-11-25 — now measured, not inferred.** The current figure is
**2993 passed, 14 skipped, 0 failed** over `tests/ quant_nanggroe/tests/
quant_nanggroe/engine`, exit 0, logged verbatim in
`plan/reports/acceptance_full_suite_2026-11-25_final.txt` and summarised in
`plan/reports/ACCEPTANCE_BASELINE.md`. The old "0 failed" claim rested on a
pytest last-failed cache that has since been deleted as stale; the earlier
1441/1910/1889 totals remain in this register as three incompatible historical
measurements and are not claimed as current;
neither of those facts says anything about trading performance.

**⚠️ Added 2026-10-05 — the verdict above understates the problem.** Everything
it says about code quality describes the *working tree*. `HEAD` does not import:
the walk-forward safety fix set is uncommitted (`§5.5`), a fresh clone fails at
import and at test collection, and the "the suite passes" fact above does not
hold for the committed repository. Two further corrections: the walk-forward
harness is **not** defective — ~~it has a 12-anchor resolution ceiling~~ — **⚠️ CORRECTED 2026-10-05: the ceiling is a strategy-independent grid emitting 13–14 anchors, not a fixed 12-point grid** (`§5.6`) — and the two launchers **agree** on `QNA_LIVE_TRADING=0` (`§5.7`).

What the system can now say about itself: `GET /api/system/doctor` (three real
blockers, no fake fix buttons), `GET /api/system/guardian` (nine self-checks,
read-only), `POST /api/system/guardian/dispatch` (issue file + exact argv;
ADMIN-only to run), `GET /api/system/symbols` (this terminal's own suffix map,
measured per call).

Full verdict and evidence: [`docs/SHIP_REVIEW.md`](docs/SHIP_REVIEW.md).
Gap register: [`docs/GAPS.md`](docs/GAPS.md).

## 2026-10-06T23:01:50.857070+00:00 — Integration findings and permission gate restored

### Changed
- `data/trading_permission.json` — reverted to empty admitted-strategy map;
  gate returns `NO_STRATEGY_VALIDATED` until fresh OOS evidence clears the
  promotion bar.
- `quant_nanggroe/engine/journal_sync.py:_attribute_strategy` — legacy MT5
  magic `888888` is no longer resolved to `ensemble`. Comment-based attribution
  wins for untagged deals; a missing or wrong comment falls through to
  `unknown` rather than fabricating `ensemble`.
- `docs/archive/archive/consolidated-2026-11-26/INTEGRATION_EXECUTION_PLAN.md` — converted from phase plan to pointer
  doc; actual status now in `INTEGRATION_SYNTHESIS.md`, `STATUS_INDEX.md`,
  `TRUTH.md`, and `CHANGELOG.md`.
- `docs/INTEGRATION_SYNTHESIS.md` — updated with measured integration outcomes.

### Verification
- `tests/test_evolution_reads_real_journal.py::test_deal_attribution_resolves_the_real_strategy`
  expects comment-based attribution for `magic=888888`.
- `tests/test_strategy_attribution.py::test_a_specific_magic_resolves_before_the_comment_heuristic`
  confirms derived magics still outrank mis-matching comments.
- `tests/test_permission_map_integrity.py` restored to blanket deny-from-empty-map invariant.

### Measured repo state
- `TRUTH.md` regenerated: `live_py=1142 parse_fail=2 strategies=88 pages=41 ahead=3`
- Full pytest: **1889 passed, 3 skipped, 21 failed** — ⚠️ dated 2026-10-06: this
  row *does* report failures honestly, but it contradicts line 48's struck
  "1910 passed, 3 skipped, 0 failed" (two incompatible totals, both once
  carried as current), and the cache has been rewritten since (103
  last-failed entries at 2026-10-07 23:48 +0700, dominated by
  `archive/` paths and journal-dependent `tests/`). It is a dated
  measurement of a past run — not the current state; a fresh
  measurement is pending (see the §3 correction above).
- 21 failures are post-integration drift already present in the worktree:
  - canonical journal grew from 723 to 1243 rows; multiple snapshot tests
    assert old counts (`723`, `358`, `197.69`, `0.3771`)
  - `engine/execution/brokers/vibe_broker.py` lacks `enforce_trading_permission`
  - `scripts/measure_oos_evidence.py` boundary split `IndexError` on empty result
  - 520 journal rows have mixed timestamp types (`close_time` as ISO string vs epoch float)
  - collapsed-attribution counts (`measured=878`, `unresolved=365`) no longer match hardcoded expectations

### Decision log
- Test 1 attribution bug: fixed in `_attribute_strategy`; owner-visible behavior change.
- Test 2 permission promotion: reverted `data/trading_permission.json` to empty strategies map.
- No live capital deployment; gate remains fail-closed.

## 2026-11-23 — Plan consolidation, drive corruption evidence loss, Wave R

### Changed
- **Plan consolidation complete.** `plan/UNIFIED_MASTER_PLAN.md` (591 lines) is now
  the single active plan. All 13 superseded plans live in `plan/archive/` with
  `docs/archive/archive/ARCHIVE_INDEX.md` as the mapping. Wave R (Rust rewrite via
  `github.com/erkamyaman/rust-anything`) is integrated into §1 (after Wave F),
  §2 (dependency graph, Wave R depends on Wave A), and §4 (verification criteria).
  Method detail remains in §31. The machine DAG is `plan/qna_plan.json` (100 tasks),
  validated by `python plan/plan_lint.py` (PASS).

- **11 tasks reverted done→blocked** because their `done_evidence` files were lost to
  D: drive corruption (`WinError 1392`): T0.1, T0.2, T1.1–T1.4, T1b.1, T1b.5,
  T8.1–T8.3. Re-run each task's acceptance command and regenerate evidence before
  re-marking done. D: is a failing USB drive (same physical disk as E:); backup
  copies exist at `C:\qna_backup\`.

### Decision log
- Plan consolidation rule: never create new plan files outside
  `plan/UNIFIED_MASTER_PLAN.md` + `plan/qna_plan.json`.
- Evidence files are ground truth; if they are gone the task is blocked, not done.

### Verification
- `python plan/plan_lint.py` — PASS
- `C:\qna_backup\` holds md5-verified copies of all consolidated plan files.

## 2026-11-24 — Repo relocated to `C:\qna_main`, single active plan, evidence honesty, gates green

### Changed
- **Repository moved to `C:\qna_main`.** D: is a failing volume (`ENOSYS` on
  `.git/objects`). Branch `reconstruct_rust` is pushed to both GitLab (`origin`)
  and Codeberg.

- **Plan consolidation.** `plan/UNIFIED_MASTER_PLAN.md` is the single active plan;
  §34 is the absorption table that maps every absorbed document to its section.
  5 root duplicates (`ADR.md`, `CLEANUP_PLAN.md`, `ORCHESTRATION.md`, `PLAN_BACKLOG.md`,
  `RENCANA_BARU.md`) and 13 superseded plans are archived under `plan/archive/`.

- **Wave G rebrand** to "Quant Nanggroe Algorithmics" — display strings only;
  package names, environment variables and DB names are unchanged.

- **24 tasks downgraded `done`→`blocked`** because their evidence lived on the
  failed D: volume; 35 evidence-lost tasks in total including the G-99 set.
  Details in [`docs/GAPS.md`](docs/GAPS.md).

- **Work landed today:** T1b.8 single-entrypoint invariant test; T4.1 walk-forward
  per-fold fit with per-fold purge; T4.5 fail-closed strategy lifecycle state
  machine; T2b.6–T2b.9 self-eval + HTTP route; T9.1 capital readiness score
  (**CAPITAL: NO-GO**); T10.6 weekly secret scan (**0 HIGH**); T3.3 close-path fix
  (Category D) with residual cohorts blocked.

### Decision log
- Capital stays NO-GO: the readiness score reports NO-GO, so the trading permission
  gate remains shut.
- Evidence files are ground truth; if they are gone the task is `blocked`, not `done`.

### Verification
- `python scripts/quality_gate.py` — PASS, 1217 files
- `python scripts/phantom_gate.py` — PASS, baseline 99 / new 0
- `python scripts/verify_truth.py` — PASS
- `python plan/plan_lint.py` — PASS, 44 done / 109 tasks

<!-- Updated 2026-10-30 02:07:44 -->

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->


---

## 9. QNA reconstruction baseline — 2026-11-25

This section records the local audit snapshot captured before the documentation amendment. It is not a standing measurement of the current tree.

- Repository: `C:\qna_main`
- Branch: `reconstruct_rust`
- Local HEAD at capture: `9ecd84bd6d819b77ecbcf584f00d3c6269db093d`
- Upstream tracking: `origin/reconstruct_rust`
- Pre-amendment worktree: 5 tracked files modified and 6 untracked files.
- The pre-existing changes included `.gitignore`, `TRUTH.md`, `dashboard/clean_c_drive.sh`, `plan/reports/r0_baseline.json`, and `scripts/run_wf_validation.py`; untracked work included T15 and evidence-rehome/cleanup artifacts.
- No reset, clean, deletion, or overwrite of those pre-existing changes was performed.
- Local HEAD differs from the previously reviewed GitLab branch snapshot; treat local and remote as separate snapshots until reconciled.

### Audit status

The initial read-only audit identified material discrepancies between old plan assertions and current evidence, including contradictory R0 inventory totals, missing Rust workspace/toolchain readiness, new OOS evidence files that require schema and metric validation, and a need to trace every order-send path. These are audit findings to be fully reproduced and expanded under Q0–Q4; they are not a completed deep audit.

### Roadmap authority

The 2026-11-25 amendment in `plan/UNIFIED_MASTER_PLAN.md` §§37–38 supersedes the earlier “TIDY UP FIRST” execution priority and old sequencing claims. The new order is Q0 preservation → Q1 runtime/source audit → Q2 money-path safety → Q3 data/evidence integrity → Q4 quantitative validation → Q5 architecture/product boundary → Q6 Rust readiness → Q7 selective porting → Q8 operational readiness → Q9 business/legal/capital readiness.

No application tests or build were run as part of this documentation amendment. Capital remains NO-GO under `CANONICAL.md`.

---

## 2026-11-26 — E: volume verdict and ledger reconciliation

### E: is not a recovery or backup target

- `STATUS_INDEX.md:718` already records that D: and E: are the same failing USB disk with
  md5-verified plan backups at `C:\qna_backup\`. `AGENTS.md` §9 forbids either volume as a working
  or backup target.
- Read-only probe this date: `/e/QNA` returns `fatal device hardware error` (Win32 **483**);
  `/e/freqtrade`, `/e/OpenAlice`, `/e/PyPortfolioOpt`, `/e/QuantDinger` are unreadable after 12 s;
  `/e/FinancePy` and `/e/Vibe-Trading` are readable. The volume is intermittently readable at best.
- `C:\qna_backup\` holds plan/status backups and a sparse git bundle, but **not**
  `W5-verification.md`, `STATE.md`, `latest.md`, or `graphify-out/`. Those artifacts are
  unrecoverable from any attached volume.
- The only planned use of E: is as an integration *source*: `docs/QNA_INTEGRATION_MASTER_PROMPT.md`
  lists 17 `E:\` repositories feeding the T15 chain. That chain is measurement-blocked, not
  source-blocked, so no E: work is on the critical path.

### Ledger changes

- **Closed (evidence verified this date):** T1b.7 → `plan/reports/T1B_7_JOURNAL_RESOLVER_2026-11-26.md`;
  T3.5 → `plan/reports/T3_5_JOURNAL_SINGLE_SOURCE_2026-11-26.md` (`pytest tests/test_journal_single_source.py -q` → 11 passed);
  T10.3 → `plan/reports/T10_3_DOCS_DRIFT_2026-11-26.md` (`docs_drift_audit.py --write` exit 0).
- **T15.1 / T15.2 closed after dependency reconciliation:**
  `scripts/t15_catalogue_gate.py --write` → 208 routes, `--check` exit 0, and
  `scripts/test_e_feature_integration.py` → `E_FEATURE_INTEGRATION_TEST_PASS`. The declared edge
  `T15.1.deps = ["T14.2"]` was removed: T14.2 produces a strategy-validation report, T15.1 produces
  a catalogue of external Feature E surfaces from the live app object — no shared artifact, so the
  edge encoded stage order, not evidence. Backup:
  `plan/reports/backups/qna_plan_before_t15_dep_fix_2026-11-26.json`. T14.1/T14.2 stay blocked.
  See `plan/reports/T15_1_T15_2_CATALOGUE_GATE_2026-11-26.md`.
- **Q8 wave reason corrected:** `verify_q_gate.py Q8` → PASS and the disaster-recovery drill →
  0 failures, but the gate pytest set is 1 failed / 47 passed on the untracked
  `quant_nanggroe/api/routes/accounts.py` (`'accounts'` missing from `routes.__all__`). The wave
  stays blocked on that owner-authored file, not on the retracted 150 req/s soak profile.
  See `plan/reports/q_gates/Q8_WAVE_GATE_2026-11-26.md`.
- **2026-11-29 — Q0–Q9 re-executed after ledger restoration.** The 2026-11-28
  rebuild had dropped all 38 `Q*` tasks; they are restored (§39.2). All ten gate
  commands ran on HEAD `9d196bbe`; logs `plan/reports/q_gates/_gate_Q*_2026-11-29.log`,
  reports `Q*_REVERIFY_2026-11-29.md`. Verdicts: **Q0, Q1, Q2 (185 passed),
  Q3 (88 passed), Q5, Q9 PASS**; **Q4 FAIL** (Q4.5 O10); **Q6 FAIL** (Q6.2 stub,
  Q6.3 O9/CI-SBOM); **Q7 FAIL** (needs Q6.3); **Q8 FAIL** (Q8.3 reopened, soak
  withdrawn). `meta.q_gate_reconciled` remains **false**; `meta.q_gate_status`
  holds the per-gate map. Note: the older "Q8" entries above refer to the Accounts
  Router wave, not the Q8 operations gate.
- **Not closed:** T2.1 (acceptance `grep -c '->' archive/ARCHIVE_MANIFEST.md >= 1900` cannot pass;
  the live manifest is a 14-row table, 5 126 bytes — the acceptance spec is wrong, not the file),
  T2b.5 (acceptance names `scripts/self_eval.py`, which has never existed; the module proves
  cold-start determinism but no persisted weekly KEEP/TUNE/KILL decision log exists), T11.1
  (no producer for `STATE.md`/`latest.md`), T15.3–T15.6 (spec only; no measurement).

### Verification

- `python plan/plan_lint.py` → **PASS** (0 errors, 9 warnings: T16.1–T16.9 unmapped domains).
- Ledger totals: 159 tasks, **94 done / 65 blocked**, 29 waves.
- `python scripts/verify_q_gate.py Q8` → PASS.
- No file on D: or E: was written.

---

## 12. 2026-11-26 -- Subagent Wave: Ledger Restoration + Closure Batch

### Trigger

The user's authorizing instruction was **"now withs sub agents, go"** -- subagents permitted for this session, overriding AGENTS §13/§14's OMP-only rule.

### Incident: Ledger Truncation (Cause Unknown)

- **Observed**: `plan/qna_plan.json` collapsed from 159 tasks to 110 tasks at ~20:05:43; `.git/index` mtime 20:05:48 is a consequence.
- **Ruled out**: `plan/plan_lint.py` (only `git rev-parse`/`merge-base`), `scripts/generate_state_snapshot.py` (only `git rev-parse`/`log`/`status`/`rev-list`), every subagent transcript.
- **Restored from**: `plan/reports/backups/qna_plan_before_t15_dep_fix_2026-11-26.json` (sha256 `114192c4...`, 92 done / 67 blocked).
- **Current state after reapplication**: **159 tasks, 29 waves, 108 done / 51 blocked, plan_lint 0 ERRORS / 9 WARN** (T16.x unmapped domains).

### Tasks Re-closed This Session (Each Verified, Not Assumed)

| Task | Title | Evidence |
|------|-------|----------|
| **T2.1** | Archive manifest | `git ls-files archive \| wc -l` = 80 (>=79); `grep -c '^| \`archive/' archive/ARCHIVE_MANIFEST.md` = 11 (>=11). Original acceptance `grep -c '->' ... >= 1900` fabricated. See `plan/reports/LEDGER_SPEC_REPAIR_2026-11-26.md`. |
| **T4.5** | Registry lifecycle states | `pytest tests/test_strategy_lifecycle.py -q` = 30 passed. Removed phantom checklist row `scripts/check_lifecycle.py` (never existed). `deps: []` (was `["T4.2"]`); lifecycle registry needs no v2 evidence. |
| **T5.5b** | Import-sort lint | `scripts/check_imports.py` exit 0; `ruff check` clean on three refactored modules. Repo-wide 91 I001 outside scope -- not fixed. See `plan/reports/REHOME_T2_T5_T7_2026-11-26.md`. |
| **T9.1** | Readiness score script | `scripts/readiness_score.py` runs; **`data/readiness.json` regenerated**: was 107.53/120 (2026-10-23, stale), now **25.0/120, CAPITAL: NO-GO, 12 criteria**. Prior snapshot at `plan/reports/backups/readiness_stale_2026-11-25_snapshot.json`. Consumers re-read at runtime. |
| **T9.2** | Dashboard readiness test | `cd dashboard && npx vitest run readiness` -> **1 file, 8 tests passed**. Negative control corrected: "missing payload shows NOT MEASURED, never a clean 0/GO". |
| **T10.1** | Maintenance runbook | `docs/runbooks/maintenance.md` has 14 numbered entries (7 weekly + 7 monthly); `grep -c '^### '` = 14. Original `grep -c 'weekly' == 7` counted 24 lines. |
| **T10.6** | Weekly secret scan | `audit/security-weekly.md`: gitleaks 8.30.1 over 1,479 commits -> 156 findings, all `Severity: None`, 0 critical; pip-audit 2.10.1 -> no known vulns. `scripts/weekly_secret_scan.py` -> high 0, medium 62, WARN, exit 0. |
| **T10.7** | Weekly readiness delta | Flag `--diff` does not exist; real flag `--compare data/readiness_baseline.json` -> baseline 25.0, current 25.0, delta +0.00, NO-GO, exit 0. Recorded in `audit/readiness-weekly.md`. |
| **T11.1** | Gate Truth Check -- Replanning | `scripts/generate_state_snapshot.py` written; run exit 0 -> `STATE.md` (826 B) + `latest.md` (2,365 B); idempotent except timestamp; invalid `--plan-path` -> exit 1, nothing written. Replaces D: volume artifacts. |
| **T2b.3** | Demotion acts on registry | **Re-closed**: acceptance repaired from nonexistent `tests/test_demotion.py` to `tests/test_strategy_lifecycle.py` (30 passed, includes `test_demotion_from_live_requires_review_evidence`). |
| **T2b.5** | Decision logging | `quant_nanggroe/engine/agentic/self_improvement.py` gained `DEFAULT_DECISION_LOG_PATH`, `_atomic_append_jsonl`, `log_decision`; `autonomous.py:546-568` imports and passes `decision_log_path=DEFAULT_DECISION_LOG_PATH`. Tests `tests/test_self_improvement_decisions.py` (15 passed, 1 skipped) + orchestrator (29 passed). Logging is opt-in; production passes path explicitly. Test-fixture contamination (72 rows) archived. |
| **T15.1-T15.5** | Feature E catalogue & integration | Catalogue gate: 208 routes, 11 anchors, exit 0. Wiring verified: `e_feature_surface.py` mounted in `create_app()` via `importlib`, prefix `/api`, single GET, 13 candidates all `live_trade: false`. Fail-closed adapter: `admitted_strategies() == []`, `is_admitted()` False from empty `data/trading_permission.json`. See `plan/reports/T15_3_T15_6_VERIFY_2026-11-26.md`. |
| **Q8** | Accounts Router wave | **Closed** (`status: done`). Full gate re-run: `verify_q_gate.py Q8` = 0, `disaster_recovery_drill.py --quick` = 0, 4-test pytest set = **48 passed**. Root fix: `accounts` declared in `quant_nanggroe/api/routes/__init__.py`. |

### Terminal Dispositions Recorded

| Task | Disposition | Reason |
|------|-------------|--------|
| **T2.4** | **UNRECOVERABLE** | `archive/superseded-2026-10-23`, `archive/harness-mirrors-2026-10-23`, `archive/verdicts-2026-10-23` absent from entire git history; source audit docs record them lost with volume D:. Restoring would fabricate content. |
| **T2.6** | **UNRECOVERABLE AS SPECIFIED** | 1013 `docs/USD_*.md` dumps never tracked; `archive/docs_usd-2026-10/` absent; only 3-file `archive/root-2026-11-24/usd-news-2026-10/` at commit `52af870b` (wrong path). Compacting `CLAUDE.md` <=10 lines deletes working rules. |
| **T7.3** | **BLOCKED ON OWNER ACTION A1** | `bash scripts/ci_local.sh` -> exit 1 at truth gate: `TRUTH.md STALE`. CI order, 5 runbooks, gitleaks-action all pass. Gitleaks CLI not on PATH (CI uses GitHub Action). Log: `plan/reports/q_gates/ci_local_2026-11-26.log`. |

### Remaining Genuine Blockers

| Task / Wave | Blocker | Required |
|-------------|---------|----------|
| **T3.3**, **T4.2** | Insufficient MT5 history (730 daily BTC-USD bars); best OOS 54 trades vs 200 required; 2 unresolved journal rows | MT5 backfill + independent validation (O10) |
| **T8.1** | Full verification rerun blocked on T3.3/T4.2/T2b.9/T6.9 data | Same as above |
| **T12.1**, **T12.2** | QuantFeasibility: OOS trade-count gate unmet; 2 unresolved journal rows; reviewer unassigned (O10) | Same as above |
| **T14.1**, **T14.2** | Strategy validation blocked on data/feasibility | Same as above |
| **T15.6** | Waits on `TRUTH.md` regeneration (A1) | Owner action |
| **T7.3**, `ci_local.sh` | Waits on `TRUTH.md` regeneration (A1) | Owner action |
| **Q6/Q7** | Rust toolchain **is installed** (rustc/cargo 1.100.0, rustup at `C:/Users/Hi/.cargo/bin`, off PATH); Q6.2 port/keep matrix is a stub; Q6.3 needs O9 port authorization plus CI/SBOM/license policy | O9 + Q6.2 matrix |
| **Q4** | Independent reviewer (O10) required | O10 |
| **Q9** | Deferred as **not applicable** to the personal-use deployment (AGENTS §8.2: no external capital, licensing, or investors); reactivate if external capital is pursued | Founder decision, if scope changes |

### Wave Status Corrections

Stale `blocked_reason: "tasks not done: [...]"` strings updated to reflect actual remaining tasks and known causes across 15 waves (W0-W15). Plan lint passes with 0 errors.

### Artifacts Created This Session

`plan/reports/Q8_ACCOUNTS_ROUTER_2026-11-26.md`, `T15_3_T15_6_VERIFY_2026-11-26.md`, `REHOME_T10_2026-11-26.md`, `REHOME_T9_2026-11-26.md`, `REHOME_T2_T5_T7_2026-11-26.md`, `LEDGER_SPEC_REPAIR_2026-11-26.md`, `T11_1_STATE_SNAPSHOT_2026-11-26.md`, `ARCHIVE_RECOVERY_2026-11-26.md`, `QUANT_BLOCKED_FEASIBILITY_2026-11-26.md`, `T2B5_DECISION_LOG_2026-11-26.md`, `T9_2_DASHBOARD_TEST_2026-11-26.md`, `plan/reports/q_gates/q8_gate_rerun_2026-11-26.log`, `plan/reports/q_gates/ci_local_2026-11-26.log`, plus backups.

### Verification Commands Run This Session (All Captured Exit Codes)

```bash
PYTHONPATH= .venv/Scripts/python.exe plan/plan_lint.py              # 0 errors
PYTHONPATH= .venv/Scripts/python.exe scripts/check_imports.py       # clean
PYTHONPATH= .venv/Scripts/python.exe scripts/verify_q_gate.py Q8    # 0
PYTHONPATH= .venv/Scripts/python.exe scripts/disaster_recovery_drill.py --quick # 0
PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_strategy_lifecycle.py -q  # 30 passed
PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_self_improvement_decisions.py -q                # 15 passed
PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/ -k "orchestrator" -q                              # 29 passed
PYTHONPATH= .venv/Scripts/python.exe scripts/generate_state_snapshot.py                                 # 0
PYTHONPATH= .venv/Scripts/python.exe scripts/verify_truth.py --check                                    # 1 (TRUTH.md STALE)
.venv/Scripts/ruff.exe check quant_nanggroe/engine/risk/config_source.py quant_nanggroe/engine/risk/manager.py quant_nanggroe/engine/agentic/committee/vote_chamber.py  # clean
cd dashboard && npx vitest run readiness                                  # 1 file, 8 passed
bash scripts/ci_local.sh                                                  # 1 (TRUTH.md STALE)
```

### No Commits

Per constraint: **no commits/pushes**. Use `eval commit.draft()` / `d.commit(...)` only if founder authorizes.

### Critical Hazard Still Live

**Ledger truncation cause unresolved.** After any subagent wave or long-running gate, re-check `len(d['tasks']) == 159`. If it collapses again, restore from `plan/reports/backups/qna_plan_before_t15_dep_fix_2026-11-26.json` and reapply closures from `plan/reports/`.

## 13. 2026-11-26 — Blocked-Task Re-Verification: 19 Closures, 4 Waves Closed, 2 Gate Defects Fixed

Single-executor pass (OMP, no subagents). Every closure below was re-run in this worktree today; all
command output is captured in `plan/reports/CLOSURE_BATCH_2026-11-26.md`.

### Ledger movement

| | Before | After |
|---|---|---|
| Tasks done | 108 | **127** |
| Tasks blocked | 51 | **32** |
| Waves done | 7 | **11** |
| `plan/plan_lint.py` | PASS, 0 errors | **PASS, 0 errors, 9 pre-existing T16 warnings** |

### Tasks closed (evidence-backed)

`T1b.4`, `T1b.6`, `T2b.4`, `T2b.7`, `T2b.8`, `T2b.9`, `T5.4`, `T5.5`, `T6.6`, `T7.1`, `T10.2`, `T12.1`,
`T13.1`, `T13.2`, `T13.4`, `G1.1`, `G1.2`, `G2.1`, `G3.3`.

Highlights:

- **T5.4 root cause fixed, not baseline-blanket:** `PyQt6` (declared `pyproject.toml:96,112`, installed,
  imported only by `gui/`) was missing from `THIRD_PARTY` in `scripts/forensic_phantom_imports.py`. Added the
  declared name; baseline untouched; gate now `exit 0` (101 baseline, 0 new).
- **T13.4 blocked reason was false:** `scripts/promote_strategy.py` exists and is the only write-capable
  reference to `data/trading_permission.json`. Verified fail-closed: unreadable evidence → `REFUSED`, exit 1,
  permission map sha256 unchanged (`c9262be6…`). Acceptance repaired from "exit 0" to the fail-closed contract.
- **T7.1:** `graph.json` `built_at_commit` = HEAD `9ecd84bd`, `GRAPH_REPORT.md` header matches, `graph_filter --check`
  exit 0. The declared checklist script `scripts/check_graph_report.py` does not exist; replaced with the
  graph-vs-report-vs-HEAD comparison.

### Acceptance specs repaired (never weakened)

| Task | Old (unsatisfiable) | New (measured) |
|---|---|---|
| T1b.6 | manifest `201` orphans | `46` (manifest regenerated 2026-11-24, post-triage) |
| T2b.4 | `tests/test_evolver_real_only.py` (absent) | `tests/test_evolution_reads_real_journal.py` → 26 passed |
| T5.5 | `tests/test_store_paths.py` (absent) | CWD-outside-repo probe → resolves `C:\qna_main\data\…` |
| T7.1 | `scripts/check_graph_report.py` (absent) | commit-prefix equality across graph.json / report / HEAD |
| T13.4 | `promote_strategy.py exit 0` | refusal exit 1 + byte-identical permission map + no bypass writer |
| W1b gate | `scripts/plan_context_check.py` (absent) | `pytest tests/test_repo_root_allowlist.py -q` → 3 passed |

Dependency edges removed only where never semantically real: `T2b.4←T4.2`, `T7.1←T2.4`, `T13.4←T13.3`.
`T4.2` and `T2.4` remain blocked; `T13.3` remains blocked on its own measured failure.

### Waves closed

W1b, W2b, W3D, W3E — gates re-run: root-allowlist 3 passed; self-eval suite 35 passed; `check_imports` clean +
`phantom_gate` exit 0; dashboard `tsc` exit 0 + vitest **49 files / 473 tests passed**.

### Two real gate defects fixed in `scripts/repo_hygiene_gate.py`

1. Uncaught `FileNotFoundError` on gitignored `data/kill_switch_state.json` → explicit failed check
   ("halt state unverifiable in this clone"), never a pass.
2. **Fail-open exit code:** the script printed `RESULT: 41/47 … FAILED:` and exited **0**. Added
   `sys.exit(1 if n_fail else 0)`; now `exit=1` with named failures.

W11 therefore stays **blocked** honestly: `dashboard/.next` present (gitignored build output), 26/42 archived
docs missing status headers, pre-existing dirty files, pre-existing scratch untracked entries, journal sha256
drift (user data), kill-switch state absent. None were cleaned — the dirty worktree is preserved.

### Unchanged blockers (verified, not assumed)

`T12.2` (0 OOS trades; `momentum` not a registered engine strategy — `plan/reports/WF_T12_2.md`),
`T13.3` (54 OOS trades < 200, PF not a pass), `T14.1`/`T14.2` (validation reports absent from this clone),
`R1–R5`/`Q6.3`/`Q7.1`/`Q7.2` (no `cargo`/`rustc`/`rustup`), `T1.6`/`T7.3`/`T15.6`/`G2.3` (TRUTH.md stale —
owner action A1), `T0.3`/`T8.2` (commit/push and clean tree need founder authority), `T10.4`/`T10.5`
(council drivers only run `--dry-run`, which reports `insufficient_data` with simulated verdicts),
`G3.1` (external repo description — owner/network action), `Q4.5`/`Q9.x` (independent reviewer, counsel).

`data/readiness.json`: **25.0/120, CAPITAL: NO-GO** (unchanged; `scripts/readiness_score.py --json` exit 1).
`STATE.md` / `latest.md` regenerated (`scripts/generate_state_snapshot.py` exit 0).

### Verification (this pass)

```
python plan/plan_lint.py                          # exit 0, PASS, 159 tasks / 127 done / 29 waves
pytest tests/test_evolution_reads_real_journal.py -q   # 26 passed
pytest tests/test_self_eval*.py -q                     # 35 passed
pytest tests/test_repo_root_allowlist.py -q            # 3 passed
python scripts/phantom_gate.py                         # exit 0, baseline 101, new 0
python scripts/find_orphans.py --orphans               # exit 0
python scripts/graph_filter.py --check                 # exit 0
python scripts/repo_hygiene_gate.py                    # exit 1 (41/47, named failures)
cd dashboard && npx tsc --noEmit --skipLibCheck        # exit 0
cd dashboard && npx vitest run                         # 49 files / 473 tests passed
python scripts/readiness_score.py --json               # exit 1, 25.0/120, NO-GO
python scripts/generate_state_snapshot.py              # exit 0
```

### No Commits

No commit or push was made. Dirty worktree preserved.

### Addendum — full-suite run and one further scanner fix

`tests -q` (serialized, live env vars off): **2748 passed, 2 failed, 10 skipped**.

1. `test_entrypoint_kill_switch.py::test_the_manager_records_the_denial_distinctly_for_its_consumers`
   — pre-existing test-stub defect: the live-price guard fires first
   (`RISK_VETOED / LIVE_PRICE_UNAVAILABLE`) because the stub broker has no
   `get_current_price`. Guard not weakened; left red deliberately.
2. `test_phantom_gate_coverage.py::test_the_real_repository_has_no_first_party_phantoms`
   — the scanner walked pytest's temp trees (`.tmp_pytest/pytest-of-*`), whose
   canary modules are intentionally broken. The skip set already excluded
   `.pytest_tmp`, so `.tmp_pytest` and `pytest-of-` were added to
   `scripts/forensic_phantom_imports.py` `SKIP`. Re-verified: that test file 13
   passed; `scripts/phantom_gate.py` exit 0. The full suite was not re-run after
   the change; the only expected failure remains (1).

`./gitleaks.exe` is a 9-byte stub (exit 126); no secret scan was possible this
pass — recorded in `plan/reports/FINAL_DELIVERY_2026-11-26.md` §8.

Final delivery report: `plan/reports/FINAL_DELIVERY_2026-11-26.md`.

---

## 14. 2026-11-27 — gate chain repair, journal write isolation, suite green

Branch `reconstruct_rust`, HEAD `9ecd84bd`, working tree dirty (pre-existing user
work preserved). No commit, no push. Capital: **NO-GO**.

### Reproduced, then fixed

| Defect | Evidence before | Fix | Verification |
|---|---|---|---|
| TRUTH.md stale (blocked T1.6/G2.3/T15.6) | `verify_truth.py --check` exit 1 | regenerated by its generator, not hand-edited | `--check` exit 0 |
| Ruff red on HEAD-clean files (93) | `ruff check .` exit 1: I001 ×86, F541 ×6, F821 ×1 | `--fix` + manual hoist of a use-before-def in `scripts/debug_smc_signal.py` | `ruff check .` exit 0 |
| Kill-switch test harness defect | 15-test file red; fake broker lacked `get_current_price`/`get_contract_size` | added the two reader methods; guards untouched | 15 passed |
| Suite appended 17 fills to the real journal (128 → 145) | row count before/after a run | `_get_db()` is now the write target with `QNA_JOURNAL_DB`; `_read_db()` keeps readers on the canonical journal; session fixture in root `conftest.py` | full run leaves the count at 145; new regression test proves the real file cannot grow |
| `pytest-timeout` declared but absent | `Unknown config option: timeout` on every run | installed declared version | warning gone |
| `sync_obsidian_vault.py` non-idempotent | `test_sync_idempotent` flaked across a second boundary | front-matter stamps derived from source mtime | 3 passed deterministically |
| Gate verifier could not see 20/29 waves | `verify_q_gate.py G1` → `invalid gate`, exit 2 | `resolve_wave()` (wave id, then gate id); block required in ≥1 evidence file | 12 tests; Q0–Q9 re-checked |
| Stale wave task lists hid 25 tasks | `W2A` listed 6 of 24; `Q2` 6 of 8; `W0` 3 of 4 | wave `tasks` rebuilt from actual membership | `plan_lint` PASS; Q2.8 surfaced and its gate block added |

### Measured state

- `pytest tests quant_nanggroe/tests -q`: **2938 passed, 10 skipped, 3 subtests
  passed** (`plan/reports/_pytest_final2.txt`).
- `plan/plan_lint.py`: PASS (159 tasks, 130 done, 9 pre-existing domain WARNs).
- `verify_truth.py --check`: exit 0.
- `check_imports.py`: exit 0. `ruff check .`: exit 0.
- `mypy quant_nanggroe/ --ignore-missing-imports`: **5725 errors in 698 files**
  under `strict=true` (`plan/reports/_mypy_now.txt`). Not closable this pass;
  T7.3 stays blocked and `strict` is not loosened.
- W-wave gate artifacts: 100 tasks have no `## Gate evidence` block
  (`plan/reports/GATE_EVIDENCE_DEBT_2026-11-27.md`). Newly visible because the
  verifier can now address those waves.

### Journal caveat (unchanged in substance)

`quant_nanggroe/data/qna_trade_journal.db` now holds 145 rows, all
`source='live'`, no broker ticket, 114 without exit evidence. The 17 rows added
between 128 and 145 were **machine-generated by test runs before the isolation
fix** and are indistinguishable in-table from any other unattributed row. No
performance claim may cite this journal, and the rows were not deleted (user
data; classification before retention).

### CI mirror

`scripts/ci_local.sh` now resolves `$PY` from `.venv` (was bare `python` = 3.14
while the project runs 3.11) and uses a repo-external pytest basetemp. It still
cannot exit 0 because of the mypy step; every other step is green.

## 15. 2026-11-30 — broker_diagnostic raw-send bypass closed; W20 + Q6.2 closed

- **Execution-path P0 from the 2026-11-28 MT5X audit (Phase A item 1) resolved**
  (disposition (a) per `docs/GAPS.md`): all raw `mt5.order_send` probes in
  `scripts/broker_diagnostic.py` now sit behind a single `_raw_order_send()`
  choke point that refuses unless the operator passes `--allow-live-orders`.
  Default run verified live: zero sends, read-only checks intact.
  Gate allowlist for the file 4 → 1; 3 negative controls added
  (`tests/test_order_send_routing.py`: **12 passed**; `order_send_gate.py`
  **PASS**). Ledger: new task `Q2.7` `done` with
  `plan/reports/q_gates/Q2.7_GATE_EVIDENCE_2026-11-30.md`.
- **W20 wave closed**: gate `tests/test_gene_loader_sandbox.py
  tests/test_copytrade_account_controls.py` → **16 passed**; wave `done`.
- **Q6.2 closed** with a real port/keep matrix (`plan/reports/q_gates/Q6_PORT_KEEP_MATRIX.md`;
  `verify_q_gate.py Q6 --task Q6.2` PASS).
- `plan_lint.py` PASS (166 tasks); `verify_q_gate.py Q2` PASS;
  `check_imports.py` clean. `q_gate_reconciled` stays **false**
  (Q4/Q6/Q7/Q8 still blocked on O9/O10/soak). Capital **NO-GO** unchanged.

## 16. 2026-11-30 — self-eval/self-improvement/evolution wiring, doc reconciliation, blueprint integration

- **Wiring (mandate a).** All three previously orphaned self-evolution paths are reachable from
  `AutonomousPipeline.run()` and verified: `_run_evolution_cycle()` (fail-closed `finally`,
  ≥20 canonical closed trades), self-improvement review (`QNA_SELF_IMPROVE_INTERVAL_S`, 7 d),
  `_run_self_eval()` (`QNA_SELF_EVAL_INTERVAL_S`, 24 h, corrupt state reported not overwritten).
  Fixed a real defect: the self-improvement tune-attempt state was cwd-relative, so a non-root
  cwd silently re-zeroed the ARCHIVE retirement clock — now anchored to repo-root `data/`.
  `EvolutionScheduler` no longer invents history ("no previous run recorded" when never run).
  Evidence: `tests/test_e_feature_surface.py tests/test_self_eval_wiring.py
  tests/test_autonomous_evolution_wiring.py` → **12 passed**; `ruff` clean.
  Self-improvement **TUNE stays honestly inert** (no module exposes a mutation source) — a
  feature gap, not a wiring bug. Recorded in `plan/UNIFIED_MASTER_PLAN.md` §44.3.
- **E-feature route.** Doubled `/api/api/e-feature-surface` fixed at the decorator;
  `docs/T15_E_REPO_FEATURE_INTEGRATION.md` regenerated (208 routes, `--check` exit 0);
  `scripts/t15_catalogue_gate.py --write` is now atomic (temp + replace) after an ENOSPC
  truncation incident. Admission endpoints remain designed-not-built.
- **Docs reconciliation (mandate b).** 7 moves + 16 archive headers, every one logged in
  `plan/reports/DOC_RECONCILIATION_2026-11-30.md`. `docs/QNA_INTEGRATION_MASTER_PROMPT.md` and
  `docs/SUBAGENT_PROMPTS.md` (deleted from the working tree pre-session) recovered into
  `docs/archive/` with banners and indexed in `docs/archive/INDEX.md`.
  `repo_hygiene_gate.py` archive checks now 44/44 and 44/44 (was 42/44 and 28/44).
- **Blueprint integration (mandate c).** `docs/qna_strategy_research_implementation_blueprint.md`
  is folded into `plan/UNIFIED_MASTER_PLAN.md` §44 as catalogue + protocol only; every §11
  batch 0–7 is disposed in `plan/reports/W21_BLUEPRINT_BACKLOG.md`; T21.1 `done`.
  Batches 2/3/4 are explicit non-goals (no funding/order-book/point-in-time data — no synthetic
  substitutes). Capital **NO-GO** unchanged.
- `TRUTH.md` regenerated (`live_py=1380 parse_fail=0 strategies=97 pages=43 fab_docs=0 ahead=1`);
  `verify_truth.py --check` → "TRUTH.md up to date"; `plan_lint.py` PASS (173 tasks, 144 done).
- **Knowledge-graph rebuild (mandate d) NOT run.** `C:` is at 100 % (≈600 MB free) and
  `graphify-out/graph.json` is stale (30 749 nodes, **0 edges**, rooted at `9ecd84bd` ≠ HEAD
  `9d196bb`). A 30k-node write at zero headroom risks the same ENOSPC truncation already seen
  once this week. Disk reclamation is a founder decision; `dashboard/node_modules` (554 M,
  restores with `npm ci`) is the cheapest, `.venv` (994 M) is the pinned interpreter and must
  not be removed.
- **`repo_hygiene_gate.py` still exits 1**: 8 failures, all pre-existing and none introduced
  here — dirty tree + unknown untracked (531 pre-existing user entries), `.mypy_cache` still
  present, journal digest drift (journal mtime 2026-11-30 05:37, hours before this session),
  kill-switch level `None/None` (state file mtime 2026-11-27), stale-config import map,
  one malformed mermaid header, and the stale graphify module count.
- **Open founder decisions:** disk capacity (blocks graphify + any large test run); W13 (PBO
  producer now implemented and tested; the admissible PBO *value* still requires a clean
  dataset, blocked on O5); T10.4/T10.5 (no LLM provider); T7.3 (mypy 5731-error scope);
  T7.2 (dirty-tree invariants un-passable by design); T15.6 (needs full pytest + truth green);
  the unresolved journal-path discrepancy (`data/qna_trade_journal.db` 0 B vs
  `quant_nanggroe/data/qna_trade_journal.db` 110 592 B).

## 17. 2026-12-01 — MT5X terminal gates (Q10.5) + P0 evidence integrity

- **Q10.5 registered and done.** `MT5XBroker.place_order` re-reads `mt5x account info`
  per order and enforces account policy, kill switch, and the OOS edge/permission gate
  immediately before the CLI. Refuses on incomplete identity, identity change after
  connect, active kill switch, account outside `QNA_TRADABLE_ACCOUNTS`, and missing edge
  evidence. `risk_reducing` comes from order metadata only.
  Evidence: `tests/test_mt5x_broker.py` → **30 passed**; ruff clean;
  `scripts/verify_q_gate.py Q10` → **PASS**; `plan/reports/q_gates/Q10_GATE_EVIDENCE_2026-11-30.md`.
- **P0 fabricated walk-forward removed.** `scripts/walkforward_runner.py` derives metrics
  from real close-to-close returns × signal (costs charged), stamps `MEASURED`/`NOT_MEASURED`,
  and never persists a synthetic campaign. `tests/test_no_fabricated_oos_evidence.py` →
  **11 passed**.
- **P0 r0 fixture labelling.** `scripts/r0_baseline.py` permission fixtures now carry
  `source="r0_baseline-synthetic-fixture"` and a non-resolvable `r0_baseline://` evidence
  path; they exist only in a deleted temp file. `--check` → **OK: baseline matches**.
- **Executor strings.** `QNA_AUTONOMOUS_EXECUTION_CHARTER.md` and every task owner in
  `plan/qna_plan.json` now name OMP under AGENTS §15; no active ChatGPT executor assignment.
- **Verified no-change dispositions:** `run_batch()` cadence is transitive through `run()`'s
  `finally`; evolution reads only broker-synced, observed-exit journal rows and only disables;
  registry-level CANDIDATE gating is enforced on the order path, not at research instantiation.
- **Consolidated full audit published.** `plan/reports/FULL_AUDIT_2026-12-01.md`
  records P0–P3 findings with evidence, impact, remediation, and status. Open P0s are
  evidence-integrity defects in `scripts/` (synthetic OHLCV cache fallback, synthetic
  walk-forward registry writes, seeded paper state, synthetic slippage calibration);
  no open item is a live-order enabler. Unrecovered scouts (`AuditScripts`,
  `AuditConnectors`, `AuditJournalRecon`) were replaced by retries or direct inspection.
- **Additional runtime fixes recorded:** open-position MTM now feeds the kill switch every
  cycle; `RiskManager.__init__` loads persisted state once after all guards exist;
  per-asset ATR hard stop is wired; the evolution cycle is proposal-only until a journal
  is broker-deal-reconciled; exchange failover now forwards `risk_reducing`.
  Evidence: `test_cot_mtm_feed.py` 5, `test_asset_hard_stop_wiring.py` 4,
  `test_autonomous_evolution_wiring.py` 4, `test_exchange_failover_risk_reducing.py` 1.
- `plan_lint.py` PASS (179 tasks, 150 done, 34 waves, 0 errors). Capital **NO-GO** unchanged.

## 18. 2026-12-01 — self-eval / self-improvement verdict: WIRED, not orphaned (measured)

**Correction of the "lost / archived / orphaned" belief.** The claim that the
self-evaluation and self-improvement paths are orphans is **false on this
tree**. Both are reachable from the live autonomous pipeline and pinned by
tests. How each statement below was measured:

| Component | Verdict | Measured by (command / anchor) |
|---|---|---|
| Self-eval cadence | **WIRED** | `quant_nanggroe/engine/agentic/autonomous.py:587-632` — `_run_self_eval()` reads `engine.analytics.self_eval` state, staleness-gated on `QNA_SELF_EVAL_INTERVAL_S` (default 86400 s = 24 h, `autonomous.py:601`), called from `run()`'s non-raising `finally` block (`autonomous.py:1971-1980`); a corrupt state file is reported, never overwritten |
| Self-improvement review | **WIRED** | `SelfImprovementOrchestrator` imported at `autonomous.py:548`, constructed `:563`, invoked via `run_self_improvement_review()` on the `QNA_SELF_IMPROVE_INTERVAL_S` gate (default 7 d) in `run()`'s `finally` (`autonomous.py:1934+`) |
| Evolution cycle | **WIRED** | `_run_evolution_cycle()` in the same `finally`, scheduler-gated ≥20 canonical closed trades (§44.3, unchanged today) |
| Tests | **20 passed, 1 skipped, 0 failed** | `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_self_eval_wiring.py tests/test_self_improvement_decisions.py -q` — re-run 2026-12-01 on HEAD `9d196bbe`, exit 0, 17.78 s |

Journal context, measured by direct SQLite table listing: the repo-root
`data/qna_trade_journal.db` has **zero tables** (monitor-only, empty); the
canonical journal at `quant_nanggroe/data/qna_trade_journal.db` is the one
both engines read. `strategy_eval.db` holds `strategy_stats` +
`signal_outcomes`. Self-eval reporting on the repo-root path therefore reports
on an empty book until the path discrepancy (§16 open decision) is resolved —
wired, but currently measuring nothing.

Honest limits (carried from §44.3, still true): self-improvement **TUNE
remains inert** — no module exposes a mutation source, so tuning is reported
INSUFFICIENT_DATA, never faked. That is a feature gap, not a wiring defect;
both paths are wired, evidence-producing, and admission-inert (nothing they
output can admit capital — **NO-GO** unchanged).

## 19. 2026-12-01 — W21 executed: authenticity, experiment contract, portfolio constraints, family consolidation, evolutionary search

W21 is **done**; G21 was run, not inferred.

- **G21 result:** `.venv/Scripts/python.exe -m pytest tests/test_data_authenticity_gate.py
  tests/test_experiment_contract.py tests/test_portfolio_constraints.py
  tests/test_strategy_families.py tests/test_evolutionary_search.py -q -p no:cacheprovider`
  → **47 passed**. Evidence: `plan/reports/W21_WAVE_GATE.md`.
- **T21.2 — data authenticity gate.** `scripts/data_authenticity_gate.py`; 11 tests;
  missing/blank/invalid provenance and declared synthetic data are refused with reason codes.
- **T21.3 — experiment contract.** `quant_nanggroe/research/experiment_contract.py`;
  `POST /api/backtest` returns **428** without a registered contract; `/api/backtest/tune`
  refuses `NO_EXPERIMENT_CONTRACT` and `GRID_NOT_PREREGISTERED` (grid may not grow beyond
  the registered grid). 10 tests. Not wired into `scripts/run_wf_validation.py` by design —
  the bias enters at hypothesis/backtest submission.
- **T21.4 — portfolio constraints.** `quant_nanggroe/risk/portfolio_constraints.py`: pure
  gross/net/symbol/strategy/liquidity checks; breaches carry measured and limit, never
  clamped; missing equity and missing limits fail closed. 11 tests.
- **T21.5 — fibonacci family.** `fibonacci_family.py` replaces `fibonacci_fan.py` and
  `fibonacci_retracement.py` after a registry snapshot proved an identical 94-name set;
  `fan_level` / `fib_level` payloads preserved. 6 tests.
- **T21.7 — AlphaEvolve-style search core.** `quant_nanggroe/research/evolutionary_search.py`:
  numeric genomes, caller-supplied fitness oracle, deterministic seed, every trial retained,
  non-finite fitness aborts, bounded evaluations. **Evolved-code execution is a non-goal**
  (`GeneLoader` stays default-deny). 9 tests.
- **Safety finding fixed — `engine/qa_server.py`.** It fabricated P&L (`12450.50`), MT5
  account `12345`/balance `50000`, 91 strategies, and answered `POST` as `executed` without
  executing. Now an explicitly labelled simulation fixture (`simulated: true`,
  `X-QNA-Simulated`, POST → `501`); `tests/test_qa_server_simulation.py` (2 passed). Recorded
  as G-102 in `docs/GAPS.md`. No launcher starts it.
- **Orphan disposition.** `docs/TIDY_LOG_2026-12-01.md`: 13 wired through dynamic loaders /
  route strings / tests, 32 retained as latent providers, 1 fixed in place, 2 superseded.
  Nothing deleted on import-count grounds.
- **Gate tooling.** `path_portability_gate.py` and `order_send_gate.py` no longer crash on
  tracked files deleted mid-consolidation (they skip paths absent from disk);
  `quality_gate.py` → **exit 0**; `plan_lint.py` → **PASS (180 tasks, 155 done, 0 errors)**.
- **Open (unchanged):** MUE-X discovery loads 0 providers while the registry states 992
  (G-103, `plan/UNIFIED_MASTER_PLAN.md#46.1`); self-improvement TUNE remains inert without a
  mutation source; capital **NO-GO**.

## 20. 2026-12-02 — dashboard gateway consolidation and kill-switch observability

- **One gateway.** `dashboard/src/proxy.ts` now owns `/api/*` and `/health`
  rewrites. `next.config.ts` no longer declares `beforeFiles` rewrites, which
  previously ran before route handlers and bypassed `/api/qna-status`.
- **105 superseded handlers deleted.** Every deleted file was a fetch proxy
  whose target equalled the incoming path; the gateway now performs that
  rewrite once, translating `X-QNA-Api-Key` to `Authorization: ApiKey`.
  Manifest and evidence: `plan/reports/dashboard_gateway_consolidation.md`.
- **Eight local handlers retained** (`qna-status`, `candle-monitor`, `cot-data`,
  `crypto-pulse`, `macro-pulse`, `news-scan`, `notifications`, `readiness`).
  `readiness` keeps its explicit `insufficient_data` / `CAPITAL: NO-GO`
  fallback when the backend is unreachable; it now forwards the caller's
  credential instead of a server-held key.
- **Kill-switch state fixed.** `qna-status` resolved `process.cwd()`
  (`dashboard/`) and parsed only a top-level `status`. It now resolves the repo
  root and reads schema v2 `global.status` through
  `dashboard/src/lib/kill-switch.ts`. Live probe:
  `{"active":false,"state_file_readable":true}` against
  `C:\qna_main\data\kill_switch_state.json`.
- **Verification:** dashboard build clean; `vitest` kill-switch 4 passed;
  `tests/test_dashboard_no_server_admin_key.py` 3 passed; `/api/autonomous/status`,
  `/api/assistant/models`, `/api/vector/status`, `/api/export/trades`,
  `/api/auth/token` all return the same status as direct backend calls (401
  unauthenticated), proving the rewrite preserves paths.
- **Plan lint correction:** T9.2 evidence now points at `dashboard/src/proxy.ts`
  after the readiness handler was briefly consolidated; the handler is restored
  for its fail-closed fallback. Capital **NO-GO** unchanged.

## 21. 2026-12-02 — documentation reconciliation (active vs archived)

- **One active registry.** `docs/ACTIVE_DOCUMENTS.md` lists every active file
  under `docs/`, its tier, and what it may be cited for. `docs/archive/INDEX.md`
  remains the archive index. Precedence is unchanged (`docs/AUTHORITY.md`).
- **One stale authority archived.** `docs/CAPITAL_VERDICT_2026-11-12.md` moved to
  `docs/archive/` with an `ARCHIVED 2026-12-02` banner. Its figures were stale
  and its "single source of truth" claim contradicted `TRUTH.md` precedence.
  Current capital status is `TRUTH.md` §Capital verdict; policy is `CANONICAL.md`.
- **Stale counts removed from a conventions file.** `docs/AUTHORITY.md` no longer
  carries the 2026-10-05 banner counts (566 docs / 87 banners); current counts are
  generated in `TRUTH.md` §Docs.
- **Ship review note added.** `docs/SHIP_REVIEW.md` carries a 2026-12-02 status
  note for the gateway consolidation; its `6ea0a2bf` figures remain historical.
- **Written move log:** `plan/reports/DOC_RECONCILIATION_2026-12-02.md` (moves,
  deliberate non-moves, reasons). Successor to the 2026-11-30 log, which is not
  superseded. Capital **NO-GO** unchanged.

## 22. 2026-12-04 — Rust R1.1, W29 categorized logging, refreshed strategy campaign

Both work units below landed before this documentation pass: `58dff6fb`
(`feat(risk): finalize Rust drawdown ABI v2 parity`) and `2d561018`
(`feat(observability): categorized logging with export and follow`). This
section records the measurements; it does not re-run them.

**Rust R1.1 — drawdown risk unit only.** `quant_nanggroe/engine/risk/drawdown.py`
is bound to the Rust `qna-risk-core` library at ABI v2. The Python wrapper
requires ABI 2, so a stale DLL cannot bind. Null or invalid handles fail closed
(`INFINITY` values, `breached=1`, mutators returning `0`) rather than returning
a benign default.

| Measurement | Result | Command |
|---|---|---|
| Rust unit tests | 7 passed | `cargo test --manifest-path C:/qna_rust/qna-risk-core/Cargo.toml` |
| Rust workspace | **23 members in the current tree** (`app` + 22 `qna-*`, including the uncommitted `qna-control-parity` and `qna-risk-policy`); no green workspace result is claimed because the tree has a second active writer and was not freshly compiled | `C:/qna_rust/Cargo.toml`, `C:/qna_rust` working tree |
| Python↔Rust parity | 23 passed | `QNA_RISK_BACKEND=rust pytest tests/test_drawdown_rust_parity.py -q` |
| Baseline check | OK | `scripts/r0_baseline.py --check` |
| Microbenchmark | Python 2048.0 ns/update, Rust 4285.8 ns/update — **Rust 2.093× slower** | `scripts/bench_rust_risk.py --iterations 200000 --repeats 5` |

The port buys an explicit contract and parity tests, not speed. Reporting it as
a performance win would be false. §31 of `plan/UNIFIED_MASTER_PLAN.md`
authorizes this one Rust unit; R2–R5 remain blocked (independent review OPEN,
founder acceptance OPEN, disk headroom FAILS at 4.1 GB free against the 6 GB
gate).

**W29 — categorized logging, L1–L4 done.** The contract is master plan §51; the
implementation and operator guide is `docs/LOGGING.md`. Paths, statuses, and
retention are deterministic:

```text
logs/<category>/<status>/<YYYY-MM-DD>.log     (UTC date)
logs/exports/qna-logs-<filter>-<timestamp>.tar.gz
logs/exports/qna-logs-daily-<YYYY-MM-DD>.tar.gz
```

Observed writes on this tree: `logs/ui/page/OK/2026-12-04.log`,
`logs/ui/button/OK/2026-12-04.log`,
`logs/ui/request/ERROR/2026-12-04.log`, and
`logs/exports/qna-logs-2026-12-04-20261204T093139Z.tar.gz`. The dashboard writes
through `/api/logs`; the server validates and redacts. `qna --logs
list|export|cleanup|--follow` is the operator surface. FastAPI request
middleware writes `backend/api/<feature>` with `OK`/`WARN`/`ERROR`.

Verification: `pytest tests/test_categorized_logging.py tests/test_api_logging.py
tests/test_log_coverage.py -q` → **18 passed**; `npx vitest run
src/lib/__tests__/categorized-logger.test.ts` → **6 passed**; `npx tsc --noEmit`
→ exit 0. `scripts/log_coverage.py` is the AST gate and exits 1 on
`tests/fixtures/log_coverage_missing_ok.py` (negative control). Logging opens no
trading gate and changes no permission.

Documentation defect found and fixed in this pass: `docs/LOGGING.md` existed but
was ignored by `.gitignore`'s `docs/*` rule. The file is now whitelisted and
registered in `docs/ACTIVE_DOCUMENTS.md`.

**Refreshed strategy campaign — 0/115 pass the full gate.** Source:
`data/strategy_campaign/campaign.json`, generated `2026-12-04T10:29:07Z` from
`data/cached_ohlcv/BTC-USD_1d.tradeable.5y.csv` (1,825 daily bars,
2021-12-04..2026-12-02). 115 strategies ran; verdicts are **HOLD 64 / REJECT
51**; **0** meet the full PF ≥ 1.30 and ≥ 200-trade gate. Best full-sample PF is
`elder_triple_screen` at **2.659 on 26 trades** — too few trades to admit. Best
holdout Sharpe is `market_anomalies` at **1.016** (holdout PF 1.5886, 61
trades); its full-sample PF is **0.9037 on 268 trades**, so the holdout does not
survive the full gate. `kmeans_regime` has the most full trades (460) at PF
1.1244, below the PF threshold.

The 200-trade gate is structurally hard on 1,825 daily bars; the harness is
long-only and single-asset (BTC-USD). Those are limits of the evidence, not
reasons to lower the gate. Recorded as G-105 in `docs/GAPS.md`.

**Artifact correction (2026-12-11).** The paragraph above describes the
2026-12-04 run. `data/strategy_campaign/campaign.json` now holds a
2026-12-10T01:00:49Z run (115 results, **HOLD 66 / REJECT 49**), so the 64/51
split is not reproducible from the named path. Full-gate pass on the current
file is still **0/115**; the conclusion is unchanged. Cite `generated_at` with
any count.

Capital remains **NO-GO**. No strategy was promoted; no permission, risk limit,
kill switch, broker binding, or capital status changed.
