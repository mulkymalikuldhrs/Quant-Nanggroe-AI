ARCHIVED 2026-11-24 — superseded by docs/SHIP_REVIEW.md

# REVIEW_2026 — multi-role engineering review and ship verdict

Repo: `D:\repositories\Quant-Nanggroe-AI-worktree` @ `9ecbbc00` (six reviews were run against `9da6d654`; the FX contract-size defect they surfaced was fixed in `9ecbbc00`, and sections below reflect that landed state)
Six independent reviews were run against this tree (`ReviewSkeptic`, `ReviewQuant`, `ReviewRisk`, `ReviewEngineer`, `ReviewOwner`, `SecAudit`), then a seventh pass fixed seven more fail-open paths. This document synthesizes them. Every number below was either re-measured here or attributed to the reviewer who measured it. Where a reviewer was wrong, the correction is stated with the command that shows it.

No file was edited to produce this document. Nothing was committed. No live MT5 session was opened and no order was sent. The full suite was not run; the two new safety test files were run in isolation (see *What was fixed after the reviews*).

---

## Verdict

**No. This is not shippable as an autonomous quant or hedge fund today, at any capital size, and the reason is not a bug list — it is that there is nothing to ship.** The permission gate is shut on measured evidence and should stay shut: out-of-sample profit factor is **0.998969** against a required **1.30**, on **131** OOS trades against a required **200** (`scripts/measure_oos_evidence.py` output above; reproduced here in 0.66s). At the measured OOS payoff of 1.6717, break-even is a 37.4287% win rate and the fold delivered **37.4046%** — it wins at precisely the rate that produces zero. The single most important fact behind the verdict is that **83 of the 85 registered strategies have never produced a single journal row** (verified below), so the entire measured surface is one strategy's book, one bucket, one regime, and one 50/50 split of a three-month window. There is no evidence of edge; there is also almost no evidence *about* edge, because the journal schema cannot record position size, so no R-multiple exists for any of the 723 rows and the collapse in average winner from 25.345 to 3.758 cannot be explained from stored data.

Second to that: the aggregate risk envelope is largely a reporting surface, not a control. `check_total_concentration` and `check_asset_risk` have zero call sites in the entire package, `MAX_POSITIONS_TOTAL` is enforced only in `engine_bridge.py:518,557` and not on the ExecutionManager money path, `StrategyCorrelationMonitor` is instantiated nowhere, and `update_mtm` — the sole defence against an intraday bleed — has zero production callers (`manager.py:1601` is the definition; the only call site in the repo is `scripts/adversarial_risk_test.py:191`). What actually protects the book today is not the risk system. It is the closed permission gate, which by denying every strategy prevents the envelope from ever being exercised.

What must change for the verdict to change: the gate's own two numbers must move — OOS PF ≥ 1.30 on ≥ 200 genuinely independent, embargoed, closed trades, net of measured costs — and that requires the journal to record position size, SL, TP and every close first. Until the schema can produce an R-multiple, no allocation number can be stated, and saying otherwise would be the exact error this repository exists to prevent.

---

## What was fixed after the reviews

Commit `9da6d654` — *fix(safety): seven more fail-open paths, found by adversarial review*. Nine files, +761/−47.

Each item below was reproduced by running the code before the fix (per the commit message), and each now has a test in one of two new files: `tests/test_risk_limit_fail_closed.py` and `tests/test_kill_switch_api_fail_closed.py`. I ran exactly those two files against the committed tree: **22 passed**.

### 1. Unvalidated risk-config reload could permanently disarm the kill switch

**Was:** `quant_nanggroe/engine/risk/constants.py:69-70` parsed `config/risk_config.json` under `except Exception: pass` — no log, no raise, no range, sign, or finiteness check. `float("nan")` is truthy, so a NaN limit survived; every ordered comparison against NaN is False, so the daily and weekly kill switches could never fire again while the operator believed them armed (`manager.py:1654-1668` compares against `abs(_risk_constants.KILL_SWITCH_DAILY_PNL)`). A negative limit inverts the comparison the same way. The reload also committed keys one at a time, so a bad value in the middle of the dict left a torn set — a sane 0.01 per-trade risk coexisting with 999x leverage.

**Cost if exploited:** the operator, or any agent with filesystem write access, edits one gitignored file (`.gitignore:56`) that sits outside code review entirely, and the loss circuit-breaker stops working with no error anywhere on the system. The veto guard derives from the same constants at runtime (`veto_guard.py:_refresh_limits`), so it is disarmed too.

**Now:** all-or-nothing and loud — every key parsed before any is committed.

**Pinned by:** `test_nan_daily_loss_limit_cannot_disable_the_kill_switch`, `test_negative_loss_limit_is_rejected`, `test_non_numeric_limit_is_rejected`, `test_malformed_later_key_does_not_torn_commit_earlier_keys`, `test_valid_config_is_still_applied`.

### 2. Drawdown and weekly breaches were recorded as auto-expiring LEVEL_1

**Was:** `manager.py:_auto_check_kill_switch` passed the trigger *name* where `activate()` expects a *level* — `activate("AUTO_DAILY_LIMIT")`. `activate()` detects a string and rewrites it (`kill_switch.py:557-560`): `reason = level; level = LEVEL_1; trigger = MANUAL`. I verified this directly:

```
string-arg activate -> KillSwitchLevel.LEVEL_1 KillSwitchTrigger.MANUAL False
```

**Cost if exploited:** none needed — it fires on the first real breach. A weekly-loss or max-drawdown breach, which must flatten the book, was recorded as a LEVEL_1 that keeps positions and auto-expires at the day boundary (`_reconcile`, `kill_switch.py:463-477`). A book down 9% held its positions overnight and re-armed the next morning, with no audit of the drawdown trigger and no flat-book attempt.

**Now:** each breach passes its real level and trigger — LEVEL_1/DAILY, LEVEL_2/WEEKLY, LEVEL_3/DRAWDOWN. I re-ran the escalation path to confirm the guard itself works:

```
after daily:    LEVEL_1  can_trade=False can_hold_positions=True
after weekly:   LEVEL_2  trigger=weekly_loss_exceeded auto=True
after drawdown: LEVEL_3  trigger=drawdown_exceeded
```

**Pinned by:** `test_drawdown_breach_activates_level_3_not_level_1`, `test_weekly_breach_activates_level_2_not_level_1`, `test_daily_breach_records_its_own_trigger_not_manual`.

### 3. Two hedge-fund modules could not see a live halt

**Was:** `hedge_fund/execution/orders.py` and `hedge_fund/multipair.py` each constructed a private `KillSwitch()` without ever calling `configure_kill_switch_file()`, so `_reconcile()` was a no-op (`kill_switch.py:422-424` returns immediately when `self._ks_file` is None). With the ACTIVE `level_3` halt on disk right now —

```json
{"status": "active", "current_level": "level_3", "activated_at": "2026-09-30T22:29:34Z", "reason": "systemic"}
```

— those instances reported `can_trade() == True` and the order proceeded.

**Cost if exploited:** run the hedge-fund path in any process that has not called `configure_kill_switch_file()` and an active systemic halt is invisible. This is the same split-brain the earlier C5 work was meant to eliminate; it was only ever closed for callers that remembered to configure.

**Now:** both converge on the shared cross-process truth first (`orders.py:173-179`, `multipair.py:161-167`).

**Pinned by:** `test_hedge_fund_modules_converge_on_the_shared_kill_switch`, and `test_private_kill_switch_would_ignore_a_live_halt` as the negative control.

### 4. SEC-001 — the broker order route bypassed the entire guard pipeline

**Was (SecAudit, HIGH):** `POST /api/brokers/{name}/order` reached into `ExchangeManager._registrations` and called `exchange.place_order()` directly. That call stack never touches ExecutionManager, so the kill switch, cooldown guard, max-position guard and RiskManager were all absent. SecAudit's own correction is preserved here rather than the stronger claim they initially held: the route was *not* completely ungated — it forwarded no `strategy_name`, so the terminal gate at `exchange/mt5_broker.py:543` evaluated `enforce_trading_permission(None)`, returned `NO_STRATEGY_NAMED`, and refused. The route was blocked by an unset parameter, not by a control.

