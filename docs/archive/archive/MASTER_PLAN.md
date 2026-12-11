# QNA Master Plan — Autonomous Quant Hedge Fund

Synthesized from: AGENTS.md, TRUTH.md, STATUS_INDEX.md, PLAN_TODO.md, RISET bundle, external architecture analysis. Plan-mode artifact.

## AS-IS architecture (actual wiring)
- Default daemon: `qna.py:546-558` → `CandleScheduler` (`candle_scheduler.py:721-760`) → `AutonomousPipeline.run()` (`autonomous.py:369-399`).
- Fallback: `PipelineScheduler` → `AutonomousPipeline.run_batch()`.
- FastAPI independently starts PipelineScheduler when `QNA_SCHEDULER_ENABLED=1` (duplicate-execution risk).
- Two agent architectures: `engine/agentic/` (used) vs `agents/` (not demonstrably wired).
- Self-improvement components referenced but call graph unverified.
- `live_engine.py` — separate legacy engine; status unknown.
- Execution: `ExecutionManager.execute_order` → `_run_guards` → `RiskManager.check_trade` → `_route_order` → `mt5_broker.order_send` (terminal gate at `:637`).
- Risk: `trading_permission.py` (OOS gate, session gate, risk-reducing bypass), `RiskManager.check_trade` (fixed order, exception = veto), kill switch (levels 2/3 flatten positions + now cancels pending orders).

## TO-BE architecture (target)
Principle: Agents propose → Consensus evaluates → Risk authorizes → Execution executes → Verified outcomes teach. No research agent/LLM/evolver bypasses risk authority. Supervisor separated from trading cycle. One authoritative scheduler with process-level lock.

## Wiring map (key connections)
- CandleScheduler → AutonomousPipeline.run() → Data Fetch → Strategy Discovery/Signals → Ensemble/External AI Bridges → Final Decider → Risk/Execution Manager → Broker → Journal → Evaluation/Self-Improvement.
- VoteChamber (quorum 3, RiskOfficer veto) → ExecutionManager (only after approval).
- RiskManager.check_trade (fixed order) → veto dict.
- trading_permission.enforce_trading_permission → TradingPermissionDenied.
- Kill switch activate → flatten positions + cancel pending (fixed 2026-11-12).
- Session flatten → run_session_flatten → flatten + cancel pending at boundary.

## Conflict register (14 conflicts)
See `plan/reports/CONFLICT_REGISTER.md`. Top: scheduler duplication, two agent architectures, DXY not wired, exit_manager advisory-only, pending orders on kill-switch (fixed).

## Verification matrix
See `plan/reports/CANONICAL_UPDATE_PLAN.md` and AGENTS.md §Verification. Gates: quality_gate, phantom_gate, verify_truth --check, targeted pytest.

## Migration blueprint
1. Reconcile agent architectures (wire or archive `agents/`).
2. Designate single scheduler with process lock.
3. Wire DXY into regime voting or delete dead code.
4. Fix execution bypass (raw order_send → ExecutionManager).
5. Fix signal contract (no SMA fallback; real refit per fold).
6. Add evidence hash/approval to permission map.
7. Wire exit_manager into order path (or document advisory-only).
8. Add Today screen (dashboard, omp-owned).
9. Doc collapse (retire superseded, create docs/adr/).
10. Grabify (human decision).
11. Strategy admission (human-gated).

## Human-gated blockers
- MT5 account identity (resolved to demo 113901763; real capital NO-GO).
- Capital go/no-go (OOS evidence + kill-switch drill + reconciled journal).
- Grabify API surface/licensing.
- Risk limit changes / strategy admission sign-off.