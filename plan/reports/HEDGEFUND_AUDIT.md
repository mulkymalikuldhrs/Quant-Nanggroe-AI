Orbit is paused for your workspace: it is out of credits, so nothing I do here is being saved to Orbit and I can't read your Orbit memory. To switch it back on you need to upgrade: https://app.orbitagents.xyz/billing The Pro plan fits how you use Orbit: $29 a month with 2,900 credits. Without a plan you get 5 free credits a day, so Orbit comes back tomorrow at the earliest. I'll keep helping you here in the meantime.

# HEDGEFUND_AUDIT.md — hedge-fund operations audit of QNA

**Audit date:** 2026-12-03 · **Mode:** read-only source/state audit; only this report was written.
**Repo:** `C:\qna_main` · **Branch:** `reconstruct_rust` · **HEAD:** `4c05c543689e44f6debe688f5673443d8a3f207d` · ahead 17 / behind 0 vs upstream.
**Worktree:** 70 porcelain entries (modified + untracked), including the coordinator's in-flight changes to `AGENTS.md`, `TRUTH.md`, `plan/qna_plan.json`, API routes, brokers, execution/risk modules, `dashboard/src/lib/api-client.ts`, and tests. Those edits were preserved and not touched. No commit, push, reset, clean, or deletion was performed.

## Verdict

**Not a hedge fund in an operating sense.** Risk-control engineering is real and deliberately fail-closed at the gateway, but the book that the controls would protect is unmeasured, unattributed, and partly fabricated; portfolio-level constraints exist only in tests; tail-risk numbers are uncalibrated; reconciliation and audit trails are incomplete; and several operator surfaces render unknown state as a confident zero or as "OFF". Capital remains **NO-GO**, which is the only defensible verdict on this evidence.

This audit found **3 high-severity latent money-path defects**, **4 high-severity data/truthfulness defects**, and **11 medium gaps**. "Latent" means the gateway currently blocks real orders; it does not mean the defect is acceptable, because the same code becomes live the moment the permission gate is lifted.

### Evidence snapshot (measured this run, read-only)

| Fact | Value | How measured |
|---|---:|---|
| Permission map | `strategies: {}` (BLOCKED_ALL) | `Get-Content data/trading_permission.json -Raw` |
| Kill switch | `version 2`, global `inactive/none`, `accounts: {}` | `Get-Content data/kill_switch_state.json -Raw` |
| Readiness | 25.0/120, `CAPITAL: NO-GO`, `hard_gates_ok: false` | `data/readiness.json` |
| Canonical journal | `quant_nanggroe/data/qna_trade_journal.db`, 135,168 bytes, **145 rows**, **7** with exit evidence, **26** `outcome='unresolved'`, **0** rows with non-zero `account_login` | `sqlite3` read-only via `.venv\Scripts\python.exe` |
| Decoy journal | `data/qna_trade_journal.db`, 0 bytes | `Get-ChildItem data` |
| Backup | one local zip, 97,702 bytes, 25 entries, 2026-12-02 20:43 | `Get-ChildItem backups\windows` |
| Audit DB | `data/audit.db` / `quant_nanggroe/data/audit.db` **absent**; `audit_trail.json` has 0 entries | `Test-Path`, file read |
| Execution audit | `data/execution_audit.jsonl`, 852 lines, no `request_id` field | line-wise JSON key union |
| Raw-send allowlist | empty; diagnostic tool uses `order_check` only | `docs/GAPS.md:182-191` (2026-12-02 hardening) |

No gates, tests, builds, or broker calls were run in this audit. Statements about code reachability come from reference scans, not execution.

---

## 1. Portfolio, exposure, leverage, concentration, tail risk

### HF-01 — HIGH (latent) — hedge-fund notional cap is dimensionally wrong
`quant_nanggroe/hedge_fund/execution/orders.py:136` computes
`notional_cap_lot = round((balance * kelly_fraction * 2) / (1.0 / contract_size), 2)`.
That divides by `1/contract_size`, i.e. **multiplies** by contract size. Measured this run at `balance=1000, kelly=0.01, contract_size=100000` the "cap" is `2,000,000.0` lots (~2e11 notional), so it constrains nothing. The other sizing path uses `balance * position_fraction * 10 / 1000` (`hedge_fund/portfolio/sizing.py:85`), a different and much smaller cap. `LEVERAGE_MAX = 0.02` at `orders.py:34` is labelled "constitutional cap", but `CANONICAL.md` §3b classifies max leverage as an operator-tunable 3x dial — the name asserts a protection that does not exist in that tier.
**Impact:** when the permission gate opens, this path can size far beyond any notional budget. **Reachability:** `execute()` is exported via `hedge_fund/execution/__init__.py:3` and referenced by money-path tests, but no runtime caller was found in this scan (`portfolio/main.py` imports only `trail_sl`); treat as latent, not currently armed.
**Fix:** cap by `risk_amount / (contract_size × price)` using the instrument spec, reuse one sizer, add a negative control with a large contract size. **Owner:** execution engineering.