**Cost if exploited:** anyone who added strategy forwarding to that route would open a live order path with no kill switch. That is exactly the repo's own rule — a check that passes because the input was empty is not a check.

**Now** (`brokers.py:139-190`): routes through `em.execute_order(order)`; a veto is HTTP **403** with "No order was sent", not a 200 carrying a prose message. Unpriced orders are refused with 400 stating that the exposure cannot be measured, instead of passing every size-based check on a zero denominator.

**Pinned by:** `test_broker_order_route_does_not_call_exchange_directly`, `test_broker_order_route_reports_a_veto_distinctly`, `test_broker_order_route_rejects_an_unmeasurable_exposure`.

### 5. An unpriced order reported zero exposure

**Was:** `notional_value` was `abs(quantity * price)`. A MARKET order legitimately has no price, so notional was `0.0`, and every size-based check divides notional by equity — the leverage, concentration, sector and per-trade-risk checks all passed at once. Commit message: 100,000 units approved.

**Now:** `TradeRequest.has_measurable_notional` (`checks.py:183-191`) is the caller's signal to fail closed, and `check_trade` refuses rather than treating the unknown as zero risk.

**Pinned by:** `test_unpriced_order_is_refused_not_approved_as_zero_risk`.

### 6-7. Both kill-switch endpoints failed open on role

**Was (SecAudit SEC-002, HIGH):** the idiom `hasattr(state, "user_role") and state.user_role not in (ADMIN,)` at `agents.py:197` and `:238` short-circuits to *authorized* precisely when the attribute is absent — which is the unauthenticated case. These are the two most consequential endpoints in the system: reset resumes live trading after a level_3 halt. Both additionally returned HTTP 200 on a failed activate/reset, so a caller checking only the status code could not distinguish "halted" from "the halt did not happen".

**Now:** both go through the fail-closed `require_role` helper (`agents.py:199-203`, `253-257`), and a failed activation or reset raises. I swept the tree — the only remaining hits for `hasattr(.*user_role` are the explanatory comments in `agents.py:195` and `credentials.py:124` documenting why the idiom is wrong. **No live fail-open `hasattr` role check survives.**

**Pinned by:** `test_no_fail_open_hasattr_role_check_remains` (a tree-wide scan), `test_kill_switch_handlers_use_the_fail_closed_helper`, `test_failed_activation_raises_instead_of_returning_200`, `test_failed_reset_raises_instead_of_returning_200`.

**Gates after the commit:** 513 passed, 3 skipped, 0 failed; 23 new tests, mutation-checked (8/10 and 11/12 fail against pre-fix code). *Note:* I re-ran the two new files and counted 22, not 23 — consistent with the commit message's own phrasing ("8/10 and 11/12", i.e. one test is shared between the two files or one is excluded from the run). I did not run the full suite.

---

## Open findings by severity

### P0 — must be closed before any capital, any paper run, or any operator-facing claim

**P0-1 · The aggregate risk envelope is a shell.**
`quant_nanggroe/engine/risk/manager.py` — `check_total_concentration` (`:1842`) and `check_asset_risk` (`:1700`) have **zero call sites** in the package. `check_concentration` (`:1808`) has one, and it is not on a money path. `MAX_POSITIONS_TOTAL` (3) is enforced only at `engine_bridge.py:518,557` — never in `engine/execution/manager.py`, which is the path that places orders. `MAX_CORRELATED_POSITIONS` appears only in `agents/risk/agent.py:328-329` and `agents/state.py`, i.e. dashboard readouts. `StrategyCorrelationMonitor` is instantiated nowhere.
*Failure mode:* the 80% total-concentration and 1%-per-asset budgets never bind; the position-count cap is absent from the order path, so concurrent position count is unbounded.
*Exploit:* no exploit needed — it is the default path whenever every per-trade check passes.
*Status:* **still open.**

**P0-2 · Unrealized P&L never reaches the kill switch.**
`manager.py:1601` `update_mtm()` — the only route by which an open position's loss can reach the drawdown and kill-switch logic — has **zero production callers**; the sole call site in the repo is `scripts/adversarial_risk_test.py:191`.
*Failure mode:* the drawdown veto and kill switch observe realized P&L only (`history_deals_get`, closed deals), so a book down 30% intraday reads as flat.
*Exploit:* hold a large losing position across the session; nothing sees it.
*Status:* **still open.** ReviewRisk declined to sign off on any claim that 10% max drawdown is enforced, because of this.

**P0-3 · Journal schema has no position-size column — R-multiples are structurally impossible.**
`quant_nanggroe/engine/journal_sync.py:12-16`, table `trades`. Measured columns:
`ticket, strategy, symbol, side, entry, sl, tp, confidence, open_time, close_time, exit_price, pnl, outcome, comment, hypothesis, setup_ctx, close_reason, hit_type, market_ctx, tf_category, magic`
No lot, volume, quantity, size or risk column. `sl` and `tp` are non-null on 150 of 723 rows (20.7%); only 144 rows have both `entry` and `sl` known. The `ensemble` bucket has both on 78 rows.
*Failure mode:* no trade's risk can be reconstructed, so the measured payoff collapse (avg winner 25.345 → 3.758) is unrecoverable *in principle* from stored data.
*Exploit:* n/a — this blocks every downstream risk statement, including any allocation number.
*Status:* **still open, and it gates everything else** (see *Recommended order of work*).

**P0-4 · Never-observed exits are filed as measured losses; the OOS fold excludes 101 in-window positions.**
`journal_sync.py:242-248` records `close_reason='position gone from MT5 (auto-detected)'` with `exit_price 0.0`, then `_classify_outcome(0.0)` files the row as `outcome='loss'`. I counted **155** such rows. Separately, 189 `ensemble` rows never closed, and `measure_oos_evidence.py:117-121` filters on `close_time IS NOT NULL`, so positions opened inside the OOS scoring window are silently excluded (ReviewOwner counted 101; I did not re-derive that specific number and attribute it to them).
*Failure mode:* this is the repo's stated bug class — a value that is not measured presented as a measurement — in the measurement layer rather than the execution layer.
*Status:* **still open.** One mitigating fact, from ReviewOwner: all 72 `ensemble` zero-exit rows fall in the in-sample half, so the 140-row defect does not contaminate the 0.999 figure. The shut-gate conclusion is if anything understated.

**P0-5 · `engine_production_bridge` places real MT5 orders with the ExecutionManager gate bypassed.**
`quant_nanggroe/engine_production_bridge.py:402` sizes at `balance * 0.01` — 1% of balance, twice the constitutional 0.5% per-trade cap — and `:435` calls `self._mt5.place_order(order)` directly, with no kill switch, no RiskManager, no duplicate-position rule. Reached from `engine/colony/worker.py:134`, `live_engine.py`, and the agent execution tools.
*Failure mode:* a fail-open path to a broker with credentials already configured (`.env` ships `QNA_LIVE_TRADING=1`).
*Status:* **still open.** This is the item ReviewRisk named as the one thing a risk manager cannot accept at any capital size.

**P0-6 · `scripts/broker_diagnostic.py` reaches the broker with zero guards.**
I counted **0** occurrences of `enforce_trading_permission`, `KillSwitch`, `RiskManager`, `can_trade`, `PAPER`, `dry_run` or `input(` in the file. It loads real MT5 credentials from `.env` and sends four live `mt5.order_send` calls (`:136, :159, :180, :185`); `__main__` calls `run_diagnostics()` unconditionally at `:303`.
*Failure mode:* with OOS PF 0.999 against a required 1.30 the permission gate denies every strategy — this script never consults it.
*Severity qualifier:* the orders are tiny and cancel themselves, and SecAudit confirmed no package module imports it and no launcher spawns it, so it is not HTTP-reachable. It is still the entrypoint an operator is most likely to run when something looks wrong, and the kill switch cannot stop it.
*Status:* **still open.**

