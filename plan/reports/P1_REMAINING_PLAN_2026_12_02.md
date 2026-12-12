# P1 Remaining Remediation Plan — 2026-12-02

Source: `plan/reports/FULL_AUDIT_2026-12_01.md` (read-only audit dossier).

Task deliverable: write exactly one file, `plan/reports/P1_REMAINING_PLAN_2026-12_02.md`.
This is a read-only remediation dossier. No fix is applied in this change.

## Scope

Six open P1 findings. For each: verified evidence (file:line + actual code), impact, exact remediation with proposed file paths, test/negative-control to add, and dependency/risk.

## Findings

### P1-08 — Bare `RiskManager` construction without broker/account scope

- **Verified evidence**
  - `quant_nanggroe/services.py:65-78` — `get_risk_manager(app)` stores a bare `RiskManager()` on `app.state._services["risk_manager"]` (line 77). No broker handle / account scope is attached here.
  - `quant_nanggroe/engine/execution/order_gateway.py:208-279` — `_gate_size(...)` accepts an injectable `risk_manager` (default `None`); when `None` it builds a bare `RiskManager()` at lines 248-252 (`from quant_nanggroe.engine.risk.manager import RiskManager; risk_manager = RiskManager()`). It then calls `risk_manager.check_trade(...)` (line 259) after requiring positive `account_balance` / `entry` (lines 229-238) — fail-closed on missing measurements, but the manager itself is not account-scoped.
  - Module docstring `order_gateway.py:14-20` binds the size/exposure gate to `RiskManager.check_trade` (MAX_POSITION_SIZE_PCT, MAX_RISK_PER_TRADE, leverage, sector checks).
  - Audit citation `order_gateway.py:161-166` is stale: current lines 161-166 fall inside the demo-admission relaxation block (lines 122-173). The bare-construction line moved to ~248-252.
- **Impact** — risk gate cannot be scoped to the account under trade; stale/unscoped equity could ride into the size gate unless balance inputs are supplied. Capital-risk relevant for live/demo split.
- **Remediation** — resolve the builder-registered per-account `RiskManager` from the execution manager; keep bare construction only as a fail-closed refusal path.
- **Test/negative-control** — add test: `_gate_size` refuses when no account-scoped manager can be resolved; `send_order_request` refuses when no manager resolves.
- **Dependency/risk** — medium-high (engine refactor, execution manager wiring).

### P1-12 — `StrategyEvolver -> StrategyRegistry.update_params` parameter mutation not written to ledger

- **Verified evidence**
  - `quant_nanggroe/engine/strategies/strategy_evolver.py:156-166` — on acceptance, calls `StrategyRegistry.update_params(strategy_name, mutated_params)` (line 163) and logs; persistence failure is only warned.
  - `quant_nanggroe/engine/strategies/registry.py` — `update_params` persists to `_EVOLVED_DEFAULTS_PATH` (`data/evolved_defaults.json`, ~line 30) via `_save_evolved_defaults` (~lines 40-42). It does not write the admission ledger (`StrategyLifecycleRegistry`, ledger path `paper_state/strategy_registry.json` ~lines 150-152; transitions require `GateEvidence` with gate/reason/measurements).
- **Impact** — accepted parameter mutations are recorded only in evolved defaults; no admission-ledger event/evidence trail for the promotion.
- **Remediation** — on accepted mutation, also record/transition in the lifecycle ledger with proper `GateEvidence` (or write an accepted-mutation ledger record).
- **Test/negative-control** — add test: accepted evolve writes ledger; transition without evidence is refused.
- **Dependency/risk** — medium-high.

### P1-15 — API keys registered as `UserRole.ADMIN`

- **Verified evidence**
  - `quant_nanggroe/api/app.py:287-312` — `JWTAuth(secret_key=..., default_ttl=3600)` (287-290); `APIKeyAuth()` (291); default key from `QNAI_API_KEY` or `config/credentials.json` (294-312); every registered key added with `UserRole.ADMIN` (308, 312).
  - `quant_nanggroe/api/app.py:327-332` — `AuthMiddleware(auth=jwt_auth, api_key_auth=api_key_auth, exclude_paths=set())` (zero public paths).