### HF-02 — HIGH (active in hedge-fund mode) — unmeasurable equity is replaced with a fabricated $1,000
`hedge_fund/portfolio/main.py:737-748` sets `real_balance = acct.balance if acct else 1000.0`, and on a failed daily-PnL read leaves `real_daily_pnl = 0.0`; `_weekly_pnl()` (`:276-289`) also returns `0.0` on failure. These feed `risk_guard_approve()` (`:816`), whose `PortfolioSnapshot(total_equity=balance)` at `hedge_fund/risk/guard.py:88-93` measures every percentage limit against that number. The same file explicitly rejects a made-up `$100,000` (`:79-87`) — the $1,000 substitute is the identical defect one layer up.
**Impact:** a broker outage or identity gap renders a loss budget as un-breached and sizes a position against equity that may not exist. Capital gate still blocks today. **Fix:** return `None`/UNKNOWN and route to `_early_exit`; never substitute an equity value. Add a negative control where `account_info()` returns `None`.

### HF-03 — HIGH — book-level constraints are implemented but never called
`quant_nanggroe/risk/portfolio_constraints.py:107-176` is a competent fail-closed check of gross, net, per-symbol, per-strategy, liquidity participation, and missing equity. A reference scan found it only in `tests/test_portfolio_constraints.py` and its own package re-export (`quant_nanggroe/risk/__init__.py`). **No production caller.** Gross/net/liquidity/CONCENTRATION limits therefore exist on paper only.
**Fix:** wire `assert_book()` into the pre-send gate with a broker-read position snapshot; fail closed when equity or liquidity is unmeasurable; add a wiring test that breaks if the call disappears (the repo's own `CANONICAL.md` §5.11 pattern).

### HF-04 — MEDIUM — Kelly inputs are contaminated by unrelated broker deals
`orders.py:95-107` and `portfolio/sizing.py:42-54` pull `win_rate`, `avg_win`, `avg_loss` from **all** MT5 history deals since 1970, with no strategy/magic/account filter, and swallow exceptions with a silent fallback to defaults. The canonical journal explicitly records 136 rows as `strategy='unknown'` and 0 with account identity. Sizing therefore learns from trades it did not produce.
**Fix:** source Kelly inputs from the canonical journal filtered by `(strategy, account_login, broker_id)`; refuse when the sample is unattributed or unmeasured.

### HF-05 — MEDIUM — tail-risk figures are presentation, not measurement
`portfolio/main.py:890-903` feeds a **one-element** daily-return array to `StressVaRCalculator` and logs `parametric_var_95`/`cvar_95`. `api/routes/portfolio.py:458-518` applies hard-coded 2008/2020/2010 percentages to positions and generates unseeded `np.random.normal` p95/p99; `:454` uses `sum(positions.values()) or portfolio_value`, so a genuinely empty book is stressed as if fully invested. No instrument-specific shocks, capacity, spread/slippage, or jump risk.
**Fix:** label these as illustrative scenarios, require ≥N real returns for VaR, refuse stress on an unreadable/empty book, seed and calibrate Monte Carlo, expose method and sample size with every number.

### HF-06 — MEDIUM — VaR/performance zeros are rendered as measured values
`api/routes/portfolio.py:333-355` leaves `var_95=cvar_95=0.0` when fewer than 10 returns exist; `:245-256` and `:292-304` return all-zero metrics with `status` `no_trades`/`error`. `dashboard/src/lib/api-client.ts:511-525` maps only numbers and discards `status`; `dashboard/src/app/portfolio/page.tsx:111,190,630-645` renders `0.00` in `text-profit` green. An unmeasured book reads as a measured zero-Sharpe, zero-drawdown account.
**Fix:** nullable fields plus `status`-aware UI; render `—` for `error`/`no_trades`; negative control in `dashboard/src/app/portfolio/__tests__/`.

### HF-07 — MEDIUM — prop-firm envelope remains dormant
`CANONICAL.md` §4b records that EXIT-stage rules have no close-path caller and no `QNA_PROP_ENVELOPE` is configured; no non-placeholder envelope value was found in this worktree. `/health` correctly reports `prop_rules` as unconfigured (`api/app.py:582-608`). On a funded account, min-hold/scalp-cap rules would not fire on exit. **Fix:** wire EXIT rules or keep funded accounts strictly out of scope.

---

## 2. Execution and broker reconciliation

### HF-08 — HIGH — trade-history API invents round trips from raw MT5 deals
`api/routes/trade_history.py:73-135` treats **every** deal as a closed trade: `entry_price = exit_price = d.price` (`:121-124`), `pnl = profit` (`:125`), `strategy = None`, no `outcome`/unresolved notion. `/history` calls this path first (`:251-255`), so whenever MT5 is reachable the canonical journal — which pairs deals by `position_id` and preserves NULL exits (`journal_sync.py:1014-1096`) — is never consulted. The `strategy` query filter is silently ignored on this path.
**Impact:** double-counted entries/exits, fabricated round trips, P&L and win-rate divergence between UI, journal, and risk engine. **Fix:** make the canonical journal authoritative; if MT5 is used, pair by `position_id`; preserve NULL/0 distinction; add a reconciliation test that fails on duplicate entry deals.

### HF-09 — MEDIUM — sync watermark advances on an empty broker answer
`journal_sync.py:1002-1007`: if `history_deals_get` returns no deals, `_write_last_sync(con, now)` is called and the function reports `synced: 0, errors: []`. A permission-scoped, wrong-account, or transiently empty response is indistinguishable from "nothing traded"; the next incremental sync starts from `last_sync - 1h` and can skip those deals permanently.
**Fix:** advance the watermark only after a successful, account-identified query; emit an explicit `EMPTY_RESULT_UNVERIFIED` state; reconcile counts against broker history.

### HF-10 — MEDIUM — feedback from closed trades is best-effort
`journal_sync.py:1283-1289` wraps `StrategyEvaluator().record_outcome()` in `except Exception: logger.debug(...)`. A broken evaluator leaves evolution weights and strategy disabling running on stale feedback with no operator-visible signal. **Fix:** record failure in the audit trail and surface in `/health`.

### HF-11 — MEDIUM — kill-switch state is fail-open on one operator surface
`api/routes/agents.py:138-144` initialises `kill_switch_active = False` and leaves it false when `get_kill_switch()` raises; `:174-176` returns `False` on a response-construction error. `dashboard/src/app/control/page.tsx:97-98` renders any falsy value as green **"OFF"**. `/health` and `/api/agents/kill-switch/status` are fail-closed, so surfaces disagree. No negative-control test for this path was found in `dashboard/src/app/control`.
**Fix:** return `null`/`unknown` and render amber; add the same test pattern used by `dashboard/src/app/monitor/__tests__/page.test.tsx`.

### HF-12 — MEDIUM — account identity remains unresolved
`TRUTH.md:17` records MT5 account identity UNRESOLVED; `data/broker_diagnostic.json` shows `trade_mode=0, balance=999.89, leverage=200, tradeable_symbols=[]` from 2026-11-29. `CANONICAL.md` §4a enforces identity at builder and `place_order`, which is the right design — but no operator resolution is evidenced here. **Fix:** owner decision only; do not lift the gate on a demo reading.

---

## 3. Journal integrity

### HF-13 — HIGH — evolution journal synthetic fields drive self-modification
`hedge_fund/portfolio/main.py:953-978` writes each broker deal into `EvolutionJournal` with:
- `direction = "buy" if d.profit > 0 else "sell"` (direction inferred from P&L, not deal type);
- `entry_price = exit_price = d.price`, `hold_hours = 0`, `spread = 0`, `pnl_pct = 0.0`;
- `start_30d = now` when `day == 1` (`:964`), so no history is read on the first day of a month.

`ClosedTradeHandler.record_trade` (`engine/evolution/closed_trade_handler.py:21-28`) passes these through. `run_once` then scans those buckets and calls `StrategyDisabler.disable()` and `WeightUpdater.update_weights()` (`:1065-1084`). Synthetic rows therefore can disable strategies and change live weights.
**Fix:** derive direction/entry/exit/hold from paired MT5 deals and the canonical journal; mark the record `unmeasured` when absent; do not feed fabricated rows into self-modifying decisions.

### HF-14 — HIGH — realized book is almost entirely unattributed
Measured: 145 journal rows, 7 with exit evidence, 26 explicitly unresolved, **0** with non-zero `account_login`; `TRUTH.md:28-30` adds 136 `strategy='unknown'` rows and net P&L −3.64 / PF 0.059 over the measured subset. `docs/GAPS.md:107-118` quarantines the 145 legacy rows pending broker reconciliation and explicitly forbids backfilling attribution. No authoritative reconciliation exists today. **Fix:** owner-approved archival or broker-deal reconciliation with recorded provenance; never fabricate identity.

### HF-15 — MEDIUM — multiple P&L stores still diverge
`api/routes/portfolio.py:229` builds `/portfolio/performance` from `PnLEvaluator(stats_dir="data/strategy_stats")`, not the canonical journal; `data/strategy_eval.db` and `paper_state/` hold additional outcomes (see `plan/reports/q_gates/Q3_RECONCILIATION.md:42-47`). Two journal backups exist (`quant_nanggroe/data/qna_trade_journal.db.backup_2026113*`, 102,400/106,496 bytes, older than the 135,168-byte canonical file). **Fix:** name one P&L SSOT per surface, date and checksum every backup, and reconcile or explicitly quarantine the rest.

---

## 4. Monitoring, alerting, audit trail

### HF-16 — HIGH — no durable compliance audit trail on disk
`security/audit.py:1-20` promises an immutable, append-only audit DB, but neither `data/audit.db` nor `quant_nanggroe/data/audit.db` exists; root `audit_trail.json` has `total_entries: 0`. `data/execution_audit.jsonl` has 852 entries with `account_login`, `kill_switch_level`, `reason`, `status`, etc., but **no request/correlation ID**. `plan/reports/q_gates/Q8_OBSERVABILITY.md:35-57` already records no order/refusal metrics, no kill-switch gauge, no pager, no retention policy, no on-call escalation.
**Impact:** a refused order or halt cannot be reconstructed end to end; "append-only" is a property of a class, not of a running system. **Fix:** wire `AuditLogger` into every gateway refusal and activation with `request_id`, add counters, retention, and an off-host copy.

### HF-17 — MEDIUM — log and watchdog operational gaps
`logs/` contains `guardian.log` (32 KB) and a 0-byte `live-engine.log`; no rotation/retention policy found. `plan/reports/P1_20_P1_21_OPS_2026-12-02.md:206-213` records that the legacy `scripts/qna-watchdog.py` still auto-restarts without forcing `QNA_LIVE_TRADING=0` and must not be scheduled; only the detection-only PowerShell watchdog is installed. **Fix:** retire or guard the legacy watchdog; define log retention.

---

## 5. API/UI truthfulness and stale state files

### HF-18 — MEDIUM — permission ledger carries contradictory metadata
`data/trading_permission.json` has `strategies: {}` but its `notes` field still says **"2 strategies admitted (momentum, momentum_breakout_strategy)"** and "Capital GO requires all 5 safety gates…"; its `measured` block reports `net_pnl: 237126.67`, `profit_factor: 1.2014`, `journal_trades: 881`, while measured `TRUTH.md` reports 145 rows and net −3.64. `scripts/permission_evidence_gate.py` validates only the `strategies` block, so the stale text passes every gate and is served to any consumer of the file. **Fix:** regenerate or delete `measured`/`notes`; gate on them or remove them from the public file.

### HF-19 — MEDIUM — docs/GAPS.md no longer contains its own gap register
`SHIP_REVIEW.md` and `STATUS_INDEX.md` cite `G-06/G-07/G-10/G-11/G-16/G-03/G-04/G-05` etc., but the current `docs/GAPS.md` (193 lines) contains only dated entries G-98, G-99, G-101, G-102, G-103. The canonical gap register lost the IDs other authoritative documents rely on — a traceability regression. **Fix:** restore the ID register or rewrite every citation to the surviving dated entries.

### HF-20 — LOW — partially stale ship-review claim
`docs/SHIP_REVIEW.md:78-81` says the execution agent has no execution path because `ToolNode` is never wired; current `agents/graph.py:280,313` does wire `ToolNode` when a tool registry is present. `agents/execution/agent.py:147-175` still reports `NO_ORDERS_TRANSMITTED`. The claim needs re-verification before reuse; do not treat the old report as current.

---

## 6. Deployment, backup, disaster recovery

### HF-21 — HIGH — DR drill is destructive and does not verify restored bytes
`scripts/disaster_recovery_drill.py:96-98` deletes the backup directory, `:140-156` deletes `data/cached_ohlcv`, `paper_state`, and **all `data/*.db` including the canonical journal**, then restores by file copy (`:297-325`). There is no SHA-256 or `PRAGMA integrity_check` on backup/restore, no RPO/RTO measurement, and a crash between phases leaves the repository damaged. A green drill (`STATUS_INDEX.md:838-842`) proves the script ran, not that data was restored faithfully. **Fix:** use `sqlite3.Connection.backup()`, checksum every restored file, run on a copy/worktree, record measured RPO/RTO.

### HF-22 — MEDIUM — backup is single, local, unencrypted
Confirmed: exactly one archive, `backups\windows\qna-backup-20261202-204304.zip` (97,702 B). `P1_20_P1_21_OPS_2026-12-02.md:188-215` records residual risks: unencrypted, no off-host copy, count-based 7-daily retention with no weekly/monthly tier, interactive-logon-only scheduled tasks. Backups exclude secrets correctly, which is good. **Fix:** encrypted off-host rotation plus a restore drill with checksums.

### HF-23 — MEDIUM — deployment not exercised; liveness conflated with readiness
`docs/runbooks/deploy.md:88-96` states Docker was absent, the Dockerfile's Poetry install targets a project with no `[tool.poetry]` table, and `HEALTHCHECK` uses `/health`, which returns 503 when no strategy is admitted (i.e. correctly, always under the current gate). **Fix:** separate liveness probe, verify built image dependencies, execute the runbook on the target host before any deployment claim.

---

## 7. What is genuinely solid

- The **permission gate** is fail-closed with hard-coded thresholds (`engine/risk/trading_permission.py:29-34`) and an empty admitted map; the order gateway re-runs kill switch, admission, permission, and per-account risk (`engine/execution/order_gateway.py:444-466`) and refuses on unreadable state.
- **Account identity deny** wins over allowlist at the lowest order-opening layer (`CANONICAL.md` §4a); raw `mt5.order_send` in the diagnostic tool was removed and the allowlist is empty (`docs/GAPS.md:182-191`).
- **Kill switch** level-2/level-3 flatten is implemented, idempotent, and reports `positions_open = None` (UNKNOWN) when the broker is unreachable (`SHIP_REVIEW.md:166-170`); drills are now isolated (`P1_20_P1_21_OPS_2026-12-02.md:24-68`).
- **Portfolio constraints module** is well designed as a pure fail-closed checker — it is the wiring, not the logic, that is missing (HF-03).
- **Broker-native P&L** is authoritative in journal closes, with explicit unresolved instead of estimated values (`tests/test_pnl_broker_reconciliation.py:87-158`).
- **Journal single-source and unresolved-vs-zero** semantics are pinned by tests and documented in the recovery runbook.
- **Runbooks** for kill switch, journal recovery, and deploy were corrected on 2026-11-26 (`Q8_OBSERVABILITY.md:73-87`).
- **Backup** uses SQLite online backup, integrity checks, and secret exclusion (`P1_20_P1_21_OPS_2026-12-02.md:69-112`).

None of the above constitutes evidence of a trading edge. A green guard is not a profitable strategy.

## 8. Prioritized remediation (no code changed in this audit)

1. **Before any gate lift:** HF-01, HF-02, HF-03, HF-13 — sizing/constraint/synthetic-feedback defects on the money path.
2. **Before any operator trusts the dashboard:** HF-06, HF-08, HF-11, HF-18 — zero/unknown and reconciliation surfaces.
3. **Before any incident claim:** HF-16, HF-21, HF-22 — audit trail and verified restore.
4. **Governance:** resolve MT5 identity (HF-12), quarantine legacy journal rows (HF-14), restore the gap register (HF-19), wire prop EXIT rules or keep funded scope out (HF-07).

**Acceptance rule:** each fix needs a negative control that fails on the broken input, a reproducible command with captured exit code, and an evidence path under `plan/reports/`. A document edit alone does not close a finding.

## 9. Limits of this audit

Read-only: no tests, gates, builds, broker calls, or deploy steps were executed. Reachability claims come from source-reference scans and may miss dynamic imports, registries, and runtime config paths — `CANONICAL.md` §5.12 explicitly forbids treating an import scan as proof of death. `TRUTH.md` was generated 2026-12-02 13:11 UTC against an earlier tree; the present worktree has 70 changed paths, so its counts are a snapshot, not a live measurement. `verify_truth.py --check` was not run.
