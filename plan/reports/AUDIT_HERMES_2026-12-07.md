# Hermes Full Audit — QNA Autonomous Trading Realization

Date: 2026-12-07 (WIB) · Root: `C:/qna_main` · Branch: `reconstruct_rust` ·
HEAD: `cf621999f4507c2ec59bc5f6b88fad5b72eb2929` (ahead 44, dirty worktree
preserved; no reset/clean/commit performed).

## Verdict

**CAPITAL: NO-GO. Autonomous pipeline: wired fail-closed, not admitted to trade.**

No validated edge exists. `data/trading_permission.json` admits 0 strategies,
readiness is 25/120 (`scripts/readiness_score.py --json`), Q-gates Q4/Q6/Q7/Q8
FAIL (blocked tasks Q4.5, Q6.3, Q7.1, Q7.2, Q8.3). Nothing in this change
promotes a strategy, edits the permission ledger, changes risk limits, clears
a kill switch, or touches a broker. `QNA_LIVE_TRADING=0`,
`QNA_SCHEDULER_ENABLED` unset, API :8000 and dashboard :3000 were down at
audit time — the autonomous loop is not currently running anywhere.

## What is real (verified by execution, not docs)

- Live loop identity: `qna.py` / `api/app.py` -> `start_default_scheduler()`
  (`engine/scheduler.py:402`) -> `PipelineScheduler` ->
  `AutonomousPipeline.run_batch()` (`engine/agentic/autonomous.py`).
  `autonomous_cycle.py` has zero external references (dead code, not patched).
- Execution fail-closed: `engine/execution/builder.py:399-406` raises
  REAL-ONLY RuntimeError when no MT5 account is wired; pipeline keeps
  `_em=None` and every order path gates on it (autonomous.py:830-843).
- Permission gate at the pipeline (autonomous.py:1447-1459, now identity-safe)
  and at terminal order_send (`mt5_broker.py` -> `enforce_trading_permission`),
  plus `order_gateway.py` admission (PAPER/LIVE stage or positively-identified
  MT5 demo + `QNA_DEMO_STRATEGIES`).
- Paper broker exists only behind `QNA_ALLOW_PAPER=1`
  (`exchange/paper_broker.py:144`, `engine/execution/brokers/paper.py:10`);
  exchange factory has no paper mode.
- Strategy registry: 118 strategies importable
  (`engine/registry.list_strategies()` -> 118; TRUTH.md counts 116 decorators).
- Evolution: `StrategyEvolver` defaults to a real backtest and explicitly
  rejects mock backtest functions (`strategy_evolver.py:91-95,228`);
  `SelfFineTuner` exists and is wired in the pipeline (autonomous.py:921,3422).
