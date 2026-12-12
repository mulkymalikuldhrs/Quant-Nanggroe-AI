> **ARCHIVED P2_SIGNAL_PATH_AUDIT.md — do not act on this file at the repo root.**
>
> Round P2. Superseded by docs/GAPS.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `P2_SIGNAL_PATH_AUDIT.md`.

---

# P2 — The live signal path, traced and measured

Every number below came from a command run against the repo, not from a
document. Read `TRUTH.md` first. Probe scripts were run read-only.

## The pipeline that actually runs

```
candle_scheduler.py:697  get_autonomous_pipeline()
  └─ autonomous.py run_batch
       ├─ validate OHLCV / stale veto
       ├─ regime detect
       ├─ RegimeStrategySelector.filter_strategies(min_compat=0.35)  :702
       ├─ _generate_signal  :712  -> _ensemble_signal  :1246
       │    ├─ list_strategies()                     :1284
       │    ├─ lifecycle.get_active_strategies()     :1285
       │    ├─ admitted_for_symbol(symbol)           :1301  (CPCV, fail-closed)
       │    ├─ _classify() name-substring buckets    :1259
       │    ├─ regime_priority hardcoded list        :1271
       │    ├─ StrategyEvaluator.is_strategy_enabled :1335
       │    └─ best_params_for() tuned injection     :1349
       ├─ EnsembleVoter.run()                        :747
       ├─ committee vote + RiskAgent VETO
       ├─ trading_permission.py:93  -> NO_STRATEGY_VALIDATED  (denies all)
       ├─ KillSwitch.can_trade()   orders.py:172  multipair.py:160
       ├─ RiskManager.check_trade()
       └─ order_send
```

`core/pipeline.py` QuantPipeline is **not** on this path. It has zero callers
(P1 confirmed). The nine `core/scoring/*` modules are live only because
`hedge_fund/portfolio/main.py:452` imports several of them directly.

## 1. Signal origin — 83 reachable strategies, filtered 3 ways

`list_strategies()` returns **83**. The registry file count is 87 decorators
across 85 files; the difference is duplicate registrations and non-importable
modules.

Three sequential filters, and each can silently admit nothing:

| Filter | Location | Measured effect |
|---|---|---|
| Regime compatibility | `autonomous.py:702` | Class is `RegimeStrategySelector`, not `RegimeStrategyFilter` — the name in older audits is wrong |
| CPCV allocation | `strategy_allocation.py:191` | EURUSD 3, XAUUSD 6, BTCUSD 7 admitted |
| `compatible_strategies is not None` | `autonomous.py:1318-1321` | empty ⇒ `return "hold", 0.0` — **fails closed correctly** |

The RegimeFilter import in the live path failed when probed with the
`RegimeStrategyFilter` name, confirming the class is `RegimeStrategySelector`
(`strategy_selector.py:82`).

## 2. The `_classify()` defect — 56 of 83 strategies mis-bucketed

`autonomous.py:1259-1269` buckets strategies by **substring match on the
strategy name**, defaulting to `"momentum"`.

Measured distribution:

| Bucket | Count |
|---|---:|
| momentum | 62 |
| mean_reversion | 10 |
| volatility | 6 |
| pattern | 5 |

**56 of 83 strategies contain no keyword from any list and fall through to the
`momentum` default.** That is 67% of the strategy set classified by a
fallback rather than by anything.

This is a correctness bug, not a cosmetic one. `gold_inflation` is a gold
macro strategy, `msnr` and `wyckoff` and `smc` are Smart Money Concepts
mean-reversion systems, `stat_arb` and `pairs` are statistical arbitrage, and
`carry_trade` and `em_carry` are carry — all of them land in `momentum` and get
weighted as trend-followers. In a `ranging` regime, `mean_reversion` is
weighted 1.5 and `momentum` 0.5, so a misbucketed mean-reversion strategy is
penalised 3x. In `trending_up` the same inversion applies.

The full list of 56 is in the probe output. Representative: `msnr`, `wyckoff`,
`smc`, `native_smc`, `ict_ote`, `stat_arb`, `statistical_arbitrage`, `carry_trade`,
`em_carry`, `gold_inflation`, `fundamental`, `factor_model_sdf`, `market_maker`,
`microstructure_alpha`, `keltner_squeeze`, `choppiness_index`, `kmeans_regime`,
`hurst_exponent`, `elder_ray`, `elder_triple_screen`, `ichimoku_cloud`,
`linear_regression_channel`, `cci`, `dmi`, `adx`, `amdx`, `tsmom`, `scalping`,
`quarterly`, `camarilla_pivot`, `bayesian_ridge`, `xgboost_alpha`.

