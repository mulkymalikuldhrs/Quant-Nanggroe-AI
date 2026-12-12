> **TIER 4 — register of gaps; every entry states its evidence. Not a source of truth — a map to one.**

# Quant Nanggroe Algorithmics — 2026-11-24 — additional evidence-lost tasks (24 tasks, 28 paths)

After consolidating to `plan/UNIFIED_MASTER_PLAN.md` and running `plan_lint.py`,
24 more `done` tasks were found to reference evidence paths that do not exist in
`C:\qna_main` (D: drive corruption; `audit-2026-10-23/*`, `archive/*-2026-10-23/*`,
`data/oos_evidence/`, `graphify-out/`, `docs/*` files from Wave D/E/F, and the
Obsidian vault at `D:/Obsidian/_autonomous-core/`). All were downgraded to
`blocked` with `blocked_reason` set and the lost paths moved to `evidence_lost`.

**Affected task IDs (one line, 2026-11-24):**
T1b.4, T1b.6, T1b.7, T2.1, T2.6, T4.2, T2b.5, T7.1, T7.3, T9.2, T10.1, T10.3,
T10.4, T10.5, T10.7, T11.1, T14.1, T14.2, T15.1, T15.2, T15.3, T15.4, T15.5,
T15.6

**Total evidence-lost tasks since the D: failure: 35 (11 from G-99 + 24 above).**

**Resolution:** re-run each task's acceptance command (see `plan/qna_plan.json`





## 2026-11-24 — Path portability invariant (G-98)



**Defect class:** machine-pinned drive-letter/UNC literals in tracked files.



**Evidence.** 115 literals found after the `D:`→`C:` move:
- 78 provenance docstrings (removed paths quoted for context)
- 25 OS install probes (MT5/Edge detection hardcoded `C:\Program Files\...`)
- 10 host-utility shell lines (`D:\...` in helper scripts)
- 2 example paths in docs/config



**Fix.** Depinned all but two justified negative assertions that name a removed path
(`tests/test_path_portability.py::test_no_D_literals` and
`tests/test_path_portability.py::test_no_removed_path_literals`).



**Gate.** `scripts/path_portability_gate.py` added and wired into
`scripts/quality_gate.py`. Exact `(file, line)` allowlist only; no file/glob
suppression. Gate fails by default.



**Cross-refs.** `plan/UNIFIED_MASTER_PLAN.md#35`, task `T0.10` in `plan/qna_plan.json`.



**Residual risk / open follow-up.** `.md` files are not gate-scanned (e.g.
`quant_nanggroe/engine/risk/quantlib/README.md` still quotes an `E:` path).
Document this gap; extend gate or add a markdown-specific scan in the next wave.
## 2026-11-24 — Plan source set incomplete (G-99)

**Defect class.** Three classes of plan/evidence documents (30 named documents audited) exist only on the failed `D:` volume and have no copy on `C:\qna_main`; 21 documents were found on C:, 9 are D:-only.

**Evidence.** Coverage audit of the source set referenced by §34 of `plan/UNIFIED_MASTER_PLAN.md`:
- External repo extraction reports (4): `plan/reports/EXTERNAL_REPO_EXTRACTION_WAVE1.md`, `...WAVE2.md`, `...WAVE3.md`, `EXTRACTION_SUMMARY.md` — per-repo evidence for Wave D (D1–D17), Wave E (E1–E15), Wave F (F1–F8).
- MT5 per-pair audit logs (7): `plan/opencode/reports/AUD-QNA-1026.log`, `AUD-QNA-1026b.log`, `DOC-TRUTH-SYNC.log`, `EVIDENCE-GATE-AUDIT.log`, `MULTIPAIR-AUDIT.log`, `QNA-LIVE-TRADE.log`, `T1.1.log` — per-pair MT5 verification evidence not restated anywhere in the repo.
- `ARCHITECTURE.md` (repo root, 16 sections): §34.1 claims it was archived to `plan/archive/`, but no copy exists under any `plan/archive/` subdirectory.

**Impact.**
- No per-repo extraction evidence trail for Waves D/E/F (only adoption items in §1 survive).
- No per-pair MT5 verification evidence (logs carried raw MT5 output, not summarized in any live doc).
- §34.1 contains a false archive claim for `ARCHITECTURE.md`.

**Recovery rule.** When the `D:` volume is mounted:
1. Copy the 4 extraction reports to `plan/archive/plan-reports-2026-11/`.
2. Copy the 7 MT5 logs to `plan/archive/opencode-2026-11/`.
3. Remove the "missing" annotations in `plan/UNIFIED_MASTER_PLAN.md` §34.8.
4. `plan/UNIFIED_MASTER_PLAN.md` remains the single plan document; recovery only restores evidence trail.

**Cross-refs.** `plan/UNIFIED_MASTER_PLAN.md#34.8`, `docs/GAPS.md#G-99`.


## 2026-11-24 — Admission ledger contradicts its own evidence (G-101)

**Defect class.** `data/trading_permission.json` admits strategies with metrics that do not match
the evidence file they reference, and one admitted ID is not registered in the engine.

