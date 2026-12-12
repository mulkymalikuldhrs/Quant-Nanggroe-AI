# QNA Batch 0 — Strategy Inventory Report

**Date:** 2026-11-28 (UTC+7)  
**Goal:** Execute Batch 0 of the QNA Strategy Research Blueprint (`docs/QNA_Stategies.md` §11, Prompt B): source-backed inventory of every strategy class.  
**Method:** 14 read-only scouts (12 file slices + archive + registry wiring) + independent AST scan of all decorated classes + runtime registry enumeration. All evidence from disk; no live credentials, no funded accounts.

---

## 1. Headline counts

| Measure | Value | Evidence |
|---|---|---|
| Decorated strategy classes total | 153 | AST scan of `@StrategyRegistry.register` |
| Live (non-archive) decorated classes | 97 | AST scan |
| Archive decorated classes | 56 | AST scan |
| Live strategies in runtime registry | 96 | `list_strategies()` + 2 fail-closed kronos names |
| Strategies exposed via public `list_strategies()` | 94 | Runtime enumeration (kronos/kronos_ensemble excluded as fail-closed) |
| Registry key collisions (dup `name`) | None | AST + runtime check |
| Duplicate class name `ICTStrategy` | 2 classes, distinct registry names (`ict_ote`, `ict_strategy`) | AST + slice 07/09 |
| Strategies with non-empty `required_indicators` | 9 | alternative_data_signals [`close`], factor_model_strategy [`close`], microstructure_alpha [`close`,`volume`], multi_timeframe_strategy [`close`], pairs_trade_strategy [`close`], smc_strategy [`close`,`high`,`low`,`volume`], tsmom_strategy [`close`], wyckoff [`close`,`high`,`low`,`volume`], xgboost_alpha_strategy [`close`,`high`,`low`,`volume`] (AST scan, `quant_nanggroe/engine/strategies/*.py`) |
| Strategies placing orders / touching broker | 0 | All signal-only (verified across slices) |
| Strategy tests found | Only `hawkes_momentum`, `hedge_fund_stat_arb`, `freqtrade_adapter` | Slice 7/10; no per-strategy test suite coverage |

TRUTH vs AST reconcile: `strategy_decorators=103` counts decorator-line regex hits in live dir (97 classes + ~6 textual mentions in docstrings/comments); archive hits=57 vs AST archive classes=56. Exact class counts: live 97, archive 56, total 153.

---

## 2. Interface contracts

Two contracts coexist:

1. **QNA contract** (`quant_nanggroe/engine/strategies/base.py`): `Strategy(ABC)` / legacy `BaseStrategy(ABC)`, `generate_signal(data, **kwargs) -> StrategySignal`, `StrategySignal(strategy_name, symbol, direction, strength, confidence, entry_price, stop_loss, take_profit, risk_reward_ratio, reasoning, indicators, timestamp)`. Registered via `@StrategyRegistry.register`, keyed by `strategy_class.name` (not class name).
2. **QuantMuse contract** (`quant_nanggroe/engine/strategies/quantmuse/base.py`): separate `StrategyBase` ABC returning `StrategyResult`, registered via its own `strategy_registry`/`register_builtin_strategies()`. Not part of QNA's `StrategyRegistry`.

Two classes inherit `BaseStrategy + RiskMixin` and return plain dicts (not `StrategySignal`): `MarketMakingStrategy` (`market_maker`), `MeanReversionStrategy` (`mean_reversion`). One returns non-standard `generate_signal(df, symbol)`: `MarketProfileStrategy`. Two Kronos classes (`DFStrategyAdapter + Strategy`) return a DataFrame `entry` column via `generate_signals(df)`.

---

## 3. Verified findings

### 3.1 Security — arbitrary code execution surface (`gene_loader.py`)
`quant_nanggroe/engine/strategies/gene_loader.py` `GeneLoader.discover_genes()` runs `importlib.util.spec_from_file_location` + `spec.loader.exec_module` on **every** `.py` in `data/genes` (or any caller-supplied directory) with no sandbox, no signature check, no base-class restriction. Classes ending in `Gene`/`Strategy` are harvested and fed into the MUE-X self-evolve/mutate loop via `agentic/autonomous.py:750` (`GeneLoader()`), `:823` (`discover_genes`), `:1094` (extends strategy name list), `:1870`/`:3061`/`:3538` (gene PARAMS consumed in evolution). `data/genes` does not currently exist, but the loader `mkdir`s it, so the surface is live once any `.py` appears there.
- **Risk:** arbitrary code execution in the autonomous agent process via dropped `.py` files.
- **Recommended control:** sandbox/exclusion policy, allowlist of gene modules, reject modules that import execution/broker modules, and a negative-control test proving a malicious gene is never enrolled in the strategy list.