**Action: WIRE.** Replace substring matching with a declared field on the
strategy class. Every strategy already has a `name`; adding an explicit
`category` attribute makes the mapping data instead of a guess. This touches
`engine/strategies/`, not `risk/`, so it is not money-path — but it changes
which strategies get traded, so it needs a regression test before and after.

## 3. `regime_priority` names mostly do not exist

The hardcoded lists at `autonomous.py:1271-1279` reference strategy names that
are not in the registry:

| Regime | Listed | Present | Missing |
|---|---:|---:|---|
| trending_up | 6 | 1 | momentum, trend_following_cta, parabolic_sar, aroon_strategy, dual_ma_crossover |
| trending_down | 4 | 1 | momentum, trend_following_cta, parabolic_sar |
| ranging | 5 | 4 | rsi_momentum |
| volatile | 4 | 3 | entropy_strategy |
| crisis | 2 | 1 | momentum_crash_filter |
| recovery | 2 | **0** | momentum, aroon_strategy |
| unknown | 5 | 3 | momentum, rsi_momentum |

`recovery` is the worst: **zero of two** listed strategies exist.

This is not fatal because `autonomous.py:1327-1329` back-fills from
`all_names` up to 15 candidates. The hardcoded list is therefore mostly
decorative — it reorders candidates that were going to be included anyway. The
real selection is the CPCV filter plus the 15-candidate cap.

**Action: WIRE or DELETE.** Either populate the lists with real names, or
delete them and keep only the CPCV filter. Keeping a list that is 0-100% stale
invites future readers to trust it.

## 4. Evaluation and closure

`StrategyEvaluator.is_strategy_enabled()` at `autonomous.py:1335` filters
auto-disabled strategies. Evidence in `data/strategy_eval.db`:

- `strategy_stats`: 46 rows
- **`profit_factor = inf` in 15 of 46 rows** — confirmed, and `inf` defeats any
  `pf > threshold` comparison
- `signal_outcomes`: 630 rows

Top-of-table by profit factor is therefore meaningless: the top 8 rows are all
`pf=inf`, several with **zero wins** out of 13, 6, 4, 3 and 2 trades. A strategy
with 0 wins and 0 losses produces `inf` profit factor, and `inf` sorts to the
top.

Sample rows confirm the evaluator is nonetheless disabling correctly — every
sampled row has `enabled=0` with a real `disable_reason`
(`Win rate 12.5% < 35%`, `Sharpe -1.77 < 0.5`). So the gate works; the
*reporting* is what is broken.

`data/tuning_results.json` is **MISSING** while
`autonomous.py:1349` calls `best_params_for(name, symbol)`. The call is
wrapped in try/except, so tuned-parameter injection is silently dead.

## 5. Ranking — the CPCV evidence covers 10 of 85 strategies

`data/cpcv_registry.json` holds 10 strategies across 3 asset classes
(`BTC-USD`, `EURUSD=X`, `GC=F`), threshold
`MIN_COMBO_PROFIT_SHARE = 0.35`, requiring `n_combinations >= 10`. All 30
entries have `n=14`, so every entry is judged.

`_resolve_live_name()` correctly strips the `archive_` prefix and verifies the
result is real live code. One entry, `archive_mean_rev`, resolves to `None`
because no live `mean_rev` exists, so it is dropped. The other nine resolve.

**Strategies actually admitted to trading:**

| Symbol | Admitted |
|---|---|
| EURUSD.vx | aroon, kaufman_ama, multi_timeframe |
| USDJPY.vx | aroon, kaufman_ama, multi_timeframe |
| AUDUSD.vx | aroon, kaufman_ama, multi_timeframe |
| XAUUSD.vx | amdx, aroon, gold_inflation, ict_ote, kaufman_ama, multi_timeframe |
| BTCUSD.vx | algebra, amdx, aroon, gold_inflation, ict_ote, kaufman_ama, multi_timeframe |

Union: **7 strategies**.

## 6. The finding that matters — 5 of the 7 admitted have negative OOS Sharpe

`wf_proven_bad()` returns `False` for all 7, so none is blocked. But reading
the actual `oos_sharpes` from `data/walk_forward_registry.json`:

| Strategy | Admitted for | OOS windows | Mean OOS Sharpe |
|---|---|---:|---:|
| algebra | BTCUSD | 1 | **+8.596** |
| amdx | XAUUSD, BTCUSD | 3 | **−8.002** |
| aroon | all five | 6 | **−4.661** |
| gold_inflation | XAUUSD, BTCUSD | 4 | **−3.909** |
| ict_ote | XAUUSD, BTCUSD | 4 | **−3.742** |
| kaufman_ama | all five | 7 | **+0.714** |
| multi_timeframe | all five | 6 | **+4.868** |