**Evidence.**
- Ledger (`trading_permission.json`) shows `momentum`: 453 trades, net OOS PF 1.5301, DSR 1.726, PBO 0.0
- Referenced evidence (`momentum_wf_v2.json`) shows: 111 trades, net OOS PF 1.768, DSR -2.001, PBO 0.943
- Both `momentum` and `momentum_breakout_strategy` share identical `trade_list_sha256`: `f2d57ea7c1d4a551fc1f304762e5807e89e61ebddadb1ecdd30704bdb7e958df`
- `momentum` is NOT registered in `quant_nanggroe/engine/strategies/registry.py` — only `momentum_breakout_strategy` exists
- Fresh walk-forward run: `momentum_breakout_strategy` produces 0 trades (ALL_FLAT on all folds)

**Impact.**
- The two-admitted-strategy claim is unsubstantiated; only one implementation exists
- Capital verdict stays NO-GO and is now weaker than reported (evidence shows DSR -2.001, PBO 0.943 — both fail v2 gate)
- The ledger's 453/1.530 metrics appear duplicated from an unlocated evidence file

**Gate.** `scripts/permission_evidence_gate.py` added and wired into `scripts/quality_gate.py`.
Gate validates: ledger vs evidence (trades, net PF, gross PF, purge/embargo, trade_list_sha256),
duplicate sha256 across IDs, and registry registration of each admitted ID. Fails closed on registry import break.

**Cross-refs.** `plan/UNIFIED_MASTER_PLAN.md#36`, `scripts/permission_evidence_gate.py`, `scripts/quality_gate.py`.
**Resolution (2026-11-24).** Admissions withdrawn. Backup: `C:\qna_backup\trading_permission_withdrawn_20261124.json` (sha256 `f7875ea5960427d823bbff71b8cf75abc54f332eb9052eb678c2a0f5cde32e58`). Evidence gate now passes with 0 admitted / 0 violations. Reinstatement requires: re-run walk-forward per strategy, write evidence under `data/oos_evidence/`, then promote only via `scripts/promote_strategy.py`.

## T19.2 residual debt — legacy journal rows carry `account_login=0` (2026-11-29)

T19.2 fixed the *code*: journal identity is now `(broker_id, account_login, ticket)` — schema columns added, duplicate detection, close lookup, and all write paths (`record_open`/`record_close` callers in `execution/manager.py`) pass account identity. Regression: `tests/test_journal_account_identity.py` (6 passed), covered by G19 wave gate (49 passed).

The *data* is not yet migrated. Measured 2026-11-29 (read-only):

- `quant_nanggroe/data/qna_trade_journal.db`: 145 rows, **0 with a non-zero `account_login`**.
- These rows predate T19.2; their identity cannot be reconstructed from stored fields (no source recorded the login at write time).

**Disposition.** Code correctness is proven; the legacy rows are quarantined by policy: journal-derived performance is not used for admission or capital allocation until broker deal reconciliation is authoritative (T19.4, also closed). Migration/reconciliation of the 145 legacy rows is a separate, owner-visible task — not silently backfilled, since fabricating account attribution would violate evidence-integrity rules.

**Acceptance for closure.** Either (a) rows reconciled against broker records with recorded provenance, or (b) owner-approved archival of unattributable rows preserving the original file. `acceptance` field) to regenerate the artifact, then restore `done` status.
## Execution-path gap — `scripts/broker_diagnostic.py` raw order sends (2026-11-29)

**Finding (audit 2026-11-28, confirmed against current source).** The diagnostic probe sends two 0.01-lot market BUYs (IOC, FOK) and one pending LIMIT via raw `mt5.order_send` (`scripts/broker_diagnostic.py:130-185`), and is explicitly allowlisted in `scripts/order_send_gate.py:30` (count 4) with matching asserts in `tests/test_order_send_routing.py:52,61`. This bypasses strategy admission, RiskManager, kill switch, and journal — the only script for which the gate itself permits an unsanctioned execution path.

**Interim mitigation (no code change).** Standalone operator tool: no engine module, test, or daemon calls it (verified by reference scan). Permission map `BLOCKED_ALL`, kill switch inactive. Risk is latent, not active.

**Disposition: RESOLVED 2026-11-30 — option (a) implemented (fail-closed default).** `scripts/broker_diagnostic.py` now routes all four raw sends through a single `_raw_order_send()` choke point that refuses unless the operator passes `--allow-live-orders` explicitly (verified live: default run attaches to terminal, skips IOC/FOK/LIMIT sends, still runs `order_check`, history, positions). `scripts/order_send_gate.py` and `tests/test_order_send_routing.py` allowlist entries updated 4 → 1; negative controls added: `test_diagnostic_probe_refuses_raw_send_by_default` (raw send must not reach `mt5.order_send`), `test_diagnostic_probe_sends_only_when_flagged`, `test_diagnostic_probe_cli_flag_is_opt_in`. Result: `12 passed`, gate PASS.

## 2026-12-01 — `engine/qa_server.py` fabricated P&L, account identity, and order execution (G-102)

**Defect class.** A localhost HTTP surface returned fabricated trading state and
acknowledged `POST` as an executed order without reaching any gateway.