- **Impact** — any configured key effectively holds full administrative authority; no least-privilege split.
- **Remediation** — introduce reader/operator roles; reserve `ADMIN` for mutating/config endpoints only.
- **Test/negative-control** — add test: reader key cannot access mutating admin route; admin key can.
- **Dependency/risk** — low-medium.

### P1-16 — Strategy toggle/params mutate in-memory global with no role check

- **Verified evidence**
  - `quant_nanggroe/api/routes/strategies.py:19` — module-level `_STRATEGY_META` hardcoded backtest verdicts.
  - `quant_nanggroe/api/routes/strategies.py:158` — `_strategy_config: Dict[str, StrategyToggle] = {}` (in-memory only).
  - `POST /{name}/toggle` (`strategies.py:215-222`) — validates name against `list_strategies()`, then writes `_strategy_config[name] = toggle`; no persistence, no role check.
  - `PUT /{name}/params` (`strategies.py:271-288`) — merges params into in-memory config, writes back; no role check; returns merged params + schema.
- **Impact** — strategy enable/disable/params are process-local and ungated by role; UI state diverges from durable strategy config.
- **Remediation** — persist through the sanctioned strategy writer/ledger; require operator role on mutating endpoints.
- **Test/negative-control** — add test: toggle persists via sanctioned writer; reader key rejected on PUT.
- **Dependency/risk** — medium-high.

### P1-20 — Kill-switch drill / Windows backup gap

- **Verified evidence**
  - `docs/runbooks/maintenance.md:72-79` — monthly kill-switch drill commands: `python scripts/reset_ks.py CONFIRM_RESET_AFTER_REVIEW` (75); inline `python -c "...KillSwitch..."` (76); report `audit/kill-switch-drill-YYYY-MM.md` (77); acceptance activation + reset both work (79).
  - `scripts/kill_switch_drill.py` — EXISTS and is well-formed: isolated tempdir state (`kill_switch_state.json`), audit log redirected (`ks._audit_log_path`), activate `LEVEL_3` (51), containment checks (63-71), reset via approval gate (73-77), `--verify-prod-inactive` read-only (34-38, 91-103); never writes production state.
  - `scripts/reset_ks.py` — EXISTS (uses `RESET_CONFIRMATION`, `configure_kill_switch_file`, `ks.reset(confirmation=...)`).
  - Runbook line 170 cites `scripts/kill_switch_drill.py` — the script does exist, so the audit's "maintenance.md:76 cites a nonexistent scripts/kill_switch_drill.py" is stale for line 76 (line 76 is an inline Python command, not a script path).
- **Impact** — remaining real gap: no Windows-native backup job for the canonical kill-switch / journal state; runbook drift/inaccuracy partially resolved by existing scripts.
- **Remediation** — add Windows-native backup job (task/scheduler) for kill-switch + journal state; reconcile runbook drill entry with existing scripts.
- **Test/negative-control** — drill passes in isolated env; `--verify-prod-inactive` read-only check.
- **Dependency/risk** — medium.

### P1-21 — POSIX-only watchdog / heartbeat

- **Verified evidence**
  - `scripts/qna-watchdog.py:24-33` — `STATE_DIR = Path("/root/paper_runs/qna-paper-run-001")`, `Path(f"/proc/{pid}")`, `os.kill(pid, 0)`, restart via `/root/start_paper_run.py` — POSIX-only.
  - `scripts/qna-heartbeat.sh:5-34` — bash/POSIX (`readlink -f`, `nohup python3`, PID file in `$QNA_DIR/data/qna.pid`.
- **Impact** — no Windows-host watchdog/heartbeat automation.
- **Remediation** — add Windows-host watchdog (Task Scheduler / PowerShell + Python).
- **Test/negative-control** — n/a (ops).
- **Dependency/risk** — low.

## Ranking by safety impact (verified ordering)

1. P1-08 — highest (capital/risk gate).
2. P1-12 — high (admission vs parameter promotion).
3. P1-15 — high (auth privilege).
4. P1-16 — medium-high (strategy control).
5. P1-20 — medium (ops/backup).
6. P1-21 — low-medium (host automation).

## Remaining work

- Confirm exact FULL_AUDIT row text for P1-20/P1-21 (earlier reads truncated; re-read pending).
- File this plan as the single deliverable; verify no source/test files were modified; send worker_done.