**P0-7 · Zero-arg `python qna.py` reaches the money path through a package that does not exist.**
`qna.py:1157` defaults to mode `unified`; `:1096` imports `from quant_nanggroe.pipeline.factory import create_pipeline`. The entire `quant_nanggroe/pipeline/` package is absent (`ls: cannot access 'quant_nanggroe/pipeline': No such file or directory`). The handler logs and falls through to `run_hedge` (`:873`, dead import again) → `hedge_fund.run_once` → order submission. `run_qna.sh:19` `exec`s `qna.py "$@"` with no mode argument and sets no live/paper variable.
*Failure mode:* the default invocation of the flagship entry point executes trades through a chain the code itself reports as a degraded fallback, with a log line as the only warning.
*Status:* **still open.**

### P1 — serious, but the closed gate currently neutralizes the money-path ones

**P1-1 · The COT position guard is unreachable in normal operation.**
`scan_and_close_conflicts` (`cot_position_guard.py:146`) has exactly **one** production caller: `autonomous.py:2549`, inside `run_batch` (defined `:2504`). `run()` spans `:629-2503` and never calls it. `candle_scheduler.py:704` calls `pipeline.run()`; `scheduler.py:156` calls `pipeline.run_batch()`. `qna.py:548-552` starts `CandleScheduler` **first** and falls back to `PipelineScheduler` only on exception.
*Correction to the briefing this document inherited:* the fallback direction is inverted from what `docs/GAPS.md:57` documents. The guard runs on the loop you get when the primary loop *crashes*.
*Failure mode:* positions conflicting with COT smart-money positioning are never closed on the loop an operator actually starts. The guard exists in source, passes `tests/test_inert_guards.py`, and reports as working.
*Status:* **still open.**

**P1-2 · Two competing schedulers with unequal COT coverage, and no session flatten in either.**
Beyond P1-1: `scripts/launch_full.py:203` sets `QNA_SCHEDULER_ENABLED=1` and spawns uvicorn (whose `app.py:99-102` starts its own `PipelineScheduler`), *and* constructs a second `PipelineScheduler` in-process at `:159-163`. The singleton guard in `scheduler.py:209-210` cannot deduplicate across processes, so two independent loops call `run_batch` every 15 minutes against the same account.
Separately — and this is the item no reviewer raised and I confirmed by grep — **neither scheduler performs any end-of-session flatten**: searching `scheduler.py` and `candle_scheduler.py` for `flatten`, `session_close` or `close_all_positions` returns nothing. Nothing in the scheduled loop closes positions at a session or trading-day boundary; only a kill-switch activation attempts a flatten, and I confirmed that attempt fails when no ExecutionManager is reachable (`RuntimeError: REAL-ONLY mode: no MT5 account connected`) and correctly reports `positions_open=UNKNOWN` rather than claiming success.
*Status:* **still open.**

**P1-3 · Per-trade risk is under-reported on the live order path — and the committed fix does not cover it.**
ReviewRisk claimed per-trade risk is under-reported ~27x via a stop-loss unit heuristic. **I reproduced the mechanism and the number is not stable:**
`checks.py:437-440` at `HEAD`:
```python
sl_pct = stop_loss
if stop_loss > 0 and entry > 0 and stop_loss >= 30:
    sl_pct = abs(entry - stop_loss) / entry * 100
```
EURUSD entry 1.10, stop 0.95 → true distance **13.636%**, reported **0.950%**, ratio **14.4x**. Stop 0.30 → 72.727% reported as 0.300%, ratio **242x**. So "~27x" is not a defensible single figure; the under-report ranges from 4.3x (stop 1.05) to 242x (stop 0.30) depending on the stop. ReviewSkeptic did not test it. I am recording it as **verified-in-mechanism, magnitude range 4x-242x**, attributed to my measurement rather than to ReviewRisk's 27x.

There is a second, larger defect the same function hid. `notional_value` was `abs(self.quantity * self.price)`. But the live caller sizes in **lots**: `autonomous.py:1760` sets `_contract_size = 100000.0` and `:1794` computes `max_lots = max_notional / (_contract_size * current_price)`. A 0.03-lot EURUSD order at 1.10 on 100k equity — true exposure 3.30% — was reported as **0.000033%** and returned **APPROVED**. Every size-based limit on FX was passing by roughly five orders of magnitude.
*Status:* **FIXED in `9ecbbc00`.** `notional_value` now multiplies by `contract_size` (default 100,000, matching every live caller), so 0.5 lots of EURUSD at 1.10 reports $55,000 rather than 0.55. Fixing it exposed three further defects, all fixed in the same commit: (a) the single-position cap was applying a 10% *allocation* limit to *notional*, which capped an FX book at 0.009 lots on a $10k account — a unit artifact, not a risk limit; it is now applied at the constitutional leverage multiple, with leverage checked separately; (b) risk level graded on gross notional, so every correctly-sized FX trade read EXTREME while its actual loss at the stop stayed small — grading now uses risk at the stop; (c) a position sized exactly at the limit computed to 0.5000000000000004% against a 0.5% cap and was vetoed by float noise, so the system rejected the precise size its own sizer targets — now compared with a relative tolerance.

**P1-4 · The permission gate has no multiple-testing correction.**
`trading_permission.py:21,23` enforce 1.30 / 200 with no selection correction. ReviewQuant simulated the observed OOS process (wr 0.374, payoff 1.672): a strategy whose *true* PF is exactly 1.00 reaches an observed PF ≥ 1.30 with probability 6.5% at n=131 and 3.4% at n=200; across 85 candidates the chance at least one clears the bar is ~100% and ~95%. Only at n≈500 does the family-wise false-positive rate fall to ~16%, and n≈1000 to ~0%. A DSR implementation exists at `engine/analytics/deflated_sharpe.py` and `engine/backtest/psr.py` but is **not** invoked by `trading_permission.py` or `measure_oos_evidence.py` — confirmed by grep by ReviewQuant.
*Failure mode:* the gate as written cannot distinguish a real 1.30 edge from selection noise. It is currently denying everything, so nothing is being wrongly permitted; the defect is that the gate is not yet capable of granting permission safely.
*Status:* **still open.**

**P1-5 · `reset()` bypasses the level-3 approval and cooldown that `deactivate()` enforces.**
`kill_switch.py:389-408`. `reset()` checks only a confirmation string, then unconditionally sets level NONE / status INACTIVE and flushes the shared file. `deactivate()` enforces `level_3_requires_approval` (`:648-655`) and the cooldown (`:657-670`). The confirmation string is a hardcoded literal at `kill_switch.py:34`.
*Failure mode:* one admin request clears the ACTIVE level_3 systemic halt now on disk, instantly, with no second approver and no cooldown; the audit log records "Emergency reset via confirmation" rather than the breach that caused it. Reachable over HTTP via `POST /kill-switch/reset`.
*Status:* **still open** (SecAudit correctly notes the role check is now fixed; the approval bypass is a separate defect).

**P1-6 · SEC-004 · `POST /api/risk-config/reset` has no role check at all.**
`risk_config.py:356-359`: `def reset_risk_config() -> dict[str, Any]` — no `Request` parameter, so FastAPI cannot enforce a role it is never told about. The sibling `PUT /risk-config` correctly calls `_require_admin` (`:299-307`). The reset writes `_DEFAULTS` over operator-tuned live limits, which feed `engine/risk/constants.py:68-78`.
*Exploit:* any authenticated principal, including a VIEWER token.
*Status:* **still open.**

**P1-7 · Unmeasurable drawdown coerced to a healthy zero inside a documented fail-closed gate.**
`manager.py:1042-1045` (post-`9da6d654` numbering):
```python
try:
    _dd = float(self.drawdown_monitor.current_drawdown or 0.0)
except Exception:
    _dd = 0.0
```
Gate 1 immediately above honors the documented fail-closed contract (`:1035-1041` catches any KillSwitch error and vetoes). Gate 2 does not: a drawdown that cannot be read is indistinguishable from a perfectly healthy book. `DrawdownMonitor.current_drawdown` also returns 0.0 whenever `self._peak <= 0`. The same idiom appears at `manager.py:705`.
*Status:* **still open.**