**Evidence (source as found).**
- `/api/pnl` → `total: 12450.50`, `winRate: 0.67`
- `/api/brokers` → `mt5.account: "12345"`, `balance: 50000`
- `/api/status` → `strategies: 91`, `daemonPid: 19160`
- `/api/hedge/status` → `total_capital: 1000000`, `sharpe: 1.52`
- `/api/walkforward` → `avg_sharpe: 1.42`
- `do_POST` → `{"status": "executed", "orderId": "ORD-…"}` with no execution call

**Reachability.** Binds `localhost:3000` only under `__main__`; no launcher,
test, or daemon invokes it. Its only historical Python reference was
`engine/causal/lead_lag.py`; the second guard copy was archived on
2026-12-11 because nothing imported it
(`archive/dead_modules_2026-12-11/causal/thesis_guard.py`).

**Impact.** Anyone starting the file would see plausible capital, account, and
order state that exists nowhere in the journal or broker. Violates AGENTS §3
(never fabricate fills, PnL, or account identity).

**Disposition: FIXED 2026-12-01.**
- All responses carry `"simulated": true`, `"source": "qa_server_simulation"`,
  and header `X-QNA-Simulated: true`.
- Fixture values are neutral zeros/empties, not invented performance.
- `POST` returns `501` with `SIMULATION_HAS_NO_EXECUTION`; no `orderId` is ever
  produced.
- Tests: `tests/test_qa_server_simulation.py` (2 passed) assert the label,
  header, and that POST never returns `executed`.

**Cross-refs.** `plan/UNIFIED_MASTER_PLAN.md#44.4`, `docs/TIDY_LOG_2026-12-01.md`.

## 2026-12-01 — MUE-X strategy population absent, registry claims 992 providers (G-103, open)

**Defect class.** A registry advertises providers that the discovery path cannot
load; the failure is a quiet zero, not an error.

**Evidence.** `quant_nanggroe/hedge_fund/signals/qna_strategies.py`
auto-discovers from `_MUE_X_DIR` (default
`quant_nanggroe/external/mue_x/genes/qna_strategies`). The directory does not
exist in this worktree; `_discover_muex_providers()` logs
`MUE-X strategies dir not found` and returns `{}`, while
`signals/registry.py` states 992 providers.

**Impact.** Signal generation silently degrades to non-MUE-X providers; any
document citing 992 providers is repeating a registry string, not a measurement.

**Disposition: OPEN.** Resolution options: (a) restore/repatriate the provider
population with provenance (lost with volume D: per archive history), or
(b) correct the registry count and discovery default to state the measured 0.
Either requires a discovery run plus a negative control for the absent-directory
path. Tracked in `plan/UNIFIED_MASTER_PLAN.md#46.1`.


## Superseding hardening — 2026-12-02

The earlier 2026-11-30 disposition guarded raw diagnostic sends behind an operator flag. This update is stricter: `scripts/broker_diagnostic.py` no longer contains any `mt5.order_send` call, raw-send helper, or `--allow-live-orders` flag. IOC, FOK, and pending-LIMIT diagnostics use `mt5.order_check` only; the tool cannot submit, modify, or cancel orders. MT5 account trade-mode labels and symbol trade-mode classification were corrected.

Verification on 2026-12-02:
- `scripts/order_send_gate.py`: **ORDER_SEND GATE: PASS**, with an empty raw-send allowlist.
- `tests/test_order_send_routing.py`: **20 passed, 1 skipped**.
- Execution-path regression tests: **53 passed**.
- `py_compile scripts/broker_diagnostic.py`: exit 0.
- `git diff --check`: exit 0.

No broker terminal was accessed and no order was sent during this hardening. This supersedes the previous fail-closed-flag posture. The Q2.7 ledger still references the former negative-control test names and needs a safe reconciliation when the active OMP edit to `plan/qna_plan.json` is complete.

## 2026-12-04 — Graph gate counted semantic parallel edges as duplicates (G-104, fixed)

**Defect class.** The graph gate tested only the `(source, target)` endpoint pair, so it counted legitimate parallel relations as duplicates. The graph had **0 exact duplicate edges**; all 1,777 excess pairs differed in `relation`, `context`, or `source_location`.

**Evidence.** `graphify-out/graph.json` after `graphify update . --force --no-cluster` and `scripts/graph_filter.py`:

```text
GRAPH: 31576 nodes, 63883 edges
[PASS] graph is non-trivial: 31576 nodes
[PASS] no archived/generated paths indexed: 0 leaked clean
[PASS] no dangling edges: 0 edges point at a node that does not exist
[FAIL] no duplicate edges: 1777 duplicate edges
[PASS] self-loops are the known tool artifacts: 52
[PASS] graph covers every live package .py: 989/989 indexed — exact
RESULT: 5/6 graph checks passed
EXIT=1
```

Measurement showed `0` exact-duplicate edges under the full identity `(source, target, relation, source_file, source_location)`. Sample parallel pair:

```text
dashboard/.../terminal/index.ts  imports_from  L1
dashboard/.../terminal/index.ts  re_exports    L1
```

