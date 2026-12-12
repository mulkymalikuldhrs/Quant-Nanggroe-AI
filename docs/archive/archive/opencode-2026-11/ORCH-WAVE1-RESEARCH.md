ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# ORCH Wave 1 — Research Report (Quant-Nanggroe-AI)

Generated: 2026-11-12 (read-only research, no code changes)

## 1. Authority & truth sources
- Tier 1 generated: `TRUTH.md` (generated 2026-11-07 04:12 UTC; 1211 live .py, 0 parse failures). Never hand-edit.
- Tier 2 policy: `CANONICAL.md` (fail-closed principle §1; thresholds file:line).
- Tier 3 conventions: `AGENTS.md` (entry `qna.py:1589`; money path listed).
- Tier 4 register: `docs/GAPS.md`, `docs/SHIP_REVIEW.md`, `docs/STATUS_INDEX.md`.
- Docs are hearsay until verified; `docs/*` gitignored except 20 whitelisted (`.gitignore:132`).

## 2. Key docs & top 5 gaps (from docs/GAPS.md)
- `docs/GAPS.md` (verified against `6ea0a2bf`): 29 gaps G-01..G-29.
- `docs/SHIP_REVIEW.md`: verdict NO — not ready, not close.
- `docs/STATUS_INDEX.md`: partial math port; do not deploy capital.
- `docs/UI_PLAN_v8.0.21.md`: superseded banner; 31 dashboard pages.
Top 5 OPEN/unverified gaps:
1. G-18 MT5 account identity UNRESOLVED (unverified) — blocks any real order. `TRUTH.md:13`.
2. G-19 83 of 85 registered strategies never measured; registry is code inventory. `SHIP_REVIEW.md:41-50`.
3. G-02 two schedulers (`candle_scheduler.py` vs `scheduler.py`) no invariant forcing equivalent protection (open). `docs/GAPS.md:69-79`.
4. G-13/G-14 execution agent: `ToolNode` imported but never wired (`agents/graph.py:48-51,200-240`); LLM path sends no `tools` key (`nim_provider.py:424-429`); agent reports `NO_ORDERS_TRANSMITTED`. `SHIP_REVIEW.md:53-78`.
5. G-05 remaining phantom imports still open: `quant_nanggroe.engine.autonomous.pipeline` (`scripts/autonomous_cron.py:24`), `autonomous_self_loop` (`api/routes/autonomous.py:42`), `crypto_scorer` (`scripts/verify_scoring.py:18`), `data.caching`/`.rate_limiter` (`engine_bridge.py:224,230`).

## 3. Strategy counts (measured)
- Live tree `quant_nanggroe/engine/strategies/`: 105 `.py` files (TRUTH.md: 98 files carry `@StrategyRegistry.register` across 98 files; 103 decorators).
- Archive `quant_nanggroe/engine/strategies/archive/`: 59 `.py` files (TRUTH.md: 57 decorators across 57 files).
- Discrepancy = non-decorator modules (`__init__`, base classes); decorator count is authoritative.
- Archived strategies NOT live, NOT counted in live total (naive 160 sum is wrong). `TRUTH.md:30-34`.
- `data/trading_permission.json`: 2 strategies admitted (momentum, momentum_breakout_strategy) via OOS evidence v2 gate (PF>=1.30, >=200 trades, net). `TRUTH.md:11`.

## 4. Risk config & MT5 settings (secrets redacted)
- `config/risk_config.json`: version 1 — maxRiskPerTrade 0.005, maxDailyLoss 0.01, maxWeeklyLoss 0.03, maxDrawdown 0.1, maxLeverage 3.0, minRiskReward 2.0, maxDailyTrades 5, maxCorrelatedPositions 3. perSymbol/perStrategy/perRegime all {}.
- `.env` (keys only, values redacted): QNA_MT5_LOGIN=<REDACTED>, QNA_MT5_PASSWORD=<REDACTED>, QNA_MT5_SERVER=ValetaxIntl-Live2, QNA_EXPECTED_ACCOUNT=113901763, QNA_EXPECTED_SERVER=MetaQuotes-Demo, QNA_TRADABLE_ACCOUNTS=113901763, QNA_LIVE_TRADING=1, QNA_SCHEDULER_ENABLED=1, QNA_SCHEDULER_INTERVAL=15, QNA_LOG_LEVEL=INFO, QNAI_API_KEY=<REDACTED>, QNAI_JWT_SECRET=<REDACTED>.
- MISMATCH: actual server ValetaxIntl-Live2 vs expected MetaQuotes-Demo (account identity unresolved, UNVERIFIED). `TRUTH.md:13`. QNA_LIVE_TRADING=1 with unresolved identity is a safety concern (UNVERIFIED whether live orders can fire).

## 5. Top 3 blockers to autonomous hedge fund
1. No validated OOS edge: best candidate OOS PF 0.999 vs required 1.30 on 131 trades vs required 200 (all profit in first half; sort key close_time). `SHIP_REVIEW.md:22-39`, `scripts/measure_oos_evidence.py`.
2. MT5 account identity unresolved: .env server (ValetaxIntl-Live2) != expected (MetaQuotes-Demo); TRUTH.md UNRESOLVED; blocks any real order. `GAPS.md:575-579`, `TRUTH.md:13`.
3. Execution agent has no real broker route: ToolNode imported but never wired (`agents/graph.py:48-51`); LLM path sends no tools key (`nim_provider.py:424-429`); submit_order dead tool. Agent honestly reports NO_ORDERS_TRANSMITTED. `SHIP_REVIEW.md:53-78`, `docs/GAPS.md` G-13/G-14.
Additional: kill switch INACTIVE (level 0, not armed) — `SHIP_REVIEW.md:217-224`; 340 unresolved journal rows (348 per trading_permission) — `TRUTH.md:24`; split-brain journal (root `data/qna_trade_journal.db` 0 bytes vs canonical `quant_nanggroe/data/qna_trade_journal.db` 904 trades) — `TRUTH.md:19-23`.

## 6. Verification commands
- `python scripts/verify_truth.py --check` (truth staleness)
- `python scripts/phantom_gate.py` (phantom imports)
- `python scripts/quality_gate.py --quiet` (compile)
- `python scripts/measure_oos_evidence.py` (OOS PF/trades)
- `python plan/plan_lint.py` (plan gate)

UNVERIFIED markers: MT5 account identity resolution, whether QNA_LIVE_TRADING=1 can fire live orders on this host, kill-switch armed state at runtime. All other figures cite TRUTH.md or docs with file:line.