**5 of 7 admitted strategies have a negative mean out-of-sample Sharpe**, and
`aroon` is admitted for *every* symbol including EURUSD with a mean of −4.66.

Why `wf_proven_bad` misses them: it reads `oos_sharpes` and returns False when
the list is non-empty. It does not require the Sharpe to be positive. Let me be
precise about what that means — the function's job is "is this proven bad",
not "is this proven good", so a negative Sharpe is not strictly its contract.
But the CPCV gate and the WF gate then disagree in effect: CPCV profit-share
says proven-good, WF OOS Sharpe says the opposite, and only the weaker of the
two (WF-as-a-blocklist) is consulted.

`algebra` shows `+8.596` from a **single window**. A Sharpe of 8.6 on one
window is not a result; it is a small-sample artefact. The same value appears
under `mean_rev` in the registry, so the two keys share one window of data.

Also: **53 of 83** WF registry entries have no `oos_sharpes` at all.

## 7. The two gates consume different fields

| Gate | Requires | Source |
|---|---|---|
| `trading_permission.py` | `oos_profit_factor >= 1.3` **and** `oos_trades >= 200` | `data/trading_permission.json` |
| `strategy_allocation.py` | `combo_profit_share >= 0.35` **and** `n_combinations >= 10` | `data/cpcv_registry.json` |

The WF registry stores `oos_sharpes` — neither profit factor nor trade count.
So the field the permission gate demands **does not exist anywhere in the
evidence the system actually produces**. Promoting a strategy would require
hand-writing `oos_profit_factor` and `oos_trades` into the permission map,
because no pipeline computes them.

That is not a safety hole — it is fail-closed, so nothing slips through. It
means the promotion path is manual and undocumented, and a manual path into a
money gate is exactly the kind of thing that gets populated with optimistic
numbers.

## 8. The escape hatch

`strategy_allocation.py:243-244`:

```python
if os.environ.get("QNA_ALLOW_UNVALIDATED") == "1":
    return [s for s in all_strategies if s not in proven_bad]
```

Currently unset. When set, it returns **every strategy except proven-bad**,
discarding proven-good entirely. This bypasses the CPCV admission decision. It
does not bypass `trading_permission.py`, so the money gate still denies — but it
means the allocation layer stops narrowing candidates, and every unvalidated
strategy is fed to the signal stage.

**Action: owner decision.** Either delete the flag, or make it require a
matching unblock in the permission map so the two layers cannot disagree.

## Answers to the four questions

**WHY** do these strategies trade? CPCV combo profit share ≥ 0.35 on that
asset class, with at least 10 combinations, and not WF-blocklisted. Decided by
`strategy_allocation.py:224` and `:245`, called from `autonomous.py:1301`.

**HOW** is the signal formed? Up to 15 candidate strategies each return
`(type, confidence, reason)`; regime weights bias the aggregate; a hardcoded
priority list and a 15-cap decide which run; `EnsembleVoter` at
`autonomous.py:747` may override when consensus > 0.6.

**WHEN** does it run? On candle close, via `candle_scheduler.py:697`.

**WHERE** does it execute? `hedge_fund/execution/orders.py` and
`hedge_fund/multipair.py`, both gated by `trading_permission.py` and
`KillSwitch`.

## What would a strategy need to actually trade

Nothing currently does. The permission map is empty and the gate denies all 85.
To promote one you would need, in `data/trading_permission.json`:
`oos_profit_factor >= 1.3` and `oos_trades >= 200`, for that strategy, plus
evidence that the OOS sample is net of costs. No code path produces those
fields. Given `aroon` currently shows mean OOS Sharpe −4.66 and 5 of 7 admitted
strategies are OOS-negative, nothing in the current evidence set should be
promoted.

## Recommended order

| # | Action | Path | Gate |
|---|---|---|---|
| 1 | Declare `category` on strategies, replace `_classify()` substring matching | `engine/strategies/` | not money-path, but changes which strategies trade — needs a before/after regression test |
| 2 | Populate or delete the stale `regime_priority` lists | `engine/agentic/` | none |
| 3 | Make `profit_factor` finite in stored stats, or exclude zero-win rows from ranking | `engine/agentic/` | none |
| 4 | Decide `QNA_ALLOW_UNVALIDATED`: delete or align with the permission map | `engine/` | **money-path, needs GO** |
| 5 | Require positive mean OOS Sharpe, not merely presence of the list | `engine/strategy_allocation.py` | **money-path, needs GO** |
| 6 | Add a pipeline that emits `oos_profit_factor` and `oos_trades` net of costs | `engine/backtest/` | none |
| 7 | Fix or remove the dead `best_params_for()` call | `engine/agentic/` | none |

Items 4 and 5 are the ones that matter for real money and both need your GO.
Items 1-3 and 6-7 are ordinary engineering.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