**Impact.** The gate blocked a healthy graph and would have forced deletion of semantically distinct edges. No module was missing from the graph.

**Disposition: FIXED 2026-12-04.**
- `scripts/graph_identity.py` defines the semantic edge identity and exact-duplicate helpers.
- `scripts/graph_filter.py` removes exact duplicates while preserving parallel edges that differ in relation or location.
- `scripts/graph_gate.py` now checks semantic duplicates and reports retained parallel edges explicitly.
- Negative controls: `tests/test_graph_identity.py` (4 passed) prove exact duplicates are counted/removed, while distinct relation or source location is preserved and Windows/POSIX path spellings normalize to one edge.
- After the fix: `scripts/graph_gate.py` → **6/6 graph checks passed**, `[PASS] no duplicate edges: 0 duplicate edges (1777 parallel edges with distinct relation/location retained)`, exit 0.

**Cross-refs.** `plan/reports/ARCHITECTURE_CURRENT_VS_INTENDED_2026-12-04.md` (graph rebuild chain), `plan/UNIFIED_MASTER_PLAN.md` graph maintenance section.

## 2026-12-04 — Refreshed campaign admits no strategy (G-105, open by design)

**Gap class.** Admission evidence, not a gate defect. The refreshed 115-strategy
campaign has **zero** strategies that satisfy the full sampled gate of net PF
≥ 1.30 and ≥ 200 trades.

**Evidence.** `data/strategy_campaign/campaign.json`, generated
`2026-12-04T10:29:07Z`, from
`data/cached_ohlcv/BTC-USD_1d.tradeable.5y.csv` (1,825 daily bars,
2021-12-04..2026-12-02):

- 115 results: **HOLD 64 / REJECT 51**.
- Full gate pass count: **0/115**.
- Best full-sample PF: `elder_triple_screen` **2.659 on 26 trades** (sample too
  small).
- Most full-sample trades: `kmeans_regime` **460 at PF 1.1244** (PF below
  threshold).
- Best holdout Sharpe: `market_anomalies` **1.016** (holdout PF 1.5886 on 61
  trades); its full-sample PF is **0.9037 on 268 trades**, so the holdout result
  does not survive the full gate.

Thresholds are `CANONICAL.md` policy and are not relaxed by this entry.

**Impact.** No new strategy is admissible. Capital remains **NO-GO**. Any
document citing “115 strategies” must state that this is a run count, not 115
validated strategies.

**Limits of this evidence.**
- Single asset (BTC-USD), 1,825 daily bars, long-only execution in the harness.
- The 200-trade requirement is structurally difficult on five years of daily
  bars; that is a sample-design constraint, not a reason to lower the threshold.
- The last 30% is the only clean holdout; five-fold results reuse earlier bars.

**Disposition: OPEN by design.** Resolve by producing a strategy that passes the
full gate on pre-registered evidence, or by expanding the evidence design
(instrument universe, bar interval, or history) without weakening the gate.
Do not promote on holdout Sharpe or full-sample PF alone.

**Correction, 2026-12-11.** The single artifact path named above has been
overwritten. On disk `data/strategy_campaign/campaign.json` is generated
`2026-12-10T01:00:49.867006+00:00`, still 115 results, but the verdict split is
**HOLD 66 / REJECT 49**, not the 64/51 recorded for the 2026-12-04 run. The
2026-12-04 numbers above are therefore a historical record of a run that is no
longer reproducible from its own cited path. Re-measured on the current file:
full-gate pass (`profit_factor >= 1.30` and `total_trades >= 200`) is **0/115**,
so the disposition is unchanged. Any future claim about this campaign must cite
the artifact's `generated_at` alongside the counts, and must not merge the two
runs.

**Cross-refs.** `STATUS_INDEX.md` §22, `plan/UNIFIED_MASTER_PLAN.md` §51 and the
strategy research wave, `scripts/campaign_strategies.py`.


## 2026-12-05 — Static-orphan dispositions in the full-surface audit (G-106, verified no-change)

`plan/reports/qna_fullstack_2026-12-05/` labels 302 files `STATIC_ORPHAN`, 335
`STATIC_UNREACHABLE`, 2 `UNMOUNTED_ROUTE_FILE` and 1 `UI_ORPHAN`. Labels are
visibility, not a repair or deletion mandate. The entries below were traced
against the current code and need no change.

- `quant_nanggroe/api/routes/whatsapp.py` (`UNMOUNTED_ROUTE_FILE`) — HTTP surface
  intentionally unmounted since 2026-09-14 (`quant_nanggroe/api/app.py:483-485`);
  `channels.py` imports `_send_whatsapp` as code, not as an HTTP route.
  Disposition: keep; no mount.
- `quant_nanggroe/api/routes/e_feature_surface.py` (`UNMOUNTED_ROUTE_FILE`) —
  mounted at runtime through `importlib.util.spec_from_file_location`
  (`app.py:505-515`) to avoid the `api/routes/__init__` circular import. A
  file-path load is invisible to a static importer scan. Disposition: keep; the
  label is a static-scan limit, not an unwired module.