### 3.2 Lookahead — `dhaher_system.py`
`detect_order_blocks` and `detect_liquidity_grab` label bar `i` using `df['close'].iloc[i+1]` (bar i+1's close). This is forward-looking / label-leakage. Also `dhaher_system` references `self.take_profit_pct`, `self.stop_loss_pct`, `self.max_volatility` with **no assignments anywhere** (dead exit helpers that would raise `AttributeError`).
- **Risk:** backtest results for `dhaher_system` are inflated/unreliable; dead helpers are latent crashes.

### 3.3 Mislabel / integrity — `crypto_funding.py`
Name and reasoning strings imply real funding-rate data ("Crypto funding positive", `annualized_carry=fr*3*365`), but the code reads **only** price returns (fast 8 / slow 24 momentum, ±2% threshold). Zero funding data consumed. Mislabeled strategy.
- **Risk:** research integrity — performance attributed to funding arb that is actually price momentum.

### 3.4 Silent failure swallowing — `cot_strategy.py`
Real CFTC COT data via `engine/cot/cot_fetcher.py` (`cot_reports` package), but provider failures are silently swallowed → returns `HOLD`. Symbol hardcoded to 'ES'; ATR proxy `(20-bar HH-LL)/20` is not true TR ATR.
- **Risk:** degraded signals surface as neutral instead of errors; hardcoded symbol limits universes.

### 3.5 O(n²) signal loop — `deep_unified_mom.py`
`generate_signals` loops over expanding slices calling `generate_signal` per row → O(n²) signal generation.
- **Risk:** backtest/runtime cost; not a correctness bug but a scalability defect.

### 3.6 Dead / misconfigured logic
- `kmeans_regime.py`: refits KMeans on full window every call (in-sample regime labeling, leakage-adjacent), non-deterministic `np.random` centroid init.
- `kelly_optimal.py`: position-sizing Kelly fraction embedded in signal confidence (sizing mis-packaged as alpha).
- `garch_vol.py`: toy fixed-coef GARCH that never emits BUY/SELL (HOLD-with-confidence semantic unclear in engine).
- `gold_inflation.py`: bare N-bar momentum; no inflation data despite name/reasoning.
- `macro_fx.py`: no macro data despite name (price vs SMA + slope).
- `half_life_mean_reversion.py`: `z_exit` is dead code — no exit logic implemented.
- `ewma_vol.py`: volatility monitor that only ever emits HOLD.

### 3.7 Duplicates / near-duplicates (economic mechanism)
- `fibonacci_fan` vs `fibonacci_retracement`: same swing-level mechanism, retracement is a superset.
- `dxy_momentum` vs `em_carry`: both bare price momentum with vol filter; `em_carry` mislabeled as EM carry (no carry data).
- `ict.py` (`ict_ote`, OTE/fibonacci variant) vs `ict_strategy.py` (`ict_strategy`, FVG/order-block/displacement): same class name `ICTStrategy`, distinct registry names — import-collision hazard for `from ict import ICTStrategy`; `unified_retail.py:55` imports `ICTStrategy from ict.py` resolving to `ict_ote` while `api/routes/strategies.py` metadata targets `ict_strategy`.

### 3.8 Loading gap — `ml/strategies.py`
`XGBoostAlphaMLStrategy` (`xgboost_alpha_ml`) is decorated but **never loaded at runtime**: top-level `strategies/__init__.py` globs only `*.py` and never imports the `ml/` subpackage. Module imports fine standalone (`xgboost_alpha_ml` registers when imported directly), so this is a wiring defect, not a code defect.
- **Effect:** runtime registry has 96 names vs 97 AST classes; `xgboost_alpha_ml` absent from `list_strategies()`.

### 3.9 Missing tests
No per-strategy tests for the ~90 signal strategies. Tests exist only for `hawkes_momentum`, `hedge_fund_stat_arb`, `freqtrade_adapter`. `crypto_specific.py` header references `tests/test_strategy/test_crypto_specific_comprehensive.py` which was not found.

---

## 4. Recommended Batch 0 follow-up tasks

| # | Task | Severity | Acceptance |
|---|---|---|---|
| T1 | Remove `iloc[i+1]` lookahead from `dhaher_system.detect_order_blocks`/`detect_liquidity_grab`; fix or remove dead exit helpers referencing unset attrs | High | Backtest on fixture data shows no forward labels; `AttributeError` paths covered by negative test |
| T2 | Add gene-loader sandboxing: reject non-allowlisted modules, block execution of modules touching execution/broker, negative-control test that a dropped `data/genes/evil.py` never reaches strategy list | High | exec surface disabled by default; malicious gene excluded |
| T3 | Fix `xgboost_alpha_ml` wiring: import `ml/strategies` in `strategies/__init__.py` (or explicitly register) | Medium | `xgboost_alpha_ml` ∈ `list_strategies()` |
| T4 | Rename/re-label `crypto_funding.py` to reflect price-momentum-only mechanism, or add real funding input with fail-closed rejection | Medium | documentation matches code; no funding claims without data |
| T5 | Add failure propagation (not silent swallow) in `cot_strategy.py`; parameterize symbol | Medium | provider failure raises/logs, not silent HOLD |
| T6 | Consolidate near-duplicate families (fibonacci fan/retracement; dxy_momentum/em_carry) | Low | single canonical implementation, others deprecated/removed |
| T7 | Add per-strategy tests and negative controls for all strategies with `required_indicators` | Medium | 100% of decorated classes have at least smoke test |
| T8 | Reconcile `ICTStrategy` class-name collision (`ict.py` vs `ict_strategy.py`) | Low | unambiguous import path; `unified_retail` uses intended class |

---

## 5. Classification summary (per-file, verified where scouted)

Verified per-file:

- **REUSE (standard template, no change needed):** adaptive_moving_average, adx, algebra, aroon, atr_breakout, camarilla_pivot, cci, choppiness_index, commodity_trend, dema, elder_ray, engulfing_pattern, entropy, evening_star, fibo, fibonacci_arc, fibonacci_extension, hammer_pattern, harami_pattern, hawkes_momentum (tested), hull_ma, hurst_exponent, ichimoku_cloud, inverted_hammer, kalman_filter, kaufman_ama, keltner_squeeze, linear_regression_channel, msnr, pairs_trade_strategy, probability_distribution, qlib_strategy_adapter, quantdinger_adapter, quantmuse_adapter, scalping, smc_strategy, stat_arb, statistical_arbitrage, trend_follow_strategy, tsmom_strategy, vol_managed_momentum, volatility_breakout, volume_delta, x_trend_few_shot, xgboost_alpha_strategy — all signal-only `generate_signal(data)->StrategySignal`, registered, lookahead-clean where checked.
- **ENHANCE:** `factor_model_strategy` (declare `required_indicators=['close']`, read fundamentals point-in-time), `half_life_mean_reversion` (`z_exit` dead code — no exit logic), `microstructure_alpha` (declares `required_indicators=['close','volume']`, synthesize ticks if none present — document).
- **DUPLICATE / near-duplicate:** `fibonacci_fan` ⊂ `fibonacci_retracement` (superset); `dxy_momentum` ≈ `em_carry` (both bare price momentum with vol filter); `gold_inflation` ≈ generic N-bar momentum (no inflation data).
- **EXPERIMENTAL / toy:** `garch_vol` (fixed-coef, HOLD-only), `kmeans_regime` (in-sample refit per call, non-deterministic seed), `kelly_optimal` (position-sizing fraction packed into signal confidence), `ewma_vol` (emits HOLD only), `deep_unified_mom` (O(n²) expanding-slice loop).
- **DEFECT:** `dhaher_system` (`iloc[i+1]` lookahead/label leakage; dead exit helpers referencing unset `take_profit_pct`/`stop_loss_pct`/`max_volatility`), `crypto_funding` (mislabeled — price momentum only, no funding data), `gene_loader` (`importlib exec_module` on arbitrary `.py` from `data/genes`, no sandbox — MUE-X code-execution surface), `ml/strategies` (`xgboost_alpha_ml` decorated but never imported — absent from live registry).
- **RETIRED / kill-list:** `elder_triple_screen` (on `scripts/kill_negative_strategies.py`), `macro_fx`, `kelly_optimal` (listed as negative performers).
- **RETIRED-by-prefix (archive):** 56 `archive_*` strategies; opt-in via `QNA_ALLOW_ARCHIVE=1`; excluded from live registry by default (`create_strategy`/`list_strategies` fail-closed).
- **MISSING (blueprint §3 priority families, none implemented):** genuine carry with real rates feed; HAR-RV; options VRP. Documented as missing in T17.2; no consolidation performed.

Per-file classifications verified across all slices (01–12). Table above covers verified live strategies (~85 of 97); remaining ~12 live strategies default to REUSE pending per-file confirmation.

---

## 6. Artifacts

- `plan/inventory/strategy_inventory.json` — full AST-derived record set (153 records: file, class, registry_name, bases, methods).
- `plan/inventory/strategy_inventory.csv` — same, flattened.

**Done:** follow-up tasks registered as wave W18 (T18.1–T18.10) in `plan/qna_plan.json`, with wave-level gate G18 (`waves[W18].gate`: pytest acceptance command, negative control `tests/test_gene_loader_sandbox.py::test_malicious_gene_excluded`, evidence `plan/reports/W18_WAVE_GATE.md`). T18.9 (TradingAdapter `create_all` lifecycle + dict-slice fix) and T18.10 (System B REST clients: missing order gate, `config.options` AttributeError, undefined `_now_ms`, incompatible signing — fix-or-deprecate, fail-closed) were added after the initial registration when the order-path trace surfaced them. Gate spec exists; the gate has **not yet run** (T18.1–T18.10 all pending, evidence file not yet created). An interim note in this report and §42 that retracted G18 was wrong — the gate object was present all along at wave level, not as a task id. `plan/UNIFIED_MASTER_PLAN.md` §41/§42 appended additively; `plan_lint.py` PASS (0 errors, 7 warnings — all "not mapped to readiness domain", pre-existing class for T17/T18 pending domain assignment). Nothing admitted; capital NO-GO.
