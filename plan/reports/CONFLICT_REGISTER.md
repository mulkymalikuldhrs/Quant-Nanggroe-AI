> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Conflict Register — Quant-Nanggroe-AI (docs vs code)

Generated: 2026-11-12. Read-only cross-reference of documentation vs implementation.
Scope: imports, routes, strategies, risk gates, scheduler paths.

## Summary

- Total conflicts registered: **14**
- Status legend: OPEN (unresolved), PARTIAL (wired in one path only), FIXED (resolved this session).

## Register

| ID | Conflict | Status | Primary evidence |
|---|---|---|---|
| C01 | Two agent architectures coexist: `engine/agentic/AutonomousPipeline` is the only one on the default daemon path; `agents/TradingGraph` is reachable only via the Agents API route. | PARTIAL | `qna.py:546-558`, `quant_nanggroe/engine/candle_scheduler.py:721-744`, `quant_nanggroe/api/routes/agents.py:24` |
| C02 | Scheduler ownership is split across three owners: CandleScheduler (default), PipelineScheduler (fallback), and the FastAPI `/scheduler/*` route + config flag. | OPEN | `qna.py:546-559`, `quant_nanggroe/engine/scheduler.py:90-96`, `quant_nanggroe/api/routes/scheduler.py:125-140`, `quant_nanggroe/config/__init__.py:20` |
| C03 | DXY is not fed into the live regime path: `autonomous.py` calls `detect_enhanced_regime(df)` (price-only) while `core/regime/detector` accepts `dxy_change_pct` and is only invoked from `hedge_fund/portfolio/main.py`. | PARTIAL | `quant_nanggroe/engine/agentic/autonomous.py:1009-1023`, `quant_nanggroe/hedge_fund/portfolio/main.py:585-592`, `quant_nanggroe/core/regime/detector.py:31-34` |
| C04 | Upward dependency: risk/engine layer imports the API layer for effective config. | OPEN | `quant_nanggroe/engine/risk/manager.py:665`, `quant_nanggroe/engine/agentic/committee/vote_chamber.py:45` |
| C05 | Phantom/removed module advertised as live capability: `engine/trading_loop.py` was deleted; `POST /api/trading/cycle` now returns 501 instead of executing. | OPEN | `quant_nanggroe/api/routes/trading.py:620-684`, `quant_nanggroe/api/routes/trading.py:664-684` |
| C06 | `exit_manager` is wired only into the agentic loop; `engine/execution/manager.py` has no caller. | PARTIAL | `quant_nanggroe/engine/agentic/autonomous.py:2832-2841` (sole caller in codebase) |
| C07 | Pending (resting) orders were not cancelled on kill-switch activation. | FIXED | `quant_nanggroe/engine/risk/kill_switch.py:905-912` (added `_cancel_pending_at_boundary()` on LEVEL_2/LEVEL_3) |
| C08 | Phantom import class historically broke the hedge-fund bridge (`get_hf_signal` never existed); scanner now guards first-party symbols. | PARTIAL | `scripts/phantom_gate.py:136-143`, `scripts/phantom_gate.py:197-198` |
| C09 | Superseded documentation: 89 superseded docs retired to `docs/archive/`; root docs still cite stale paths/counts. | PARTIAL — 38 more retired 2026-11-24 and live inbound links repointed; residual citations in docs owned by other agents not yet swept | `plan/archive/SUPERSESSION_2026-11-24.md` (§3 move table, §5 needs-human), `docs/AUTHORITY.md:120-127`, `plan/UNIFIED_MASTER_PLAN.md` §34.2/§34.3/§34.7 |
| C10 | `docs/AUTHORITY.md` cites `.gitignore:132` for the docs whitelist; the `docs/*` rule is at a different line. | FIXED 2026-11-24 | `docs/AUTHORITY.md` now cites `.gitignore:335-346` (the `# --- docs whitelist (single block) ---` block); `git check-ignore -v` confirms it |
| C11 | Prop-firm EXIT-stage rules (`MIN_HOLD`, `SCALP_CAP`) have no caller on close paths. | OPEN | `quant_nanggroe/engine/risk/checks.py:576-583`, `quant_nanggroe/engine/risk/prop_rules.py:272` |
| C12 | `app.py` route import list dropped the removed `system` module; only `system_health_router` remains under `/api/system`. | FIXED | `quant_nanggroe/api/app.py:345` (diff removed `system`), `quant_nanggroe/api/app.py:475-476` |
| C13 | Risk manager effective-config import was switched from `config_source` to `api/routes/risk_config` during this session (upward coupling). | PARTIAL | `quant_nanggroe/engine/risk/manager.py:665` (diff: `from quant_nanggroe.api.routes.risk_config import get_effective_config`) |
| C14 | `agents/graph.py` TradingGraph is constructed lazily in the Agents route and is not part of the default daemon/scheduler cycle. | OPEN | `quant_nanggroe/api/routes/agents.py:24-39`, `qna.py:546-558` |

## Notes

- C07 and C12 are resolved in this session (see git diff: `kill_switch.py +7`, `app.py -1`).
- C01/C14 describe the same architectural split from two angles; both retained because one is daemon-path focused and the other is API-surface focused.
- Phantom-module baseline remains 99 third-party names; first-party symbol scan reports 0 new findings (`scripts/phantom_gate.py`).
- Conflict count for reporting: **14**.