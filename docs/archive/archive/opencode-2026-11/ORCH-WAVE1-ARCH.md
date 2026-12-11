ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# ORCH Wave 1 — Architecture Report (read-only)

**Repo:** `D:\repositories\Quant-Nanggroe-AI-worktree` (worktree on master). **No code changes.**

## 1. Architecture map (data flow)

Intended direction: `api -> services -> agents/engine -> exchange -> data`
(AGENTS.md). Verified anchors:

- `quant_nanggroe/api/app.py:191` `create_app()`; `:489` `/health` (returns 503 unless healthy, `:608-610`).
- `quant_nanggroe/services.py:31` `_ensure_state` -> `app.state._services` dict. Singletons: kill_switch `:41`, risk_manager `:65`, market_engine `:85`, decision_engine `:105`, strategy_lifecycle `:124`, autoswitch `:143`, audit_logger `:162`, exchange_manager `:181`, execution_manager `:248` (via builder).
- `quant_nanggroe/engine/execution/builder.py:56` `build_execution_manager()` is the single broker wiring source (docstring `:1-20`).
- Upward imports (anti-direction): `engine/risk/manager.py:665` and `engine/agentic/committee/vote_chamber.py:45` import `api/routes/risk_config.get_effective_config` (AGENTS.md).
- Order path: `api/routes/trading.py:234` `/order` -> `engine/execution/manager.py:207` `execute_order` -> `:1149` `_run_guards` -> `risk/manager.py:581` `check_trade` -> `:1207` `_route_order` raises on no live broker -> `exchange/mt5_broker.py:637` terminal gate before `:642` `order_send`.

## 2. ADR-style decisions

### (a) MT5 connection recovery path
- **Problem:** `builder.py:180-183` blocks `mt5.initialize()` in the thread executor at boot; MT5 is wired lazily via `POST /api/brokers/connect` (`app.py:180-183`). `build_execution_manager` is a process-global singleton (`builder.py:40-41` `_em_singleton`); once it raises `RuntimeError` (no MT5) the singleton stays unset and later calls re-attempt, but `_execution_backend_status` flips to `unavailable` (`:286`). No recovery path exists to re-wire after terminal login without restarting the process.
- **Options:** A) restart process on terminal login (current); B) add `reset_execution_manager()` + re-build on `/api/brokers/connect`; C) keep singleton but make builder idempotent-retry.
- **Tradeoffs:** A loses in-flight state; B risks double-wiring brokers (`em.add_broker`); C must guard `_em_singleton` reassignment under `_em_lock`.
- **Recommendation:** B, gated by `_em_lock`, with a `disconnect_all()` before re-build. Required so `/health` backend status (`app.py:563-569`) reflects reality.

### (b) Strategy admission gate enforcement
- **Problem:** Admission thresholds live in `engine/risk/trading_permission.py:29` `MIN_OOS_PROFIT_FACTOR=1.30`, `:31` `MIN_OOS_TRADES=200`. `/health` (`app.py:530-544`) loads the permission file and reports `trading_permitted`; but the gate is only consulted by `enforce_trading_permission` (`trading_permission.py:415`) on explicit calls. Strategy promotion path (`scripts/promote_strategy.py`) must call it; not verified here.
- **Options:** A) gate only at order time (current); B) gate at admission (promote) AND order time; C) gate at agent proposal time.
- **Tradeoffs:** B adds friction but prevents non-admitted strategies from reaching the order path; C requires agent-side coupling.
- **Recommendation:** B — admission-time gate is the only place that stops a strategy before it can propose. Evidence file must be `net` basis (`trading_permission.py:37,42`).

### (c) Kill-switch veto wiring
- **Problem:** `ExecutionManager` enforces kill switch (`manager.py:405-457`: `None` -> block unless reduce_only; `can_trade()` hard-block) AND RiskManager (`manager.py:481+`). But `services.py:41` creates `KillSwitch()` per process; cross-process truth relies on `configure_kill_switch_file()` (`services.py:52`). `RiskManager` singleton accumulates PnL (`services.py:65-78`). Weekly veto is ABSENT on both paths (AGENTS.md P1 gap). `prop_rules.py` EXIT-stage rules have no caller on close paths.
- **Options:** A) keep daily-only; B) add weekly veto to both paths (Path-A and Path-B); C) wire prop_rules EXIT-stage onto close paths.
- **Tradeoffs:** B doubles fail-closed surface; C adds hold-time enforcement.
- **Recommendation:** B first (P1 gap, fail-closed mandatory), then C. Weekly loss limit is hard rule 3% (AGENTS.md 6.3).

## 3. Cross-boundary needs (backend vs dashboard)

For ORCHESTRATION.md HANDOFF (two-agent split: backend owns Python, dashboard owns `dashboard/src/**`):

- Backend must expose: execution backend status (`builder.py:51-54` `get_execution_backend_status`), kill-switch file path + active flag (`app.py:495-511`), trading permission verdict (`app.py:535-544`), prop_rules envelope (`app.py:582-591`), journal stats (`app.py:553-558`). Dashboard consumes via `lib/api-client.ts` + `lib/health-verdict.ts`.
- Dashboard must NOT recompute safety verdicts; backend is source of truth. Dashboard renders `—` for unmeasured (AGENTS.md core rule), never `0`/green.
- New fields needed by dashboard: MT5 connection recovery trigger endpoint (currently only `/api/brokers/connect`); strategy admission status per strategy; weekly PnL % once weekly veto lands.
- Coordination: any change to `/health` payload shape requires both sides; backend edits `app.py`, dashboard edits `lib/health-verdict.ts` + pages. Never edit across boundary.

## 4. Verified gaps

- `prop_rules` EXIT-stage rules: no caller on close paths (AGENTS.md).
- Weekly veto: absent both paths (P1).
- MT5 recovery: no re-wire without restart.
- Strategy admission: gate exists in code but enforcement at promote time unverified (scripts/promote_strategy.py not read).