- `/api/autonomous/start|stop` return 501 by design
  (`quant_nanggroe/api/routes/autonomous.py:130,154`): no autonomous local
  execution is authorized. `/api/scheduler/status` returns
  `{"running": false, "reason": "not started"}` with the service down. Both are
  truthful refusals, not defects.
- `dashboard/src/components/terminal/panels/QuantMusePanel.tsx` (`UI_ORPHAN`) —
  no importer under `dashboard/src/`; the panel is not mounted in the terminal
  layout. Disposition: keep as inventory; mounting it is a UI change, not a
  wiring repair.

Evidence: `plan/reports/qna_fullstack_2026-12-05/{orphans.md,endpoints.csv}`,
HEAD `d40e60a4` working tree at 2026-12-04T20:38Z.

## 2026-12-05 — API self-rate-limited the operator dashboard (G-107, fixed)

The FastAPI rate limiter used one bucket for every client, so a loopback
dashboard crawl (43 routes, 346 `/api/*` calls) tripped the 180/min cap and the
API returned 429 to its own UI. Reproduced: `grep '"status": 429' logs/backend/api`
held 203 rows.

Fix: `RateLimitMiddleware` takes a separate `loopback_requests_per_minute`;
loopback clients get `QNA_RATE_LIMIT_LOOPBACK_RPM` (default 600, never below the
general cap) while remote clients keep `QNA_RATE_LIMIT_RPM` (default 180).
Malformed or non-positive values raise at startup (fail closed). No 429 logging
was added: the outermost `categorized_logging_middleware` already records 4xx.

Evidence: `quant_nanggroe/api/middleware.py`, `quant_nanggroe/api/app.py`,
`tests/test_rate_limit_middleware.py` (8 passed, includes a remote-host negative
control). Post-fix crawl: 43 routes, 346 API calls, 0 × 429.

## 2026-12-05 — Orphan dispositions are now machine-readable (G-108)

The static audit's `UNMOUNTED_ROUTE_FILE` / `UI_ORPHAN` / orphan-log-category
labels are limits of static scanning, not wiring defects. `config/visibility_dispositions.json`
records each traced reason (dynamic `importlib` mount, deliberately unmounted
HTTP surface, placeholder panel, redirect and stale-client log categories).
`scripts/audit_pipeline_visibility.py` loads it, reports those entries as
`EXPECTED_ORPHAN`, and refuses to run when the register is malformed.

Evidence: final sweep `logs/qa/visibility_2026-12-05_final/` — 6,360 files,
142 probes, defects=0, unlogged=0, orphan_log_categories=0, EXPECTED_ORPHAN=3;
`tests/test_audit_pipeline_visibility.py` 8 passed.

## 2026-12-05 — One-shot daemon cycle and the MT5X/terminal asymmetry (G-109)

`python qna.py daemon --once` with `QNA_LIVE_TRADING` unset exited 0: it started
the researcher/trader/strategist agents, ran one cycle, and stopped them
(`logs/qa/daemon_once.log`). Two facts in that run must be read together:

- `account_discovery` reported an MT5X demo account (login `113901763`,
  `MetaQuotes-Demo`, equity `999.89`) because `backend_selected()` took the
  MT5X branch and returned early.
- The same cycle then logged `MT5 terminal not connected — live path degraded
  to fail-closed`, and `/health` still reports `execution_backend: unavailable`,
  `trading_permitted: false` (`NO_STRATEGY_VALIDATED`).

So MT5X exposes account metadata while the direct MT5 terminal session and the
execution backend are unavailable. The outcome is the intended fail-closed
refusal, not a bug; but "MT5X reachable" must not be reported as "execution
ready" until the Q10 integration proves the order path. `paper_state/state.json`
is absent because `--once` does not run the paper engine loop, which is also why
the guardian's `No engine heartbeat` and `Strategy registry EMPTY` alerts are
truthful: no long-running engine is up. Do not silence those alerts; start the
engine when paper operation is actually intended.


## 2026-12-05 — External audit reconciled against `e13c9903` (G-110)

The ChatGPT "Full audit — 4 December 2026" report is a snapshot of `5a87f51c`
(218 tasks / 196 done / 1,491 files, 4 modified files). At `e13c9903` the tree
is clean, 219/197 done, 1,503 files; its four P1 source findings no longer
reproduce. Re-verification, claim by claim:

- P1.1 LLM provider override — fixed. `POST /api/llm-providers/test` takes only
  `request`; it loads the stored `base_url`/`api_key` and has no request body
  (`quant_nanggroe/api/routes/llm_providers.py:59-86`, docstring cites W26).
  `tests/test_llm_provider_settings.py`: 18 passed, 1 skipped.
- P1.2 Kill-switch escalation — fixed. `check_auto_activate()` evaluates every
  trip and records only a strictly higher level
  (`quant_nanggroe/engine/risk/kill_switch.py:2075-2088`); `reset()` routes
  Level 3 through `deactivate()`, which enforces the cooldown (`:695-709`).
  28 escalation/reset tests passed.