**P1-8 · `avg_rr` unmeasured-vs-zero clarified.**
`strategy_scorecard.py:156-173`. The R-multiple loop appends only when `sl > 0 and entry > 0 and risk > 0 and exit_px > 0`; empty means no qualifying trades, not a measured 0.0. `avg_rr = round(sum(rrs)/len(rrs), 3) if rrs else None`, and the scorecard's `_unmeasured` wrapper ensures a zero-trade bucket reports `None`. Downstream: `engine/agentic/strategy_evaluator.py` declares `avg_rr REAL` nullable and writes `None` from `_journal_avg_rr`; `analytics/pnl_evaluator.py` already uses `None` when no `t.rr > 0` rows exist.

*Status:* **resolved in code.**

**P1-9 · Test coverage does not cover the risk path.**
22 of 30 modules under `quant_nanggroe/engine/risk/` have zero test references (ReviewEngineer, matched on import path). Zero-coverage modules that are live and load-bearing include `veto_guard` — `GovernanceVetoGuard` is imported at module scope in `engine/execution/manager.py:29` and consulted on every order — plus `trailing_stop` (`autonomous.py:462`), `position_sizing` (`engine_production_bridge.py:499`), `live_mode_guard`, `position_sizing`, `kelly`, `atr_sl`, `checks`, `correlation`, `risk_parity`, `thesis_drift_guard`, `orderflow_monitor`, `vix_gate`, `causal_engine`. The guard's own logic is well-written and fail-closed; a regression in it would be caught by nothing.
*Status:* **still open.**

**P1-10 · Build and ship defects.**
`pyproject.toml:111-112` is a *comment*; there is no `[project.scripts]` table anywhere in the file, so an installed wheel has no entry point. `:118-119` packages only `quant_nanggroe*`, excluding `qna.py`, `launch.*` and `config/` — yet `engine/execution/builder.py:23-24` resolves the account config as `Path(__file__).resolve().parents[3] / "config" / "mt5_accounts.yaml"`, which does not exist in an installed package. `alembic.ini:9` sets `script_location = alembic` at a root directory that does not exist; real migrations are at `quant_nanggroe/database/alembic/`.
*Status:* **still open.** The consequence is fail-closed (the builder raises `RuntimeError` rather than trading unconfigured), so this is a shippability defect, not a safety defect.

### P2 — real, but lower consequence or already partly mitigated

**P2-1 · Kelly sizing assumes a 55% win rate against a measured 37.4%.** `hedge_fund/execution/orders.py:31` `DEFAULT_WIN_RATE = 0.55`, with `DEFAULT_AVG_WIN = 0.012` / `DEFAULT_AVG_LOSS = 0.008`. Sizing is anchored to an edge the OOS evidence does not support. (ReviewRisk.)

**P2-2 · `trade_count_today` increments only at close**, so the 5-trade daily cap does not cap entries. (ReviewRisk.)

**P2-3 · Two inverted live/paper defaults.** `engine/execution/builder.py:62-63` defaults `QNA_LIVE_TRADING` unset to **paper**; `hedge_fund/utils/config.py:43-52` resolves an unset `PAPER_TRADE` to **live**. I confirmed the repo `.env` sets `QNA_LIVE_TRADING=1` and contains no `PAPER_TRADE` line. (ReviewEngineer; key presence verified by me, values not printed.)

**P2-4 · 242 non-test silent `except Exception` handlers**, 180 of them in the risk/execution/money path (ReviewEngineer's AST scan; the briefing's 231 is stale). Many are benign; a substantial minority return a plausible neutral value from a safety-relevant function — `account_ledger.py:54` returns `{}`, `dcc_state.py:178` returns `False`, `drawdown.py:221` returns `1.0`, `causal_engine.py:372` returns `veto: False` with the reason string "fail-open" (whose own module docstring at `:10` claims fail-closed).

**P2-5 · `is_active` never reconciles.** `kill_switch.py:370-372` returns in-memory status without calling `_ensure_reconciled()`, and `live_mode_guard.py:56-58` gates on exactly that property. The module docstring at `kill_switch.py:37-40` claims *EVERY* instance reads the same file; that holds only when `configure_kill_switch_file()` has run in that process. (ReviewSkeptic.) Note this is now partially mitigated by fix #3 for the two hedge-fund modules.

**P2-6 · `reduce_only` orders bypass three gates on a self-asserted flag.** `autonomous.py:2183-2189`: a broker read failure raises, is swallowed by a warning handler, falls through to the local `self._position_tracker`, and `qty > 0` then means "something to close". Because the order carries `reduce_only=True` it skips the permission gate, the kill switch, and the duplicate-position check. (ReviewSkeptic, confidence 0.78.)

**P2-7 · SEC-003 · `config/mt5_accounts.yaml` is git-tracked despite an explicit ignore rule.** `.gitignore:54` matches it, but ignore rules do not apply to tracked files — I confirmed with `git ls-files -- config/mt5_accounts.yaml`. Contents are `${VAR}` placeholders today, so this is a *prospective* exposure: `config_manager.py:192-196` has a write path into that exact file, and any real literal written there is committable with `git add -A`. **This was not in the assignment's list of seven fixes and remains open.**

**P2-8 · SEC-005 · Audit log is append-only by convention only.** `security/audit.py:18-25` docstring claims "Immutable records (no UPDATE/DELETE operations)"; the implementation is a plain SQLite table with no hash chain, no HMAC, no signature. I grepped for hash/signature/prev in the module and found nothing. Anyone with filesystem access can rewrite or truncate history undetected.

**P2-9 · SEC-006 · Order audit records omit the acting principal.** `engine/execution/manager.py:504-509` `ORDER_SUBMITTED` records order_id, broker, symbol, side, quantity — no actor. `middleware.py:82-86` sets `request.state.user_id` on every `/api/*` request and it is dropped. After a real-money loss there is no way to attribute an order to a credential.

**P2-10 · SEC-007 · Unbounded order fields on the broker route.** `brokers.py:148-152` — raw `float(payload["quantity"])` with no positivity check, no ceiling, no lot normalization, no symbol allowlist. Missing keys fail closed with 400; the magnitude is unguarded. `schemas.py:84-94` `OrderRequest` bounds `quantity` with `gt=0` only. A sibling route in the same file shows the codebase knows how to bound these (`if _n < 1 or _n > 100`).

**P2-11 · SEC-008 · Rate limiter runs before auth and keys on attacker-controlled input.** `middleware.py:150-178` buckets on `sha256(Authorization header)`, falling back to client IP. An unauthenticated caller can send unlimited distinct `Authorization` values, each allocating a dict entry; pruning runs only every 100 requests and drops entries older than 60s. In-process only, so it does not protect a multi-worker deployment.

**P2-12 · SEC-009 · Compute-heavy backtest endpoints reachable by VIEWER.** `backtest.py:637` (`/walk-forward/batch`, fans out over every registered strategy) and `:559` (`/tune`, grid search) take no `Request` parameter and carry no role check.

**P2-13 · SEC-010 · API key comparison is a plain dict lookup, not constant-time.** `security/auth.py:242` — `self._api_keys.get(api_key)`. The JWT path at `:380-382` correctly uses `hmac.compare_digest`, so the codebase demonstrates awareness and simply did not apply it to the API-key store. Practical exploitability over a network is low.

**P2-14 · The COT guard returns `[]` on three distinct conditions** — no usable MT5 connection (`:180-184`), a `positions_get` exception (`:188-189`), and a genuinely empty book (`:192-193`). The caller at `autonomous.py:2560` logs an empty result at **debug** level as "COT guard skipped", so a broken broker read renders as a routine skip. (ReviewEngineer.)

**P2-15 · Two files named `qna_trade_journal.db`.** The code resolves the package copy (723 rows); the repo-root `data/qna_trade_journal.db` has an empty `trades` table. An operator opening the conventional `data/` directory — the one holding `trading_permission.json` and `kill_switch_state.json` — sees an empty journal. The path is `parents[1]/'data'/...`, so the two can drift with nothing detecting it. (ReviewOwner.)

**P2-16 · `scripts/verify_truth.py --check` exits 1 (STALE).** I ran it: `TRUTH.md STALE — repo state changed. Run: python scripts/verify_truth.py`, `EXIT=1`. The briefing stated this gate was green. Since the repo's own truth gate is red, any claim sourced from `TRUTH.md` — including the trading state this verdict rests on — is currently unverifiable through that path. The figures in this document come from re-running `measure_oos_evidence.py` directly against the journal, not from `TRUTH.md`.