- Journal writers now stamp seconds, account_login, and strategy attribution
  (journal_sync.py:1432-1436, manager.py record_open — see fix #2 below).

## Findings (severity, evidence, disposition)

### P0 — capital/truth (unchanged, blocks any live trading)

1. No admissible OOS evidence. Builder strategies (BTC-USD hourly, 17,317
   bars): amihud_reversal PF-net 1.387 / 47 trades, hawkes_momentum 0.893 /
   120, vol_managed_momentum 0.997 / 143 — all `GATE_FAILED` (n<200; PF<1.30
   on two). Rebuilt amihud 2026-12-07: PF 1.387167 / 47 reproduced exactly.
2. Journal truth: canonical DB 146 rows — 10 closed measured (4 win, 5 loss,
   1 flat; net +9.95, PF 3.564 on 10 rows = noise), 24 unresolved NULL-PnL,
   112 `open` rows with NULL ticket, 136 microsecond `open_time` rows
   (pre-fix history), 137 `strategy='unknown'`, 143 `account_login=0`,
   146/146 `source='live'` by default, 24 rows carry explicit
   `fabricated zero` comments. `trading_permission.json:9-22` still carries a
   stale 2026-10-18 `measured` block (881 trades / +237126.67) — annotated
   historical in notes, but it must never be read as current evidence.
   Legacy rows are not backfilled: attribution cannot be fabricated.
3. MT5 account identity UNRESOLVED (TRUTH.md:17) and no tradable account is
   configured (`QNA_TRADABLE_ACCOUNTS` absent -> builder/account_policy deny).

### P1 — fixed in this change (fail-closed preserving)

4. OOS gate identity inheritance — `autonomous.py:1453`
   (`strategy_name or "momentum_breakout_strategy"`). Fixed: unnamed denied.
5. Journal attribution fallback — `manager.py` record_open used only the
   magic stamp; brokers-route fills journalled `unknown`. Fixed: magic wins,
   explicit metadata name is fallback, then `unknown`.
6. Hedge-fund walk-forward gate dead wiring — `hedge_fund/utils/config.py:56`
   pointed at nonexistent `quant_nanggroe/data/gate_status.json`; consumer
   read `pass`, producer (`scripts/backtest_gate_all.py`) wrote only `n_pass`
   to `results/gate_status.json`. Fixed on all three sides.
7. Admission shape mismatch (T13.4) — builder emitted report-shaped evidence
   (`schema: qna.oos_evidence.v2`), promoter/gate require flat
   `evidence_schema: "v2"`. Fixed: builder emits `permission_entry`
   (trade_list + sha256 via the one canonical hash, DSR computed via
   `engine/backtest/psr.py`, `wf_refit_per_fold: false` truthful for
   parameterless strategies, PBO omitted — no CSCV producer exists);
   promoter accepts the block and re-gates. Real-data dry-run now refuses
   `OOS_SAMPLE_TOO_SMALL` with the map byte-identical.

### P1 — open, founder/owner decisions (not fixable by code alone)

8. Parameterless-refit semantics: gate requires `wf_refit_per_fold: true`;
   parameterless strategies honestly report false. Owner must decide whether
   vacuous refit satisfies the intent — agents must not flip that field.
9. PBO producer: no CSCV implementation in repo; gate requires `pbo <= 0.5`.
10. Q4.5 independent validation (O10 unavailable), Q6.3 toolchain/CI/SBOM,
    Q7 Rust parity rollout, Q8.3 backup/DR/soak — ledger-blocked as recorded.
11. Secrets in git history (`.env` committed in `3dbb5235`; T7.3): rotate +
    scrub decision required. No history rewritten here.
12. Runtime not running: scheduler enablement + demo-account identification
    (`trade_mode=0` + `QNA_DEMO_STRATEGIES`) is an operator action; with the
    ledger empty the loop can only run research/eval cycles that deny orders.

### P2 — quality debt (pre-existing, unchanged)

13. Mypy strict: 5,924 errors / 725 files (2026-12-07 audit report).
    ESLint 0 errors / ~113 warnings; dashboard vitest/tsc/build green per
    `plan/reports/QNA_FULL_AUDIT_2026-12-07/10_FINAL_VERIFICATION.md`
    (claims, not re-run here). Rust risk-core re-verified here:
    `cargo test --offline` 9/9 pass.
14. `LiveTradeTicket` widget renders without an active account (dead UI
    surface); `docs/` has 28 files that cannot be committed (TRUTH.md:51).
15. `engine/execution/pre_send_gates.py` is a parallel gate set with no
    production importer (GAPS G-114); parity unproven, sanctioned path not
    bypassed.

## Verification run this session

- `tests/test_autonomous_wiring_fixes.py`: 8 passed (new).
- Regression: multi-account/journal/paper-gate/evidence/permission/
  order-routing suites: 58 + 104 passed, 1 skipped.
- Scheduler seam + COT guard entry-point tests: 18 passed.
- `plan_lint.py` PASS · `verify_truth.py --check` PASS (pre-edit) ·
  `quality_gate.py` PASS · `permission_evidence_gate.py`: no strategies.
- `verify_q_gate.py`: Q0,Q1,Q2,Q3,Q5,Q9 PASS; Q4,Q6,Q7,Q8 FAIL (blocked).
- Real-data builder rebuild (amihud) + promoter dry-run: refused, map intact.
- `cargo test --offline` (rust/qna-risk-core): 9/9 pass.

## Realization path (in order, no step may be skipped or faked)

1. Founder decides parameterless-refit semantics + commissioning a PBO/CSCV
   producer (or accepts permanent DSR/PBO_REQUIRED refusal for these).
2. Research campaign on a liquid instrument/timeframe designed for n>=200 OOS
   trades net of costs; independent reproduction (O10) per Q4.5.
3. Promote only via `promote_strategy.py --yes` after 1-2 pass; owner
   authorizes account + amount. Until then: demo-account autonomous cycles
   only, with every fill journalled under a real strategy name.
4. Start the scheduler (`QNA_SCHEDULER_ENABLED=1`) on the demo account,
   prove journal rows accrue with strategy attribution, then revisit capital.

Files changed: `quant_nanggroe/engine/agentic/autonomous.py`,
`quant_nanggroe/engine/execution/manager.py`,
`quant_nanggroe/hedge_fund/utils/config.py`,
`quant_nanggroe/hedge_fund/portfolio/main.py`,
`scripts/backtest_gate_all.py`, `scripts/build_oos_evidence_v2.py`,
`scripts/promote_strategy.py`, `docs/GAPS.md` (G-115),
`tests/test_autonomous_wiring_fixes.py` (new), this report.
No commit made (founder approval required per AGENTS.md §15/§16).