- P1.3 Backtest accounting — fixed. Forced close uses `_get_fill_price(...)`
  and `calc_commission(is_closing=True)`, appends one closing record, then
  overwrites the last equity point (`engine.py:191-225`); `close_position()`
  owns the exit cash effect (`portfolio.py:215-277`); no opening record enters
  `all_trades`. `BaselineSpec` declares 0.002 / 10 bps and raises `ValueError`
  if the simulator would override them (`baseline.py:45-85`). 43 accounting,
  baseline, dedup, and drawdown-parity tests passed.
- P1.4 Journal numbers — partially true, specific figures wrong. Canonical DB
  `quant_nanggroe/data/qna_trade_journal.db`: 145 rows, 136 unclosed, outcomes
  open 112 / unresolved 24 / win 4 / loss 4 / breakeven 1; `account_login`,
  `broker_id`, and `close_reason` are populated on all 145 rows. The claim of
  144 missing close reasons and 145 missing account logins matches neither the
  canonical DB nor the 0-byte root copy. The substantive point stands: 136
  exits lack broker evidence, so journal PnL is not admission evidence.
- P1.5 Non-finite equity — fixed. `DrawdownMonitor` marks non-finite equity
  invalid and refuses to report a safe drawdown (`drawdown.py:95-104`); the
  Rust core does the same (`C:/qna_rust/qna-risk-core/src/lib.rs:100`).
- Q-gates — confirmed. `Q4.5`, `Q6.3`, `Q7.2`, `Q8.3` are blocked;
  `readiness_score.py` = 25/120, CAPITAL NO-GO.

P2 that did survive: `place_order()` ran `symbol_info_tick`, `symbol_info`,
and `account_info` directly on the event loop. Those three reads now go
through `asyncio.to_thread` (`quant_nanggroe/exchange/mt5_broker.py:588-708`),
matching the read offloads already used by `get_positions`/`close_position`.
The order submission deliberately stays on the caller's thread: the MT5 C API
write path has no documented thread-safety contract (`qna.py` records a prior
daemon-thread crash). New test:
`tests/test_mt5_event_loop_reads.py::test_place_order_reads_do_not_block_the_event_loop`.

## 2026-12-05 — Live-system QA, log severity and backtest provenance (G-111)

Full-system QA at `3b723872`: API on `:8000`, dashboard on `:3000`, all 141 GET
operations and all 42 UI routes exercised in Chromium. Evidence:
`logs/qa/system_qa_report.md`, `logs/qa/endpoint_sweep.json`,
`logs/qa/ui_route_sweep.json`, `logs/qa/ui_dom_audit.json`,
`logs/qa/full_pytest.log`.

Two defects found and fixed in `3e83ff5a`:

- **503 was logged as ERROR.** `/health` is polled continuously and returns a
  deliberate 503 while capital is NO-GO, so
  `logs/backend/api/health/ERROR/<day>.log` grew without bound and genuine 500s
  were invisible. `quant_nanggroe/api/app.py::_request_log_kind` now maps 503
  to `WARN api_request_unavailable`; 500/501/502/504 remain `ERROR`. Verified
  live: the health ERROR file stopped growing and a WARN file appeared.
  `tests/test_request_log_severity.py`: 13 passed.
- **Strategy backtest metadata had no provenance.** `GET /api/strategies` read
  a hardcoded `D:/repositories/.../backtest_all_results.md`, dead on every
  checkout, then served a 2026-07-14 constant table (`regime_based`
  `btc_return 1880.68`, Sharpe 4.53, verdict `KEEP`) as if it were measured.
  The path is now repo-relative and every block carries
  `provenance: {source, as_of, verified:false}`; 110 fall back to `UNTESTED`.
  The numbers themselves are untouched pending a founder decision.
  `tests/test_strategy_metadata_provenance.py`: 4 passed.

Open from the same QA (see the report for detail): `ConnectionResetError`
traceback noise on browser aborts (F-02); no `/livez` vs `/readyz` split (F-03);
`logs/live-engine.log` still 0 bytes so no engine has run (F-05); 31 test
failures, almost all tests that predate the admission/size guards and now hit
them (recorded, no guard weakened); `@router.get("")` on the strategies router
fails when mounted without a prefix (`test_phantom_import_resolution`).

## 2026-12-05 — Live-system QA, log severity and backtest provenance (G-111)

Full-system QA at `3b723872`: API on `:8000`, dashboard on `:3000`, all 141 GET
operations and all 42 UI routes exercised in Chromium. Evidence:
`logs/qa/system_qa_report.md`, `logs/qa/endpoint_sweep.json`,
`logs/qa/ui_route_sweep.json`, `logs/qa/ui_dom_audit.json`,
`logs/qa/full_pytest.log`.

Two defects found and fixed in `3e83ff5a`:

- **503 was logged as ERROR.** `/health` is polled continuously and returns a
  deliberate 503 while capital is NO-GO, so
  `logs/backend/api/health/ERROR/<day>.log` grew without bound and genuine 500s
  were invisible. `quant_nanggroe/api/app.py::_request_log_kind` now maps 503
  to `WARN api_request_unavailable`; 500/501/502/504 remain `ERROR`. Verified
  live: the health ERROR file stopped growing and a WARN file appeared.
  `tests/test_request_log_severity.py`: 13 passed.