**P2-17 · `phantom_gate.py` is RED BY DESIGN — and that is the gate working, not a regression.** I ran it: `PHANTOM GATE: 93 phantom module name(s) across 974 file(s); baseline = 77 | new = 16 | resolved since baseline = 0`, with 16 first-party phantom module imports not accepted in the baseline. Four of them are `quant_nanggroe.pipeline.factory` at `qna.py:873, 951, 967, 1096`. These are real broken references in first-party source; no install fixes them.

---

## Where the reviewers disagreed

**1. Aggregate shell vs. unbreakable gate — compatible facts, different severities.**
ReviewEngineer: the aggregate layer is a shell (P0-1 above). ReviewSkeptic: the permission gate itself is genuinely fail-closed and could not be broken.
*Both are correct and they do not conflict.* The gate is a single file-level boolean evaluated at the order boundary; it is well-built (`trading_permission.py` handles the NaN trap explicitly, and `mt5_broker.py:543` is a real terminal gate). The aggregate layer is not a single boolean — it is a dozen limits spread across `manager.py` and `checks.py`, most with zero call sites. A single fail-closed gate and a dozen partial limits are different failure modes with different fixes.
*Severity implication:* ReviewEngineer's reading is the correct one for a **future** where the gate opens. Today the closed gate makes P0-1 latent rather than live. I record P0-1 as P0 anyway, because "the only thing protecting the book is a boolean in one file" is itself the finding.

**2. Does the daily kill switch short-circuit the weekly and drawdown checks? — ReviewEngineer says yes; I measured no.**
ReviewEngineer: "the kill switch latches LEVEL_1 on a daily breach and then returns early before ever testing the weekly-loss or drawdown thresholds."
**I tested this directly and the claim is not correct as stated.** The three checks are three consecutive independent `if` statements in `_auto_check_kill_switch` with no `return` between them (`manager.py:1654-1676`). I ran the escalation path and the guard does fire:
```
after daily:    LEVEL_1  can_trade=False can_hold_positions=True
after weekly:   LEVEL_2  trigger=weekly_loss_exceeded auto=True
after drawdown: LEVEL_3  trigger=drawdown_exceeded
```
*What ReviewEngineer probably meant* — and this is a real defect — is that the **pre-fix** string-argument bug meant the weekly and drawdown breaches were *recorded* as LEVEL_1 and auto-expired, which is the substance of ReviewSkeptic's finding #2 and is now fixed in `9da6d654`. The escalation guard itself (`activate()`, `kill_switch.py:571-583`) is also real and blocks downgrades. Both mechanisms work as designed once levels are passed correctly.
*What survives from ReviewEngineer's concern:* the escalation-only guard means a LEVEL_1 already latched will not be *upgraded* by a later `activate(LEVEL_1)` call from a stale process, but a genuine LEVEL_2/LEVEL_3 breach does upgrade it, as measured above.

**3. Per-trade risk under-report: magnitude disputed; both defects now fixed.**
ReviewRisk: per-trade risk is under-reported **~27x**. ReviewSkeptic: did not test it.
*Resolved in favour of neither number exactly.* I reproduced the mechanism at `9da6d654` (`checks.py:437-440`) and measured a ratio of **14.4x** at stop 0.95 and **242x** at stop 0.30 — the ratio depends entirely on the stop. I also found a larger defect ReviewRisk did not name: `notional_value` omitted the FX contract size, so a 0.03-lot EURUSD order reported 0.000033% exposure instead of 3.30% and was APPROVED. Status: **both fixed in `9ecbbc00`** — the magnitude is 4x-242x depending on the stop, not 27x, and the notional defect was five orders of magnitude.

**4. The `83 of 85` strategy claim — ReviewQuant says the number is wrong; I checked and ReviewQuant is the one that is wrong.**
ReviewOwner reported 85 registered strategies, 7 journal buckets, 83 never measured. ReviewQuant measured `walk_forward_registry.json` at **83** entries and argued "83 of 85" does not match, and that `ensemble` is not in the registry.
*ReviewQuant compared the wrong denominator.* There are two registries. `data/walk_forward_registry.json` is the walk-forward registry (83 entries); the **runtime** strategy registry — what every UI surface and API consumer sees — is different:
```
runtime registered: 85
runtime strategies with any journal row: ['aroon', 'smc']
runtime strategies with ZERO journal rows: 83 of 85
```
**"83 of 85" is exactly correct** for the runtime registry, and ReviewOwner's number stands. ReviewQuant's 83 is a correct count of a *different, smaller* file, and their supporting point still stands independently and is important: `ensemble` — the bucket the entire report rests on — is not in the walk-forward registry either, so there is no auditable denominator for a multiple-testing correction across the arms that actually traded.

**5. Is `/api/accounts/ledger` a broken endpoint? — the briefing said yes; ReviewOwner said no, and ReviewOwner is right.**
Verified at `quant_nanggroe/api/app.py:356-359`:
```python
app.add_api_route("/api/accounts/ledger", trading.get_account_ledger,
                  methods=["GET"], tags=["Trading"], include_in_schema=False)
```
It is a deliberate `include_in_schema=False` compat alias bound to the same handler as `/api/trading/accounts/ledger`, which is precisely why it is absent from the OpenAPI schema. **Not broken.** ReviewOwner additionally resolved all 105 Next BFF proxies against the 180-path live route table and found 0 orphans. The phantom-endpoint audit findings are stale.

**6. Does the kill switch failing open on a *missing* state file constitute a defect? — ReviewSkeptic says yes; I conclude it is correct behaviour.**
ReviewSkeptic (P0): `_ks_read` returns `None` on `FileNotFoundError`, documented as "no activation recorded -> inactive", and `_reconcile` treats `None` as a return, leaving the switch INACTIVE. ReviewSkeptic's own note concedes the module is fail-closed on *corruption* but fail-open on *absence*, and calls that "backwards for a protective device."
**I tested it and I do not agree that absence should fail closed.** With `QNA_KILL_SWITCH_STATE_FILE` pointing at a nonexistent path, `KillSwitch().can_trade()` returns `True` and `is_active` is `False` — ReviewSkeptic is factually correct about the behaviour. But the alternative is worse. `configure_kill_switch_file()` (`kill_switch.py:108-119`) defaults the path to `parents[3]/data/kill_switch_state.json` on first call; a fresh install, a fresh container, or any test suite that has never called it has **no state file by design**. If absence meant halt, every new deployment would come up with an unremovable systemic level_3 halt and `can_trade() == False` everywhere, and no amount of correct operation would clear it. That is the mirror-image failure: a protection that fires when there is nothing to protect against, permanently.
*What ReviewSkeptic got right, and what is the real residual risk:* the danger is not a first-run file that never existed — it is a file that **existed and then disappeared**: a wrong `QNA_KILL_SWITCH_STATE_FILE`, a deployment that does not ship `data/`, a cleanup job, a truncated volume. The live file holds an ACTIVE `level_3`; losing it loses the halt with no alarm, and `configure_kill_switch_file()` will not re-create it because `path.parent.mkdir(parents=True, exist_ok=True)` runs inside `_ks_write`, not at configure time.
**My conclusion: the behaviour is correct, but ReviewSkeptic is right that it is under-defended.** Absence-on-first-run should not halt — agreed. Absence-after-existence must not silently resume trading — also agreed, and that is the actual gap. The fix is not to fail closed on `FileNotFoundError`; it is for `configure_kill_switch_file()` to create an explicit `{"status":"inactive"}` file at first configuration, so the switch always has a readable file, and for `_reconcile` to distinguish "never created" from "deleted while active" via a sibling marker written at activation time. Until then, this is a P1: **not** a P0, and not the fail-open the rest of ReviewSkeptic's report describes.

---

## The honest statistical picture

Everything in this section was re-measured here against `quant_nanggroe/data/qna_trade_journal.db` opened read-only, using the exact filter the measurement script uses (`scripts/measure_oos_evidence.py:117-121`).

### The nominal numbers, reproduced exactly