- **Strategy backtest metadata had no provenance.** `GET /api/strategies` read
  a hardcoded `D:/repositories/.../backtest_all_results.md`, dead on every
  checkout, then served a 2026-07-14 constant table (`regime_based`
  `btc_return 1880.68`, Sharpe 4.53, verdict `KEEP`) as if it were measured.
  The path is now repo-relative and every block carries
  `provenance: {source, as_of, verified:false}`; untabled strategies report
  `UNTESTED`. The numbers themselves are untouched pending a founder decision.
  `tests/test_strategy_metadata_provenance.py`: 4 passed.

Open from the same QA (detail in the report): `ConnectionResetError` traceback
noise on browser aborts (F-02); no `/livez` vs `/readyz` split (F-03);
`logs/live-engine.log` still 0 bytes so no engine has run (F-05); 31 test
failures, almost all tests that predate the admission/size guards and now hit
them (recorded, no guard weakened); `@router.get("")` on the strategies router
fails when mounted without a prefix (`test_phantom_import_resolution`).

## 2026-12-05 — Brokerless cycle: journal sync, evaluator demotion, and kill refusal (G-112)

Measured on the fixed API (`49f6d1953f` + `4ec0c79af5`) with no MT5 execution
manager:

- `POST /api/scheduler/cycle` → **200** in 45.09 s, three symbols, all refused
  (two `NO_STRATEGY_VALIDATED`, one `No data returned`). Evidence:
  `logs/qa/cycle_resp_prod.json`.
- `Journal sync on account 113901763 (MetaQuotes-Demo)` still logged while
  `AutonomousPipeline._em is None`, and `/health` reports 146 journal rows,
  `measured_exits=10`, `unresolved_exits=136`, `attributable=false`.

Classification: **not a bypass.** `quant_nanggroe/engine/journal_sync.py` opens
its own read-only MT5 connection to `account_info()`/`history_deals_get()` for
reconciliation; it never constructs an order request and does not pass through
the execution gateway. The execution manager being `None` means *cannot execute*,
not *cannot read*.

The same cycle logged `EVALUATOR: 10 strategies auto-disabled` followed by
`REFUSING KILL ... evidence is not attributable`. Classification: **intended
two-layer behavior.** `StrategyEvaluator.review_all()` emits its advisory
demotion, then `StrategyLifecycleManager.mark_killed()` refuses because the
caller supplied no attribution (`attributable=None`). The lifecycle state is
not changed by unattributable rows; the refusal is the guard working. The
advisory log remains noisy but truthful.

Residual risk: the journal is 93.8% unresolved, so no journal-derived P&L may
enter admission or allocation. Capital remains **NO-GO**.

## 2026-12-05 — Backtest cost model: four external P1 claims re-verified (G-113)

Executed a throwaway probe against the current backtest stack; output retained at
`logs/qa/p1_verify.json`. All four claims are **closed as already remediated**,
not merely asserted:

1. **Round-trip double count — fixed.** A 60-bar constant-long run produced
   `trade_count=1`, `exit_reason="end_of_backtest"`. `Portfolio.open_position`
   returns `None` (an entry is not a `TradeRecord`) and the trade lists
   `entry + exit` commission once.
2. **Forced close costs — applied.** Same run: final equity
   `104799.3374789916` equals `100000 + 4849.075630252101 gross −
   49.738151260504196 commission`; the forced close uses `_get_fill_price`
   (slippage) and the equity point is overwritten after liquidation.
3. **`BaselineSpec` advertised vs applied — equal.** Spec `0.002 / 10 bps`;
   `ExecutionSimulator` resolves `0.002 / 10 bps`; `config()` now raises if the
   simulator would override either value.
4. **NaN/inf drawdown — fails closed.** `DrawdownMonitor.update(nan)` and
   `update(inf)` both return `is_breached=True`, `current_drawdown=0.1`; the Rust
   kernel mirrors `!is_finite()`.

No code change was required for this entry. The probe was executed once and was
not added to the repository.

## 2026-12-05 — Import graph corrected; 62 unwired runtime modules classified (G-114)

`scripts/graph_build.py` was dropping relative imports and submodule imports,
keying `__init__.py` under the wrong name, and silently overwriting a package
when a same-named `.py` file existed. After correction the orphan count fell
from **568 to 327 of 999** modules. Full classification and per-module
dispositions: `docs/audit/ORPHAN_CLASSIFICATION_2026-12-05.md`; machine data:
`logs/audit/orphan_classification.json`.

Open items, none of which changes runtime behavior:

- **Resolved 2026-12-10** `engine/execution/pre_send_gates.py` was a parallel,
  unversioned gate implementation with no production importer. Retired: every
  check it implemented (margin level, daily loss, position size, leverage,
  drawdown, daily trade count) is enforced by `RiskManager` on the sanctioned
  path. Removal is recorded in `plan/reports/AUDIT_FINDINGS_2026-12-10.md` F-08.
- **P1** `quant_nanggroe/agents/researcher.py` (413 lines) is shadowed by the
  package `agents/researcher/`; it is unreachable by name and now reported
  explicitly by the graph generator.
- **P2** 62 runtime modules have no importer. They include operator
  orchestrators (`qna_autonomous_loop`, `qna_hedge_expansion`,
  `qna_walkforward`, `guardian_cli`, `skill_autogen`), optional adapters
  (qlib, quantmuse, financepy, pyportfolioopt), policy-disabled code
  (`execution/brokers/paper.py`), and unwired agent/analysis helpers.
  Classification is not a deletion verdict; no module was removed.
- **P2** `api/routes/whatsapp.py` is a retained, unmounted HTTP surface; the
  channel now returns `connector not available`.
- **P2** 53 package `__init__.py` files belong to packages with no production
  importer and require owner review before archive.

Capital remains **NO-GO**; no permission, risk, admission, or broker state was
changed by this classification.

## 2026-12-07 — Hermes full audit: autonomous-trading wiring fixes (G-115)

Independent re-audit at `C:/qna_main` (branch `reconstruct_rust`,
HEAD `cf621999`, dirty worktree preserved). Capital verdict unchanged:
**NO-GO** (`data/trading_permission.json` strategies map empty, readiness
25/120, Q4/Q6/Q7/Q8 FAIL). Report: `plan/reports/AUDIT_HERMES_2026-12-07.md`;
tests: `tests/test_autonomous_wiring_fixes.py` (8 passed).

Fixed, fail-closed:

- **OOS gate identity default (autonomous.py:1453).** An unnamed strategy was
  checked against ``momentum_breakout_strategy`` evidence. Now denied as
  unnamed; inheriting another strategy's permission is impossible.
- **Journal attribution fallback (execution/manager.py record_open).** Magic
  stamp still wins, but a caller naming the strategy in metadata without a
  magic stamp (brokers API route) no longer journals fills as ``unknown``.
- **Hedge-fund gate wiring.** `GATE_FILE` pointed at a nonexistent
  `quant_nanggroe/data/gate_status.json` and the consumer read key ``pass``
  the producer never wrote (`n_pass`). Consumer now reads
  `results/gate_status.json`, producer writes ``pass``, consumer derives it
  from ``n_pass`` for pre-existing files. Screen gate only — the permission
  gate downstream still denies everything.
- **Admission wiring (T13.4).** `build_oos_evidence_v2.py` now emits a flat
  schema-v2 ``permission_entry`` (trade list + recomputed hash, DSR via
  `engine/backtest/psr.py`, no invented PBO, truthful
  ``wf_refit_per_fold: false`` for parameterless strategies) and
  `promote_strategy.py` accepts the block. Real-data proof: amihud_reversal
  rebuild reproduces PF 1.387167 / 47 trades exactly; promoter now refuses
  `OOS_SAMPLE_TOO_SMALL` (specific) instead of `EVIDENCE_SCHEMA_V2_REQUIRED`
  (shape mismatch). Remaining honest blockers to any admission: n<200 on all
  three builder strategies, PF<1.30 on two, parameterless-refit semantics
  (founder decision), Q4.5 independent validation (O10). PBO/CSCV now has a
  family producer (`pbo_across_strategies`, `tests/test_pbo_family.py`), but the
  current dataset is `CORRUPT` so no admissible PBO value exists yet; the field
  is written as `NOT_MEASURED` rather than a fabricated number.

Measured journal state (canonical `quant_nanggroe/data/qna_trade_journal.db`,
146 rows): 10 closed measured (4 win / 5 loss / 1 flat, net +9.95), 24
unresolved NULL-PnL, 112 open rows with NULL ticket (136 microsecond
`open_time` rows are pre-fix history; code now writes seconds), 137
``strategy='unknown'``, 143 ``account_login=0``, all 146 labeled
``source='live'`` by default rather than broker attestation. Legacy rows are
not backfilled (evidence integrity); journal PnL is not admission evidence.

Runtime: API :8000 and dashboard :3000 down at audit time;
`QNA_SCHEDULER_ENABLED` unset (scheduler off), `QNA_LIVE_TRADING=0`.
Rust risk-core: `cargo test --offline` 9/9 pass (fresh run 2026-12-07).
gates: plan_lint PASS, verify_truth PASS, quality_gate PASS, readiness
25/120 CAPITAL NO-GO. Historical `.env` in git history (T7.3) remains a
founder rotation/scrub decision; no history was rewritten here.

- **Strategy registry grows on import order (2026-12-11).** A clean
  `StrategyRegistry.list_strategies()` load returns 116 names. Importing
  `quant_nanggroe.engine.agentic` imports `engine.registry`, whose module-level
  `AutoRegistry.scan_all()` registers 169 `archive_*` entries into the same
  global dict; the count becomes 285 and `StrategyRegistry.get()` resolves
  archives. The v4 backtest gate measured the clean 116, so gate coverage and
  runtime visibility disagree. `tests/test_strategy_registry_contract.py`
  pins 116 in a clean subprocess and does not assert the polluted count.
  Not fixed: removing the archive scan changes registry behavior beyond the
  gate fix and needs its own decision.