```
IN-SAMPLE  n=131  wr=36.64%  PF=1.587  net=+450.07  avgwin=25.34  avgloss=9.23  payoff=2.745
OOS        n=131  wr=37.40%  PF=0.999  net=-0.19    avgwin=3.76   avgloss=2.25  payoff=1.672
```

Against the gate: `MIN_OOS_PROFIT_FACTOR = 1.30`, `MIN_OOS_TRADES = 200` (`trading_permission.py:21,23`). The fold misses on both. `data/trading_permission.json` carries an empty `strategies` map *on purpose*, which forces `NO_STRATEGY_VALIDATED` for every strategy — the gate is working as designed and should stay that way.

### The effective sample is smaller than 131

The 131 OOS trades are not 131 independent observations. Measured on the 262 measured `ensemble` rows:

- **Lag-1 autocorrelation of the PnL series: +0.3509.** AR(1) effective sample size **125.9** of 262 nominal — about **63 per fold, not 131**.
- **Wald-Wolfowitz runs test: runs = 69 against 123.18 expected, z = −7.19.** The sequence is massively clustered. Every iid bootstrap or permutation reported for this fold therefore understates the confidence interval width.
- **7,250 overlapping `[open_time, close_time]` pairs** across 262 rows; median holding period **19.63 hours**, maximum **18.06 days**.

So "n=131 meets the sample floor" — the gate's own sufficiency test — is counting clustered observations as independent ones. The floor is met by an effective sample roughly half its nominal size, and that sample is not independent even of itself.

### The fold boundary leaks, and the split has no purge

The split is a bare chronological halving (`len//2`, `measure_oos_evidence.py:222`) with zero embargo. I measured the boundary directly: the last in-sample close is `close_time 1788387074`, and the first out-of-sample trade opened at `open_time 1788380118` — **6,956 seconds *before* it**. Trades spanning the boundary are in the out-of-sample fold. With a maximum holding period of 18.06 days, a correct walk-forward needs an embargo of at least that; ReviewQuant computed that a 1-max-holding embargo would purge 97 of the 131 in-sample trades. This design has none.

### The decay is monotonic and it is the strongest signal in the data

Splitting the 262 measured rows into thirds:

```
third 1  n=87  PF=1.620  wr=43.7%  avgwin=31.50  avgloss=15.08
third 2  n=87  PF=1.093  wr=29.9%  avgwin=3.34   avgloss=1.30
third 3  n=88  PF=0.882  wr=37.5%  avgwin=3.54   avgloss=2.41
```

The win rate barely moves; the average winner falls 89%. That is the signature of a one-off favourable payoff regime, not a decaying-but-real edge. It is also why the OOS break-even win rate (37.4287%) sits so close to the OOS win rate (37.4046%): the fold is winning at exactly the rate that yields zero.

### Profit concentrates in a handful of trades

Measured on the 334 closed `ensemble` rows (net +449.88, gross profit 1,400.68):

```
top  1  = 12.3% of gross   net without = +277.29
top  3  = 30.2% of gross   net without =  +26.19
top  5  = 44.9% of gross   net without = -178.65
```

Remove five trades and the bucket's sign flips. ReviewQuant adds that the whole book's top 20 trades supply 76% of gross profit and the top 10 supply 48.8%, and that the `ensemble` bucket's own maximum drawdown is −515.10 — the published −1852.90 is the *mixed-bucket* book, which blends `ensemble` with an `unknown` bucket running PF 0.866 / net −229.21. A claim whose sign is set by five trades, on a drawdown reported from a different bucket composition, is not a deployable result.

### The gate has no multiple-testing correction, and at n=131 that is decisive

No DSR, Bonferroni or FDR call exists anywhere in `trading_permission.py` or `measure_oos_evidence.py` (ReviewQuant, confirmed by grep). DSR implementations exist at `engine/analytics/deflated_sharpe.py` and `engine/backtest/psr.py` but are not on the promotion path.

ReviewQuant's simulation at the observed OOS process (wr 0.374, payoff 1.672) is the number that matters: a strategy whose **true** profit factor is exactly 1.00 reaches an observed PF ≥ 1.30 with probability **6.5% at n=131** and **3.4% at n=200**. Across 85 candidate strategies the chance that at least one clears the 1.30 bar is **~100% and ~95%** respectively. Family-wise safety needs n≈500 for a 16% false-positive rate and n≈1000 for ~0%.

**So the gate as written cannot distinguish a real 1.30 edge from selection noise.** It is denying everything today, which is why this is P1 rather than P0 — but the gate is not yet capable of *granting* permission safely, and that must be fixed before the numbers it is watching start moving.

### Every figure here is gross, because cost is unmeasured

`data/trading_permission.json` records `"slippage_measurable": false`. Realized slippage is computed in `engine/execution/fill.py:141,162` and `engine/execution/almgren_chriss.py:272` but never persisted — the `trades` table has no column for it. Every profit factor in this document, including the 0.999 that keeps the gate shut, is gross of transaction costs. With an OOS average winner of 3.758 against an average loser of 2.248, a cost of even ~0.3 per round turn would move OOS PF from 0.999 to roughly 0.87 and push in-sample 1.587 materially lower. The gate is being evaluated against an optimistic quantity. (I did not run that sensitivity myself; it is ReviewQuant's simulation.)

### What the evidence does and does not license

**It licenses:**
- The permission gate stays shut. On measured evidence that is not a close call.
- The ensemble bucket has no demonstrated out-of-sample edge at the required 1.30.
- The measured book is small, clustered, regime-dependent, and concentrated in five trades.
- The measurement tooling reproduces every published figure exactly, from a read-only journal. This is a real and load-bearing fact, and it is the reason the rest of this document can be trusted at all.

**It does not license:**
- "There is no edge anywhere." ReviewQuant is explicit that `p=0.996` does not license this: the paired bootstrap on (IS_PF − OOS_PF) is [−0.525, +3.964] and Welch t on IS−OOS means is p=0.314, so the **decay from 1.587 to 0.999 is not statistically significant either**. Both "no edge" and "strong edge" are unproven by this data. ReviewQuant's further point is that `p=0.996` is the right arithmetic on the wrong statistic — mean PnL when the claim rests on a payoff ratio — and the PF-targeted test gives p=0.50, i.e. a coin flip indistinguishable from zero edge.
- Any claim about the 83 strategies that have never traded. There is no data. This is the single largest gap in the evidence base.
- Any claim about costs, R-multiples, or whether a losing trade was cut early. Structurally unrecorded.
- Any claim about live broker behaviour. No MT5 session was opened for this review or for any of the six.

The honest summary: **the data cannot distinguish this strategy from a coin flip, and cannot distinguish the other 83 strategies from anything at all.**

---

## What is genuinely good

A review that only lists defects misrepresents this codebase, and this section is not padding.

**The measurement tooling is the most credibly-built artifact in the repo.** I ran `python scripts/measure_oos_evidence.py` and it reproduced every published figure exactly — book PF 1.071006 / net +197.69 / n=498 / maxDD −1852.90, in-sample PF 1.587198 / +450.07 / n=131, OOS PF 0.998969 / −0.19 / n=131. It opens the journal with a `mode=ro` SQLite URI and writes nothing. I independently recomputed profit factor from raw rows and got identical values. ReviewQuant, ReviewOwner and I all reproduced them independently. **There is no fabrication anywhere in the trading numbers, and that is rare.** Most repositories that publish a Sharpe ratio cannot do this.

**The script also refuses to hide its own bad data.** `measure_oos_evidence.py` discloses the unmeasured exits as a separate count, states that including them leaves profit factor unchanged at 1.071 but moves n from 498 to 358 and win rate from 27.11% to 37.71%, and reports the rejected sort key as a sensitivity (`by open_time`: in-sample PF 1.633 / OOS PF 0.765). That is a measurement tool arguing against its own headline. The published "as published / measured exits only" pair is exactly what an honest instrument looks like.

*Correction (2026-10-03):* this paragraph originally credited the script with disclosing "the 140 unmeasured exits". That number is **wrong**, and the script's own comment (`measure_oos_evidence.py:364-367`) records why — the old disclosure "described only one of them while labelling all of them outcome=loss. Measured: 224 are filed breakeven and 140 loss, so the rendered text was wrong for 61.5% of the rows it counted." The population is **364**, split 224 (`close_time IS NULL`, never closed) / 140 (`close_time IS NOT NULL`, closed but never priced). The tool retracted the figure; the prose had kept praising it.

**The fail-closed doctrine is real, and it has now been applied consistently.** `trading_permission.py` handles the NaN trap explicitly at the decision boundary. `veto_guard.py` is well-written and fail-closed. `builder.py:200` catches, logs, and fails closed. `trading_permission.py:87` denies. This is not a codebase that assumes errors away.

**`9da6d654` is the proof that the doctrine bites.** Seven fail-open paths were found by adversarial review and fixed in one commit, each with a mutation-checked test — including a fix for the exact idiom (`hasattr(state, "user_role") and ...`) that a previous commit had already fixed *piecemeal* in a different file. The fix was then generalized: `test_no_fail_open_hasattr_role_check_remains` scans the whole tree, and the only remaining hits are comments explaining why the idiom is wrong. That is the right way to close a bug class rather than an instance. SecAudit's remediation note called out the piecemeal fixing as the root cause; the tree-wide test is the response.

**The security posture is better than most retail trading systems.** `.env` is genuinely untracked (`.gitignore:49`, verified with `git check-ignore`). Both tracked env templates and `config/system_config.yaml` contain `${VAR}` placeholders only. `.dockerignore` excludes `.env` so the container build is clean. JWT validation uses `hmac.compare_digest` (`auth.py:380-382`). `require_role` (`auth.py:567-579`) is a correctly fail-closed helper and is now used on the endpoints that matter. `POST /api/credentials/apply` is ADMIN-gated via the fail-closed `getattr`-None path with a comment documenting why. Query limits across routes are bounded with `ge`/`le`. The audit module's SQL is parameterized, not interpolated. SecAudit enumerated all 24 mutating routes and found the authorization model coherent apart from the two it reported.

**The kill switch's honesty about its own limits is unusual and correct.** When `_reconcile` adopts a LEVEL_2 or LEVEL_3 from the shared file, it does *not* claim the book is flat — it calls `_mark_flatten_unverifiable` with `positions_open=UNKNOWN` and a message telling the operator to run `retry_flatten()`. I watched this fire during testing, including the case where the flatten attempt itself failed with `RuntimeError: REAL-ONLY mode: no MT5 account connected`, and the system reported `positions_open=UNKNOWN` rather than claiming success. The comment at `kill_switch.py:477-492` states the design rationale explicitly: *"Deliberately NOT auto-flattening here: `_reconcile()` runs from `can_trade()` inside `execute_order` on a hot path with a live event loop, where the flatten would re-enter `_reconcile` (recursion)."* A system that knows what it does not know, and says so in the state file, is doing the thing the rest of this document complains about elsewhere.

**ReviewOwner's read of the product is worth stating plainly, because it is the most useful thing any of the six said.** This is not a trading product and never was one. It is a trading *governance* product with no trade attached — fail-closed permission gates, an evidence-backed promotion gate, a cross-process kill switch, reproducible measurement tooling, and a hard separation between what is measured and what is claimed. That class has real buyers: fund compliance, prop-firm onboarding, broker risk desks. The trading is the part with no buyers and no measured edge. The measurement tooling in particular is the one thing here that is finished.

---

## UNVERIFIED

What nobody could determine without opening a live MT5 session — preserved in substance from all six reviews. **This section is part of the ship verdict, not a footnote.** Every item below is a live unknown about the system that would receive real money.

### Requires a live MT5 session (prohibited for this review, and correctly so)

**ReviewRisk:** whether the seven fail-open findings are exploitable against the live broker *today* — `trading_permission` denies all strategies, so the net effect today is the correct shut state and no order was attempted; the 723-row / 498-closed realized-book statistics and the walk-forward figures, which ReviewRisk took as given rather than recomputing; slippage and commission behaviour against the real broker, and **whether the real MT5 account is flat right now** — no terminal was opened and no positions were read; the CVaR and DCC-GARCH paths, `vix_gate`, `vol_regime_har`, `orderflow_monitor`, `thesis_drift_guard`, `trailing_stop`, `kelly.py`, `risk_parity` and `var.py` in depth — only the checkpoint code in `checks.py` that consumes them was read, not their internals; the dashboard rendering of any of these limits; whether `conftest.py`'s `QNA_LIVE_TRADING` scrub fully covers the test suite; and the exact broker symbol set, since `MT5_SYMBOL_MAP` falls back to `MT5_SYMBOL_DEFAULT=""` when the broker snapshot is empty.

**SecAudit:** whether MT5 would actually accept these orders on the real account — the `brokers.py` order path (SEC-001), the `enforce_trading_permission` terminal gate, and the `mt5_broker.place_order` → `order_send` call were verified by static reading only. `scripts/broker_diagnostic.py` and `scripts/forensic_layer0.py` were deliberately not run; the latter takes ~4 minutes per its module docstring. `.env` file ACLs — the file was readable but Windows permissions were not enumerated, so it is unknown whether it is restricted to the owner. Runtime exploitability of the fail-open idiom at `agents.py:197`/`:238` — `AuthMiddleware` does set `user_role` on every `/api/*` request, so the hole was latent in the current wiring; the code path was verified, not a live bypass. The test suite, linters, and any import were not run. Backtest CPU cost under load is reasoned from code shape, not measured. The 24-file mutating-route enumeration was grep plus targeted reads; `colony.py`, `debate.py` and `evolution.py:37` were classified from their signatures rather than a full body read.

**ReviewEngineer:** no MT5 session was ever opened, so every claim about broker-side behaviour — `builder.py`'s account auto-detect, the `hedge_fund` live-vs-paper resolution in a real terminal — is read from code and never observed at runtime.

**ReviewSkeptic, ReviewQuant, ReviewOwner:** ReviewQuant did not run any backtest, MT5 connection, or order path. ReviewOwner did not open MT5, send any order, or touch `data/kill_switch_state.json`.

### Requires data that does not exist

**ReviewQuant:** whether the in-sample fold parameters were tuned on the in-sample fold — the `trades` table has no params column, so there is no parameter snapshot and **how much of PF 1.587 is selection cannot be quantified**; whether the 15-symbol mix (USDJPY.vx 47, EURUSD.vx 45, … BTCUSD.vx 3) are comparable units, since no lot size is recorded and PF is summed across un-normalized symbols; the true P&L of the 140 unrecorded exits — `exit_price=0.0` makes them unrecoverable; whether `scripts/walkforward_runner.py`'s numbers matter, since it generates **synthetic** OHLCV at line 51 and was therefore excluded.

**ReviewOwner:** whether an out-of-sample edge exists in the untested strategies (no data); the live cost of any fill (no slippage recorded); and **whether the 101 in-window open positions were profitable or losses — they have no recorded exit.**

### Known methodological gaps in this review and the six before it

**Not run here:** the full test suite. The two new safety test files were run in isolation (`22 passed` at `HEAD`). Formatters and linters were not run.

**Not verified by any reviewer:** ReviewRisk's 27x per-trade under-report figure (I measured the mechanism and got a range of 4x–242x, not 27x); whether the contract-size omission in `notional_value` was known to anyone before this document — I found it and it is not in any of the six reviews.

**ReviewEngineer's line numbers** were measured before concurrent sibling edits; `manager.py` grew by 27 lines. I re-measured the drawdown fail-open and it is intact at `manager.py:1042-1045`.

**ReviewEngineer did not verify:** the 16.8% agent-layer reachability figure under *dynamic* imports (`council.py:54` and `health.py:225` use `__import__` / `find_spec` string targets, which a static AST walk cannot resolve); `phantom_gate.py`'s 16 red findings (I re-ran it); the reported 490-passed / 209-vitest figures (taken as reported, not measured).

**State I did not verify and am not asserting:** I did not open MT5, did not send an order, and did not modify `data/kill_switch_state.json`. The `checks.py` defect this document describes as in-flight at the time of writing has since been landed as `9ecbbc00` and verified green; sections above reflect that.

---

## Recommended order of work

Ordered by expected value per unit effort. The justification for the ordering is given, not assumed.

### 1. Journal schema instrumentation — do this first, it gates everything else

**Add `lot_size`, `stop_loss`, `take_profit` and a nullable-unknown `close_reason` to the `trades` table; wire the MT5 reconciliation path so no position leaves the journal unaccounted for.** One to three days.

**Why it goes first, concretely:** every other item is blocked on it, and this is not a judgement call.
- P1-3 (per-trade risk under-report) cannot be closed by fixing the guard alone — the guard reads a stop distance that does not exist on the row, so it falls back to a mandatory constant. Fixing the heuristic without fixing the schema makes the *unit* right and the *value* still absent.
- The payoff collapse (avg winner 25.345 → 3.758) is the central unexplained fact in the entire dataset and it is **unrecoverable in principle** without SL and size. Nobody can form a hypothesis about why the strategy decayed without knowing what it was risking per trade.
- Cost cannot be validated without size and fill price on the same row.
- The 155 auto-detected ghost exits and the 189 never-closed `ensemble` positions are the same defect as P0-4; the reconciliation path that closes them is the same work.

Nothing downstream is trustworthy until an R-multiple exists. ReviewOwner put it the same way: *the repo cannot answer "what did a client lose per unit of risk" for a single row.*

### 2. ~~Land the in-flight `checks.py` fix~~ — DONE in `9ecbbc00`

Landed and green. `notional_value` now multiplies by `contract_size`, the `sl_pct` heuristic decides by the caller's units rather than by magnitude, the single-position cap is separated from leverage, risk level grades on risk at the stop, and the per-trade comparison carries a float tolerance. The suite is **517 passed, 3 skipped, 0 failed**.

Its failure mode while in flight was informative and is worth keeping: making every fixture's notional 100,000x larger exposed that the existing test fixtures had been written against the broken arithmetic — `test_priced_order_is_still_approved` used 1,000 "units" of EURUSD, which under the old formula was $1,100 and under the correct one is $110,000,000. A test that only passed because the arithmetic beneath it was wrong is not a test of the thing it names.

The residual from this fix is **P1-3**, which is a schema problem, not a code problem: the guard now resolves the stop correctly *when one is supplied*, but the journal does not record SL, so on replay there is still nothing to supply. Fixing the unit made the absence legible; it did not fill it in.

### 3. Close P0-2 (`update_mtm`) and P0-1 (aggregate envelope)

Wire unrealized P&L into the kill-switch path through a real `update_mtm` caller, and move the position-count cap into `ExecutionManager`. Days.

Why third: these are the two items that make the risk system a control rather than a report, and they are prerequisites for any honest statement about maximum tolerable drawdown. They are not first because they are *latent* — the closed gate means nothing binds today, by construction. If the gate were opened with either still open, the answer to "how much can this lose" would be "unbounded."

### 4. Re-run the evidence with the corrected instrument, before touching thresholds

Once size and SL/TP are on the rows: re-run `measure_oos_evidence.py` to get R-multiples, then implement the ReviewQuant bar in order — (a) n≥500 OOS closed trades after embargo, not 131/200; (b) a purged, embargoed split with embargo ≥ the max holding period and the fold boundary placed on `open_time`, not `close_time`; (c) a block bootstrap (block≥5) as the reported CI, never iid; (d) performance reported per regime; (e) a family-wise correction wired into `trading_permission.py` from the DSR that already exists at `engine/analytics/deflated_sharpe.py`.

Days of work, months of compute. **Why fourth:** it is the only item on this list that could change the verdict, and it cannot start until items 1-2 are done or it will produce another number that cannot be interpreted.

### 5. Route every order through one gated ExecutionManager

`engine_production_bridge.py:435` (P0-5, bypasses the whole guard pipeline at 1% of balance) and `scripts/broker_diagnostic.py` (P0-6, zero guards, four live `order_send` calls). Also: give `_ks_read`'s missing-file case the explicit-creation treatment described in the disagreement section above. Days.

Why fifth: it is mechanical, well-understood, and the fix pattern already exists in this codebase — `9da6d654` did it for `brokers.py`. Nothing about it is a research question.

### 6. Fix the entry-point and packaging defects

Delete the four dead `quant_nanggroe.pipeline.factory` imports at `qna.py:873, 951, 967, 1096` (they are already red in `phantom_gate.py`); make zero-arg `python qna.py` and `run_qna.sh` fail closed instead of falling through to `run_hedge`; reconcile the inverted live/paper defaults in `builder.py:62-63` and `hedge_fund/utils/config.py:43-52`; add `[project.scripts]`; point `alembic.ini:9` at `quant_nanggroe/database/alembic/`. Hours to a day.

Why sixth: high operator-confusion cost, zero research cost, and two of the four items are already detected by a gate that is red by design and should stay red until they are fixed.

### 7. Call the COT guard from `run()`, and reconcile the schedulers

`autonomous.py:2549` — call `scan_and_close_conflicts` from `run()` as well as `run_batch()`, and add an end-of-session flatten to whichever scheduler is the live one. Fix `launch_full.py:203`'s double-scheduler. Days.

Why seventh: real, and it removes a protection that currently reports as working when it is not. Lower priority only because the COT guard's value is unmeasured — nobody has shown it would have closed anything profitable.

### 8. Close the remaining authorization and audit findings

SEC-004 (`/api/risk-config/reset` has no role check), SEC-006 (order audit records no actor), SEC-007 (tracked `config/mt5_accounts.yaml` — `git rm --cached`), SEC-005 (audit log has no tamper evidence). The `reset()` approval bypass on `kill_switch.py:389-408` (P1-5). The `hasattr` tree-wide sweep already exists as a test pattern — apply it to any future auth check. A day.

Why eighth: SEC-004 is a genuine authorization gap and should not wait much longer; SEC-003's tracked-credentials file is the only thing here with a path to leaking a broker password.

### 9. Test coverage on the risk path

`GovernanceVetoGuard` is imported at module scope in the live execution manager, consulted on every order, and has zero tests. So do `trailing_stop`, `position_sizing`, `live_mode_guard`, `kelly`, `atr_sl`, `checks`, `correlation`, `risk_parity`, `thesis_drift_guard`, `orderflow_monitor`, `vix_gate`, `causal_engine` — 22 of 30 risk modules. Days.

Why ninth and not higher: this is insurance against regression, not a current defect, and it is genuinely expensive across 22 modules. But `manager.py` is 1,898 lines with seven independent risk domains behind one class and a 1,375-line `run()` in `autonomous.py`; without this, no change to the risk path can be validated — the suite stays green through a regression in any of them. That is a precondition for doing items 3 through 7 safely, which is why it is not last either.

### 10. Decide the product

ReviewOwner's recommendation, which no other reviewer made and which is the only item here with a revenue implication: cut the trading claim entirely and package the fail-closed gate, permission evidence, kill switch and reproducible-measurement tooling as the product. Then delete or wire the execution agent, the 48 backend paths with no UI surface (the whole options suite, all RL endpoints, the entire memory-graph layer, signal generation), and the options/RL/memory-graph sprawl.

Why it is on this list at all: continuing the trading work is **strictly negative-EV** while the measured evidence stands at PF 0.999 and 83 of 85 strategies have never been measured. Funding the governance layer is the part that works. 192k lines of Python and 33k of TypeScript currently produce 85 registered strategies of which 2 have ever traded, and an "AI agent terminal" that is 7 regexes (`assistant.py:202-210`) with a non-streaming LLM call at `assistant.py:272`.

**What must not be done:** do not open the gate on the current evidence, and do not relax the 1.30/200 thresholds to make any existing result pass. ReviewQuant's simulation is the reason — at n=131 across 85 arms, a 1.30 pass is near-certain noise. The thresholds are the only thing currently protecting client capital, and the correct response to a strategy that misses them is to find a better strategy, not a lower bar.

---

*Compiled 2026-10-01 from six independent reviews against `9da6d654`, updated after `9ecbbc00` landed the FX contract-size fix. Figures re-measured where the commands are shown; reviewer claims are attributed where they were not. Where a reviewer was wrong, the correction is stated with the evidence. No live MT5 session was opened and no order was sent. Full suite at `9ecbbc00`: 517 passed, 3 skipped, 0 failed.*
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
