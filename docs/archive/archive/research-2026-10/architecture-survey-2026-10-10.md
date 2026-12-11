ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# Architecture Survey — E:\ Repos Against QNA (2026-10-10)

**Scope:** Read-only design-pattern survey of E:\ repositories for reuse by Quant-Nanggroe-AI (QNA). QNA is a **fail-closed, REAL-ONLY, MT5-deterministic** quant hedge fund. The survey covers 3 deep-dive repos and 11 glance repos. Findings are evidence-first, cited to actual paths.

**Verdict in one line:** QuantMuse is already fully ported (and its local registry is isolated — 8 builtins miss the main `StrategyRegistry`); freqtrade contributes two reusable *plugin* interfaces (`IProtection`, `IHyperOptLoss`) plus a clean `TimeRange` model but no walk-forward or regime layer at all; PyPortfolioOpt contributes a separable-objective-function pattern and CDaR/CVaR frontiers that QNA already partially wraps. The 11 glance repos are dominantly LLM-agent or UI systems whose execution models mismatch QNA's deterministic MT5 pipeline.

---

## Context: QNA's current architecture (baseline)

| Concern | QNA implementation | Source |
|---|---|---|
| Strategy registry | `StrategyRegistry` class-method registry; `@StrategyRegistry.register` decorator; module `__init__.py` autoloads all strategy modules | `engine/strategies/registry.py:38` |
| Walk-forward | `WalkForwardAnalyzer` (CPCV default, rolling, anchored) with per-fold re-fitting | `engine/backtest/walk_forward.py:83` |
| Walk-forward registry | `WalkForwardRegistry` storing `WalkForwardResult`, `oos_sharpes`, `insample_sharpes`, `compute_factor_exposures`, `sharpe_ci_to_registry`, `decayed()` | `engine/strategy/_registry_impl.py:137` |
| CPCV | `CombinatorialPurgedCV` | `engine/backtest/cpcv.py:125` |
| Regime detection | `KMeansRegimeStrategy` (cluster-based) | `engine/strategies/kmeans_regime.py:23` |
| Attribution | `FactorAttribution`, `FactorRegressionResult`, `FF5FactorModel` (rolling fama-french); `strategy_scorecard.attribution_of`; council attribution | `engine/backtest/fama_french.py:110`, `engine/analytics/strategy_scorecard.py:227`, `engine/analysis/factors.py:130` |
| Portfolio optimization | `portfolio/optimizer.py` (thin pypfopt adapter, lazy import) | `engine/portfolio/optimizer.py:3` |
| Drawdown monitor | `DrawdownMonitor` (current/max, `calculate_cvar_drawdown`, `estimate_recovery_time`, `calculate_risk_of_ruin`), constitutional 10% veto | `engine/risk/drawdown.py:41`, `engine/risk/manager.py:740-800` |
| Kill switch | `KillSwitch` (`KillSwitchTrigger.DRAWDOWN_EXCEEDED`, `AUTO_MAX_DRAWDOWN`) | `engine/risk/kill_switch.py:423` |

**Registered strategy count:** 93 `@StrategyRegistry.register` decorators across 88 strategy files in `engine/strategies/*` (`kronos_wrapper.py` holds 2 of them).

---

## 1. Deep Dive — `E:\QuantMuse`

### 1.1 What strategy registration pattern does it use?

QuantMuse uses a **manual, function-driven registry** — not a decorator. The registry is a *class with a module-level singleton* instance:

- `data_service/strategies/strategy_registry.py:5` — `class StrategyRegistry` with `register_strategy(cls) -> name`, `register_instance`, `create_strategy`, `get_strategy`, `list_strategies`.
- Global singleton: `strategy_registry = StrategyRegistry()` (`strategy_registry.py:152`).
- Strategies inherit `StrategyBase` (ABC; `strategy_base.py:19`) and are registered by calling `strategy_registry.register_strategy(MyStrategy)` from a bulk function:
- `builtin_strategies.py:359` — `def register_builtin_strategies()` registers 5 classes (`MomentumStrategy`, `ValueStrategy`, `QualityGrowthStrategy`, `MultiFactorStrategy`, `MeanReversionStrategy`) via `strategy_registry.register_strategy(...)`.

The contract: subclasses of `StrategyBase` implement `generate_signals(factor_data, price_data, **kwargs) -> StrategyResult` (`strategy_base.py:29-44`), where `StrategyResult` (`strategy_base.py:8-17`) is a dataclass of `selected_stocks`, `weights`, `parameters`, `performance_metrics`, `metadata`. There is also a parameter-schema validator (`get_parameter_schema` + `validate_parameters`) using a dict of `{type, default, min, max, options}`.

### 1.2 Are there strategies NOT registered in QNA's `StrategyRegistry` that should be?

**Yes — a concrete gap.** QNA ported QuantMuse's strategy framework into `engine/strategies/quantmuse/` (a tracked, in-repo subtree), but the port preserves QuantMuse's **two-registry** split, and **only the adapter is wired into QNA's main registry**:

- QNA-local QuantMuse registry: `quantmuse/registry.py:14` — `class StrategyRegistry` (QNA's own port) with singleton `strategy_registry = StrategyRegistry()` (`quantmuse/registry.py:126`).
- QNA-local builtins: `quantmuse/builtin.py:582` — `register_builtin_strategies()` registers **8** classes into the *local* registry: `QuantmuseMomentumStrategy`, `QuantmuseValueStrategy`, `QuantmuseQualityGrowthStrategy`, `QuantmuseMultiFactorStrategy`, `QuantmuseMeanReversionStrategy`, `QuantmuseLowVolatilityStrategy`, `QuantmuseSectorRotationStrategy`, `QuantmuseRiskParityStrategy`.
- The ONLY bridge to QNA's main registry is the adapter: `engine/strategies/quantmuse_adapter.py:29` → `@StrategyRegistry.register` with `name = "quantmuse_adapter"`.

**Evidence the 8 are not in the main registry:**
- `grep -rn "quantmuse" engine/strategies/registry.py` → empty (the main registry file contains no QuantMuse symbol).
- `grep -rn "Quantmuse\|quantmuse" engine/strategies/*.py` (the main strategies dir, excluding the `quantmuse/` subdir) → only `quantmuse_adapter.py` (which registers the single wrapper, not the 8).
- The 8 builtin classes live at `quantmuse/registry.py` import path `quant_nanggroe.engine.strategies.quantmuse.*`, and the strategies `__init__.py` auto-imports every `*.py` in `engine/strategies/` — `quantmuse_adapter.py` is imported (so `quantmuse_adapter` appears in the main registry), but the `quantmuse/` subpackage is **not** a `*.py` module at the top level, so its 8 classes are never auto-imported and never hit `@StrategyRegistry.register`.

**Who consumes the local registry?** Only two files, both inside the QuantMuse port itself:
- `engine/strategies/quantmuse/runner.py:41` — `strategy_registry.get_strategy(strategy_name)` (the *local* one).
- `engine/backtest/quantmuse_backtest.py:48` — `strategy_registry.get_strategy(strategy_name)` (imports the *local* registry per its module docstring).

`load_quantmuse_strategies()` (`quantmuse/loader.py:19`) — which calls `register_builtin_strategies()` and returns `strategy_registry.list_strategies()` — has **zero callers outside the `quantmuse/` subpackage**. It is dead code in the live path.

**Net:** 8 QuantMuse-derived strategies exist in QNA but are only resolvable through a local registry that the production pipeline does not touch. If the intent of the port was to make QuantMuse's factor strategies first-class QNA strategies (admitted by `WalkForwardRegistry` / `viable_strategies`), that wiring is incomplete. Three of the eight (`LowVolatility`, `SectorRotation`, `RiskParity`) are **additions** not present in upstream QuantMuse (`builtin_strategies.py:359-374` lists only 5), so those three are QNA-only and the gap is strictly about the 5 originals + 3 additions all sitting in the isolated registry.

### 1.3 Does QuantMuse have walk-forward / attribution / regime structure that QNA lacks?

**No.** QuantMuse has none of these. A repo-wide `grep` for `walk.forward|walkforward|WalkForward|regime|attribution` in `E:\QuantMuse/data_service/` returned zero matches. What QuantMuse has instead, and what QNA has *already* and exceeds:

| Capability | QuantMuse | QNA | Verdict |
|---|---|---|---|
| Walk-forward | **absent** | `WalkForwardAnalyzer` (CPCV/rolling/anchored) + `WalkForwardRegistry` with IS/OOS Sharpe, `compute_factor_exposures`, `sharpe_ci_to_registry`, `decayed()` | QNA already ahead |
| Regime detection | **absent** | `KMeansRegimeStrategy` + `correlation_regime.py` | QNA already ahead |
| Attribution | **absent** | `FactorAttribution` / `FF5FactorModel` (rolling regression), `strategy_scorecard.attribution_of`, council attribution | QNA already ahead |
| Parameter optimization | `StrategyOptimizer` (grid + scipy + differential_evolution; objectives: Sharpe/total_return/info_ratio) | `engine/backtest/hyperopt.py` | roughly parity — QNA's is more integrated |

QuantMuse's nearest analogue to attribution is `PerformanceAnalyzer._calculate_risk_metrics` (`performance_analyzer.py`), which computes Sharpe/Sortino/Calmar/max-drawdown but **not** factor regression. QNA's `fama_french.py` and `analysis/factors.py` cover that.

### 1.4 Reusable QuantMuse design patterns (non-copyable, as patterns only)

1. **`StrategyBase` preprocessor/postprocessor hook chain** (`strategy_base.py:71-89`) — `preprocess_data` → `generate_signals` → `postprocess_result` → `calculate_performance_metrics`. A clean four-stage pipeline contract; QNA's port already preserves this verbatim in `quantmuse/base.py`.
2. **Ensemble combiners as pure reducers over `StrategyResult` lists** (`strategy_runner.py:144-162`) — `_combine_equal_weight` / `_combine_performance_weight` / `_combine_voting`. Each takes `Dict[str, StrategyResult]` and returns a merged `StrategyResult`. Reusable as a *pattern* for combining QNA `StrategySignal`s.
3. **Parameter-schema validation dict** (`builtin_strategies.py:18-25`) — `{param: {type, default, min, max, options}}`. QNA's QNA-native strategies use a different `StrategyParameters` dataclass, but the *schema-driven bounds check* pattern is reusable for validating evolved params.
4. **Equity-curve drawdown series** (`backtest_engine.py:210` `_calculate_max_drawdown`) — `running_max; drawdown = (cur - peak)/peak; drawdown.min()`. Already present in QNA's `drawdown.py:170 update()`.

### 1.5 Execution-model mismatch

QuantMuse is an **equity/stock factor-long-short universe** engine: strategies consume a `factor_data: DataFrame` (one column per stock, rows = factor values) and `price_data: DataFrame` (one column per stock), and return `StrategyResult(selected_stocks, weights)`. QNA's `StrategySignal` is single-symbol, MT5-oriented. Copying is infeasible: the `selected_stocks`/`weights` return shape has no meaning in a single-symbol MT5 order flow. `FactorScreener`/`StockSelector` dependencies are deliberately excluded (quantmuse/README.md:28 — "No QuantMuse dependencies (FactorScreener, StockSelector) are imported").

### 1.6 Risk of copying QuantMuse code

- **License:** MIT — low direct risk, but copying stock-universe code into a single-symbol MT5 pipeline risks silent no-ops (`selected_stocks` empty → flat book → no trades logged → false-green coverage metrics).
- **Registry split:** blindly copying `register_builtin_strategies()` would register into the *local* registry and look "registered" while the production path still only sees `quantmuse_adapter` — a false-positive registration that would corrupt the 83-of-85-zero-journal-rows coverage gap in `ADVISOR.md:196-198`.

---

## 2. Deep Dive — `E:\freqtrade`

### 2.1 Summary verdict

freqtrade contributes **two reusable plugin interfaces** as pure contracts and a **clean `TimeRange` value object**, and a **loss-function registry** — all execution-model-agnostic. It contributes **nothing** for walk-forward (absent) or regime detection (absent). The hyperopt/backtest engine is **deeply coupled** to freqtrade's exchange-REST, `LocalTrade`, `Wallets`, and `PairLocks` execution model and is not portable.

### 2.2 Walk-forward optimization structure (hyperopt / backtesting / timerange)

**freqtrade has NO walk-forward module.** A repo-wide search for `walk.forward|walkforward|WalkForward|walk_forward` in `E:\freqtrade/` (excluding `.venv`, `__pycache__`, `.git`) returned **zero** matches. freqtrade separates these concerns:

| Concern | freqtrade path | Reusable contract? |
|---|---|---|
| Parameter search | `freqtrade/optimize/hyperopt/` (`Hyperopt` class; `HyperOptimizer`; Optuna) | Loss framework yes (2.4); Optuna integration no |
| Backtest (point-in-time) | `freqtrade/optimize/backtesting.py` `Backtesting` (123) | Engine no; `TimeRange` yes |
| Time-range model | `freqtrade/configuration/timerange.py` `TimeRange` (18) | **Yes — cleanly reusable** |

Key structures:
- `TimeRange` (`configuration/timerange.py:18`): `starttype/stoptype` (enum strings), `startts/stopts` (ints), plus `startdt`/`stopdt` (datetime) and `timerange_str`. A minimal, value-object time-range model — directly reusable as QNA's `BacktestWindow` model without any freqtrade imports.
- `Hyperopt` (`optimize/hyperopt/hyperopt.py:35`): `start()`, `run_optimizer_parallel()`, `get_asked_points()`, `evaluate_result()`. Optuna-coupled (uses `Trial`/`FrozenTrial`); **not** reusable without dragging Optuna + the whole data-pickle pipeline.
- Epoch post-filtering: `optimize/hyperopt_epoch_filters.py` — `hyperopt_filter_epochs()` with `_hyperopt_filter_epochs_trade`/`_duration`/`_profit`/`_objective`. This is a **filter over completed epochs**, not a train/test split — conceptually similar to QNA's `WalkForwardStability` but structurally distinct (no purge/embargo).
- Per-strategy hyperoptable parameter space: `strategy/parameters.py` — `BaseParameter` (30) / `IntParameter` (136) / `RealParameter` (193) / `DecimalParameter` (233) / `CategoricalParameter` (302) / `BooleanParameter` (358), each with `get_space(name)`, `range()`, `can_optimize()`. This is a **reusable declarative parameter-space pattern** — QNA's `StrategyParameters` has no range/space introspection.
- `HyperStrategyMixin` (`strategy/hyper.py:26`) + `detect_all_parameters()` (163) enumerate a strategy's hyperoptable params.

### 2.3 Regime detection patterns

**Absent.** A repo-wide grep for `regime|Regime` in `freqtrade/freqtrade/` returned zero matches. freqtrade has no regime-detection layer.

### 2.4 Signal composition / risk gate layers

freqtrade's layer cake (each is an `IStrategy` method, `strategy/interface.py:51`):

**Signal composition** — `populate_indicators` (229) → `populate_buy_trend`/`populate_entry_trend` (238/247) → `populate_sell_trend`/`populate_exit_trend` (256/266). Strategies return DataFrames with boolean columns tagged with `enter_reason`/`exit_reason`, joined via `merge_informative_pair` (`strategy_helper.py:6`). This is a **DataFrame-column signal algebra** — structurally unlike QNA's `StrategySignal` object model.

**Risk gates** — the closest reusable pattern:

```
# freqtrade/plugins/protections/iprotection.py:25
class IProtection(ABC):
    has_global_stop: bool
    has_local_stop: bool
    @abstractmethod
    def global_stop(self, date_now, side, starting_balance) -> ProtectionReturn | None
    @abstractmethod
    def stop_per_pair(self, pair, date_now, side, starting_balance) -> ProtectionReturn | None

# freqtrade/plugins/protections/iprotection.py:18
@dataclass
class ProtectionReturn:
    lock: bool
    until: datetime
    reason: str | None
    lock_side: str = "*"
```

Managed by `ProtectionManager` (`plugins/protectionmanager.py:20`) with `global_stop()`/`stop_per_pair()`/`validate_protections()`. Concrete plugins (`plugins/protections/`): `MaxDrawdown` (`max_drawdown_protection.py`), `CooldownPeriod`, `LowProfitPairs`, `StoplossGuard`.

`MaxDrawdown.global_stop` (`max_drawdown_protection.py:113`) reads `freqtrade.data.metrics.calculate_max_drawdown` and returns `ProtectionReturn` with a `lock` + `until` horizon. This is the **single most directly reusable design** in this repo: a small, composable gate returning (block?, unblocks-when, why, scope). QNA's `execution/guards/` (`cooldown`, `max_position`, `whitelist`) has three guards but their return types diverge (dict / bool / GuardCheckResult) — freqtrade's uniform `ProtectionReturn` is a cleaner contract.

Other per-trade overlays on `IStrategy`: `confirm_trade_entry` (354) / `confirm_trade_exit` (390) — pre-trade vetoes; `custom_stoploss` (442) / `custom_roi` (473) / `custom_entry_price` (502) / `custom_exit_price` / `custom_stake_amount` — dynamic per-trade overlays.

### 2.5 Edge module

**Removed.** `freqtrade/commands/optimize_commands.py:126-134`:
```python
def start_edge(args): raise ConfigurationError(
    "The Edge module has been deprecated in 2023.9 and removed in 2025.6. "
    "All functionalities of edge have been removed."
)
```

### 2.6 Reusable design patterns (freqtrade)

1. `IProtection` + `ProtectionReturn` (§2.4) — **high reuse value**, uniform gate contract.
2. `TimeRange` value object (`configuration/timerange.py:18`) — **high reuse value**, minimal.
3. `IHyperOptLoss` ABC (`optimize/hyperopt_loss/hyperopt_loss_interface.py:15`) — pluggable objective with 12 shipped loss classes (`SharpeHyperOptLoss`, `CalmarHyperOptLoss`, `MaxDrawDownHyperOptLoss`, `ProfitDrawDownHyperOptLoss`, `MultiMetricHyperOptLoss`, `OnlyProfitHyperOptLoss`, `SortinoHyperOptLoss`, `ShortTradeDurHyperOptLoss`, etc.). Reusable *pattern* as a loss-function registry.
4. `BaseParameter` parameter-space introspection — reusable pattern for declarative ranges.
5. Metrics `DrawDownResult` + `_calculate_daily_returns_from_balance` (`data/metrics.py:192`) — the "reconstruct a balance series from a starting balance + trade list, then derive returns" pattern.

### 2.7 Execution-model mismatch (freqtrade)

The backtest/hyperopt engine is inseparable from:
- `Exchange` / exchange-REST (`binance.py`, `bybit.py`)
- `LocalTrade` / `Wallets` / `PairLocks` (persistence layer)
- `Order` types + `Trade` model (`ft-types`)
- `PairListManager` (multi-pair universe selection)
- `stake_currency` accounting and fee model

QNA is **MT5, single-symbol, deterministic signal pipeline**. freqtrade is **multi-pair, exchange-REST, candle-loop**. The `IStrategy` DataFrame-column signal model (`populate_buy_trend` returning a boolean column) is structurally incompatible with QNA's `StrategySignal` objects.

### 2.8 Risk of copying freqtrade code

freqtrade is GPLv3 (`LICENSE`). QNA is a hedge fund — copying freqtrade code is license-contamination risk unless isolated behind a clean boundary. The ADVISOR.md precedent (lines 306-322) already shows QNA treating external repos as **lazy-import adapters** (QuantMuse, QLib, FinancePy, QuantDinger all lazy-import) — freqtrade should follow the same boundary. Copying `Backtesting.backtest` would import `freqtrade.exchange`, `freqtrade.persistence`, `freqtrade.wallets` transitively, contaminating QNA's module graph and coupling the MT5 path to exchange-REST internals.

---

## 3. Deep Dive — `E:\PyPortfolioOpt`

### 3.1 Summary verdict

PyPortfolioOpt is a **static mean-variance / CVaR optimization** library over a fixed asset universe. QNA already wraps it (`engine/portfolio/optimizer.py`, lazy-import) and already implements its drawdown/CVaR patterns (`engine/risk/drawdown.py`). The reusable value is **narrow**: the separable **objective-function pattern** and the **CDaR/CVaR-as-optimization-axis** formulation. The risk of copying is amplified by the known scipy/pypfopt incompatibility (ADVISOR.md §1).

### 3.2 Drawdown / risk metric computation patterns

| Function / class | Path | Pattern |
|---|---|---|
| `sample_cov` / `semicovariance` / `exp_cov` | `pypfopt/risk_models.py:172` | Covariance estimators returning `DataFrame`; `Covarian

```python
# risk_models.py:57
def fix_nonpositive_semidefinite(matrix, fix_method="spectral"): ...

# risk_models.py:412
class CovarianceShrinkage:  # Ledoit-Wolf, ORA, Constant-Correlation
    def levey_wolf(self): ...
    def oracle_approximating(self): ...
    def constant_correlation(self): ...
    def shrunk_covariance(self, delta): ...
```

**Reusable pattern:** the `fix_nonpositive_semidefinite` spectral-repair step before inversion — a defensive "repair a matrix that is theoretically PSD but numerically not" gate. QNA's `engine/backtest/risk_models.py` has no equivalent repair; copying the *pattern* (not the code) means: after computing a covariance, clamp negative eigenvalues to a floor before inverting.

### 3.3 Portfolio-level attribution calculation structure

`pypfopt/objective_functions.py` defines **separable objective functions** that take the weight vector `w` and return a scalar:

```python
# pypfopt/objective_functions.py:64-104
def portfolio_variance(w, cov_matrix): ...
def portfolio_return(w, expected_returns, negative=True): ...
def sharpe_ratio(w, expected_returns, cov_matrix, risk_free_rate=0.0, negative=True): ...
def quadratic_utility(w, expected_returns, cov_matrix, risk_aversion, negative=True): ...
def transaction_cost(w, w_prev, k=0.001): ...
def ex_ante_tracking_error(w, cov_matrix, benchmark_weights): ...
def ex_post_tracking_error(w, historic_returns, benchmark_returns): ...
```

Each is a pure function of `w` (+ params) — composable with any optimizer (cvxpy here). QNA's `mean_variance_optimizer` / `risk_parity_optimizer` hard-code their objectives; the *separable-objective* pattern is reusable as a way to swap risk models without touching the optimizer skeleton.

Black-Litterman (`pypfopt/black_litterman.py:100` `BlackLittermanModel`) is a view-injection step (`_set_Q_P`, `_set_pi`, `idzorek_method`) — useful only for a multi-asset Bayesian framework QNA does not have.

### 3.4 What's reusable for QNA's "no live max-drawdown guard" gap

**The gap already has a guard — it has a *repair* bug.** The constitutional 10% max-drawdown veto lives in `engine/risk/manager.py:740-800` (`P2a-RISK-TRUTH` block), and `DrawdownMonitor` in `engine/risk/drawdown.py:93` (`is_breached`) implements CVaR drawdown (`calculate_cvar_drawdown`, `drawdown.py:225`) and risk of ruin (`calculate_risk_of_ruin`, `drawdown.py:260`). But per `docs/SHIP_VERDICT_2026-10-01.md:208` (C4) the veto is blind:

- `DrawdownMonitor.__init__` sets `initial_equity=1_000_000.0` (`drawdown.py:57`, `manager.py:152`), which sets `_needs_rebaseline`; the first `update()` sets `_peak = equity` (`drawdown.py:109-112`).
- `manager.py:1345-1359` persists `risk:peak_equity`/`risk:current_equity` into `RiskState` — **but `DrawdownMonitor._peak` is never persisted or restored** (`_load_state` reconstructs `DrawdownMonitor` fresh). Every process start re-baselines.
- Documented repro: `dm._peak = 1000000.0` vs `RiskState.peak_equity = 1479.05` — the veto reads the blind store.

**Reusable pypfopt pattern for this gap:** the *risk-models-as-preprocessor* discipline — i.e., `fix_nonpositive_semidefinite` is applied **before** the metric is fed to the gate. The structural lesson for QNA is: **persist/restore `DrawdownMonitor._peak`** (mirror `risk:peak_equity` from `RiskState`), and gate on a non-finite `NaN`/`inf` (`drawdown.py:93` already has `is_breached`). The CDaR frontier (`efficient_cdar.py:15` `EfficientCDaR`) is *already* in QNA's `engine/backtest/risk_models.py:1235`; no new code needed.

**Do NOT port** `EfficientCVaR` (`efficient_cvar.py:15`) — QNA's backtest path already computes CVaR (`backtest/metrics.py` or `analytics/metrics.py:46`); adding a second cvxpy-based CVaR estimator duplicates a working module and re-introduces the scipy incompatibility recorded in ADVISOR.md §1 (`_LINKAGE_METHODS` missing vs installed scipy).

### 3.5 Execution-model mismatch (PyPortfolioOpt)

pypfopt is **static, single-period**: it consumes a `cov_matrix` + `expected_returns` vector and returns weights `[w1..wn]`. It has no time-series, no order flow, no MT5 symbol stream. QNA's pipeline is time-series → per-symbol `StrategySignal` → MT5 order. Mapping an `n`-asset optimizer output to a single-symbol MT5 signal requires fabricating an asset universe that QNA's execution layer never sees.

### 3.6 Risk of copying pypfopt code

- **Scipy incompatibility:** ADVISOR.md §1 (lines 12-23) records `HRPOpt` raising `TypeError: returns are not a dataframe` against the installed scipy; QNA works around it with `pytest.importorskip("pypfopt")` and a lazy-import boundary. Copying pypfopt's `EfficientCDaR`/`EfficientCVaR` directly re-introduces the `_LINKAGE_METHODS`/scipy failure surface.
- **License:** pypfopt is MIT, but its `cov_to_corr` / `exp_cov` paths pull in `numpy.linalg.eigh` which is **incompatible with the frozen NumPy in QNA's lock file** (per `ADVISOR.md:27-28` — "EF/Black-Litterman paths are skipped in CI when pypfopt is unavailable").
- **False coverage:** pypfopt's `efficient_risk(target_cdar)` accepts a target the caller must size from live equity — if `DrawdownMonitor._peak` is blind (§3.4), the target is fed blind, and the optimizer will "comply" with a stale capital base. Copying without the `_peak` persistence fix is a no-op guard dressed as safety.

---

## 4. Glance — 11 Repos

For each: **domain** | **relevant** (Y/N/partial) | **why / what's reusable** | **what kills porting** | **concrete copy risk**.

| # | Repo | Domain | Relevant? | Reusable pattern | Execution-model mismatch | Copy risk |
|---|---|---|---|---|---|---|
| 1 | `astra-quant-agent` | Crypto, OKX, multi-LLM council, deterministic risk | Partial | `council/attribution.py` (council seat performance attribution), `consensus.py` (parse → consensus), `routers/strategy/council.py` | LLM-council signal generation; OKX REST execution; NOT deterministic MT5 pipeline | AGPL-3.0 + Commons-Clause; council code assumes streaming LLM votes, not single-pass MT5 signals |
| 2 | `FinancePy` | Options/futures pricing, Greeks (Numba) | N (already integrated) | Nothing new — QNA has P1 adapters (`engine/risk/financepy_greeks.py`, `financepy_pricing.py`, `data/financepy_fetchers.py`) | GPL-3.0 license; Numba-jitted `Date` objects; QNA already lazy-imports and never copies (ADVISOR.md §5) | GPL contamination if copied; QNA deliberately excludes FinancePy source |
| 3 | `kalshi-ai-trading-bot` | Kalshi prediction markets, settlement-grounded edge measurement | N | "Measure edge honestly" discipline; SQLite telemetry schema; Streamlit dashboard | Binary-outcome (yes/no) markets; Kalshi API; zero relevance to QNA's MT5 FX/crypto spot position-sizing | MIT, but domain is binary-options settlement — copy would inject settlement-coupled logic |
| 4 | `OpenAlice` | Agent trading workspace, approval-gated primitives | N | Approval-gate *concept* only; no quant pipeline in source (TypeScript frontend + config) | Agent harness, not a trading engine; trading layer is "beta" (README itself) | Experimental; MIT; no strategy/risk code to copy |
| 5 | `open-bloomberg-terminal` | React financial terminal, CAPM, binomial options | N (panels already ported) | See ADVISOR.md §3 — `TerminalQuotePanel`, `TerminalMarkowitzPanel`, etc. already exist in QNA dashboard | UI-only (Next.js); pricing is educational (binomial lattice), not production risk | MIT; copying would duplicate already-ported panels |
| 6 | `OpenStock` | Stock screen recorder / dashboard (TypeScript) | N | None | Not an open-*stock-trading* engine; it's a screen recorder. Wrong domain entirely | N/A — not finance |
| 7 | `puck` | React visual page editor | N | None | Unrelated | N/A — not finance |
| 8 | `QuantDinger` | Python AI trading OS (strategy→backtest→paper→live) | N (already integrated) | QNA already has P1 adapter: `engine/strategies/quantdinger_adapter.py` (29 tests, `ADVISOR.md:124-130`). Wraps QuantDinger Strategy API V2 decision sources | QuantDinger is general Python strategies; QNA is MT5-deterministic. Already bridged as fail-closed adapter | MIT; already adaptered — no further copying needed |
| 9 | `TradeBobbyTerminal` | ICT/SMC macro terminal, Pine Script V6 (1900-line), free-data UI | N | Pine-industry structure, multi-factor confluence *concept* | Pine Script (TradingView) ≠ Python; terminal is a data aggregator, not a broker-coupled engine | MIT; Pine logic cannot port to MT5 signal pipeline |
| 10 | `tradingagents` | Multi-agent LLM trading framework (TauricResearch, arXiv:2412.20138) | N | Reflexion/debate prompt *templates* only | LLM agent-driven (LLM → decision → trade); QNA is deterministic signal pipeline | Apache-2.0; LLM prompts would inject non-deterministic reasoning into a deterministic pipeline |
| 11 | `turing-terminal` | React + Django + Firebase financial terminal | N | CRUD dashboard component patterns | UI/backend scaffolding (PostgreSQL, Firebase, SocketIO) — not a quant pipeline | MIT; no strategy/risk code |

---

## 5. Consolidated reuse matrix (design patterns only — DO NOT COPY CODE)

| QNA gap / need | best donor | reusable pattern (copy as pattern, not code) | why code can't move |
|---|---|---|---|
| QuantMuse strategies not first-class | `E:\QuantMuse` → already ported to QNA-local `engine/strategies/quantmuse/` | `StrategyBase` hook chain (preprocess→signal→postprocess→metrics) | QNA-local port already captures it; the *real* gap is registration wiring, not the pattern |
| StrategyRegistry gap (8 QuantMuse builtins isolated) | internal diagnosis | **None to import** | The local `quantmuse/registry.py` `strategy_registry` is a dead-end; fix = `load_quantmuse_strategies()` has zero production callers (grep empty outside `quantmuse/`) |
| Risk-gate plugin contract | freqtrade `IProtection` + `ProtectionReturn` | Uniform gate return `{lock, until, reason, lock_side}`; per-rule `global_stop`/`stop_per_pair` | freqtrade's `LocalTrade`/`Wallets` coupling |
| Walk-forward | QNA already owns it | N/A — freqtrade has none | — |
| Regime detection | QNA already owns it (`kmeans_regime.py`) | N/A — QuantMuse & freqtrade both absent | — |
| Attribution | QNA already owns it (`fama_french.py`, `factors.py`) | N/A — QuantMuse has none | — |
| Max-drawdown guard blind spot (C4) | PyPortfolioOpt `fix_nonpositive_semidefinite` discipline | Pre-gate matrix/equity repair + persist `_peak` | pypfopt is scipy-incompatible (ADVISOR §1) |
| Separable risk objectives | pypfopt `objective_functions.py` | `objective(w, cov_matrix) → scalar` pure-function pattern | Static optimizer, no MT5 symbol stream |
| Loss-function registry | freqtrade `IHyperOptLoss` | Pluggable `hyperopt_loss_function(backtest_stats, trade_count, ...)` ABC | Optuna-coupled |
| Point-in-time timerange | freqtrade `TimeRange` | Starttype/stoptype/ts value object | Clean — actually portable as a pattern |

---

## 6. Concrete recommendations (design-pattern level only)

1. **Fix the QuantMuse registration gap (QNA, not external).** `load_quantmuse_strategies()` in `quantmuse/loader.py:19` has zero production callers. Either (a) call it from `engine/strategies/__init__.py` so the 8 QuantMuse builtins populate the *local* registry at startup, then add `@StrategyRegistry.register` entries that proxy each local strategy into the main registry; or (b) delete the local registry + `loader.py` + `builtin.py` + `runner.py` + `ml_runner.py` and treat `QuantMuseStrategyAdapter` as the sole supported path. The current half-state (8 live classes invisible to the main `__init__` autoloader) is a silent coverage-corruption risk given `ADVISOR.md:196` ("83 of 85 registered strategies have 0 journal rows").

2. **Adopt freqtrade's `IProtection` / `ProtectionReturn` contract for QNA's `execution/guards/`.** QNA's three guards (`cooldown.py`, `max_position.py`, `whitelist.py`) return divergent types (`dict` / `bool` / `GuardCheckResult`). A uniform `ProtectionReturn(lock, until, reason, lock_side)` contract — copied as a *pattern* into QNA's own `engine/risk/` package — would make guards composable and fail-closed by construction.

3. **Adopt pypfopt's separable-objective-function pattern for QNA's optimizers.** `engine/backtest/optimizers/` hard-codes objectives. Refactor to `objective(w, cov_matrix) -> scalar` pure functions so `mean_variance_optimizer`, `risk_parity_optimizer`, etc., can share one skeleton. Do NOT import pypfopt here — QNA already has a scipy-incompatible trap (ADVISOR §1).

4. **Fix the blind drawdown veto (C4) — persist `DrawdownMonitor._peak`.** This is a **QNA internal bug**, not a porting item: `manager.py:1345-1359` persists `peak_equity` to `RiskState` but `DrawdownMonitor.__init__` (`drawdown.py:57`) re-baselines to `initial_equity=1_000_000.0` on every process start. The fix is to restore `_peak` from `RiskState.peak_equity` (with `float('nan')`/`inf` fail-closed collapse per `manager.py:757-761`). PyPortfolioOpt contributes nothing here — it is a repair-discipline pattern.

5. **Do NOT treat the 11 glance repos as signal-pipeline sources.** Their domains (LLM agents, UI, Pine Script, binary-option settlement, screen recorders) structurally mismatch QNA's deterministic MT5 single-symbol pipeline. At most, `astra-quant-agent`'s `council/attribution.py` and `tradingagents`'s debate prompt structure are method-level inspirations — not importable.

---

## 7. Evidence index (file:line refs)

### QuantMuse
- `data_service/strategies/strategy_registry.py:5` — `class StrategyRegistry`; `:152` singleton
- `data_service/strategies/strategy_base.py:19-44` — `StrategyBase` ABC + `generate_signals`
- `data_service/strategies/strategy_base.py:8-17` — `StrategyResult` dataclass
- `data_service/strategies/builtin_strategies.py:358-375` — `register_builtin_strategies()`, 5-class list
- `data_service/strategies/strategy_runner.py:8-71` — `StrategyRunner.run_strategy`; `:144-224` ensemble combiners
- `data_service/strategies/strategy_optimizer.py:10` — `StrategyOptimizer`; objectives `:136-200`
- `data_service/backtest/backtest_engine.py:28,48,210` — `BacktestEngine.run_backtest`, `_calculate_max_drawdown`
- `data_service/backtest/performance_analyzer.py:9,75,151` — `PerformanceAnalyzer` (no factor regression)
- `data_service/factors/factor_backtest.py:36-247` — `FactorBacktest` (multi-factor, IC `:295`)
- `data_service/factors/factor_screener.py:28,157,182,208,233` — `FactorScreener` built-ins
- `data_service/factors/factor_optimizer.py:20,26,85,105,151` — `FactorOptimizer` (scipy + genetic)
- QNA port: `engine/strategies/quantmuse/builtin.py:18-596` (8 classes), `:582-598` register body
- QNA port `engine/strategies/quantmuse/registry.py:14,126` — local `StrategyRegistry` + singleton
- QNA port `engine/strategies/quantmuse/loader.py:19-26` — `load_quantmuse_strategies` (zero callers)
- QNA adapter `engine/strategies/quantmuse_adapter.py:29,33` — `@StrategyRegistry.register`, `name="quantmuse_adapter"`
- QNA main registry `engine/strategies/registry.py:38,46` — class-method `@register` decorator; no QuantMuse symbols
- QNA main registry count: 93 `@StrategyRegistry.register` across 88 files in `engine/strategies/*.py`

### freqtrade
- `freqtrade/optimize/backtesting.py:123` — `class Backtesting`; `:1765` `backtest(start_date, end_date)`
- `freqtrade/optimize/hyperopt/hyperopt.py:35` — `class Hyperopt`; `start`, `run_optimizer_parallel`, `get_asked_points`, `evaluate_result`
- `freqtrade/optimize/hyperopt/hyperopt_optimizer.py:67` — `class HyperOptimizer`
- `freqtrade/optimize/hyperopt/hyperopt_interface.py:25` — `IHyperOpt` ABC
- `freqtrade/optimize/hyperopt_loss/hyperopt_loss_interface.py:15` — `IHyperOptLoss` ABC; 12 loss classes
- `freqtrade/optimize/hyperopt_epoch_filters.py:9` — `hyperopt_filter_epochs` (post-hoc, not WF)
- `freqtrade/strategy/parameters.py:30` — `BaseParameter`; `:136` `IntParameter`, `:193` `RealParameter`, `:233` `DecimalParameter`, `:302` `CategoricalParameter`, `:358` `BooleanParameter`
- `freqtrade/strategy/hyper.py:26` — `HyperStrategyMixin`; `:163` `detect_all_parameters`
- `freqtrade/configuration/timerange.py:18` — `class TimeRange`
- `freqtrade/strategy/interface.py:51` — `class IStrategy`; `:229-266` signal composition; `:354/390` confirm entry/exit; `:442/473/502/530/621` dynamic overlays
- `freqtrade/strategy/strategy_helper.py:6` — `merge_informative_pair`
- `freqtrade/plugins/protectionmanager.py:20` — `ProtectionManager`; `:50/68` `global_stop`/`stop_per_pair`
- `freqtrade/plugins/protections/iprotection.py:18,25` — `ProtectionReturn` dataclass; `IProtection` ABC
- `freqtrade/plugins/protections/max_drawdown_protection.py:16-133` — `MaxDrawdown` (uses `data.metrics.calculate_max_drawdown`)
- `freqtrade/plugins/protections/cooldown_period.py`, `low_profit_pairs.py`, `stoploss_guard.py` — concrete protections
- `freqtrade/data/metrics.py:130,165,192,207,292,306,337,357,378,403,427,451,474,497,534,567,609,638` — drawdown/Sharpe/Sortino/Calmar/SQN/expectancy/P-value
- `freqtrade/commands/optimize_commands.py:126-134` — `start_edge` raises `ConfigurationError` ("removed in 2025.6")

### PyPortfolioOpt
- `pypfopt/risk_models.py:57` — `fix_nonpositive_semidefinite`; `:172` `sample_cov`; `:206` `semicovariance`; `:281` `exp_cov`; `:412` `CovarianceShrinkage`
- `pypfopt/objective_functions.py:64-271` — separable objective functions (`portfolio_variance`, `portfolio_return`, `sharpe_ratio`, `quadratic_utility`, `transaction_cost`, `tracking_error`)
- `pypfopt/efficient_frontier/efficient_frontier.py:17` — `EfficientFrontier`; `:238` `max_sharpe`; `:418` `efficient_risk`
- `pypfopt/efficient_frontier/efficient_cdar.py:15` — `EfficientCDaR`; `:123` `min_cdar`; `:187` `efficient_risk(target_cdar)`
- `pypfopt/efficient_frontier/efficient_cvar.py:15` — `EfficientCVaR`; `:123` `min_cvar`; `:201` `efficient_risk(target_cvar)`
- `pypfopt/black_litterman.py:100` — `BlackLittermanModel`; `:545` `bl_weights`

### QNA (internal baseline)
- `engine/strategies/registry.py:38,46` — main `StrategyRegistry` + `@register`
- `engine/strategy/_registry_impl.py:137` — `WalkForwardRegistry`; `:144` `register`; `:292` `compute_factor_exposures`; `:335` `sharpe_ci_to_registry`
- `engine/strategy/registry.py:16-25` — re-export shim wrapping `_registry_impl`
- `engine/backtest/walk_forward.py:83,158,338,577,687` — `WalkForwardAnalyzer` (CPCV default, per-fold re-fit)
- `engine/backtest/cpcv.py:125` — `CombinatorialPurgedCV`
- `engine/strategies/kmeans_regime.py:23` — `KMeansRegimeStrategy`
- `engine/backtest/fama_french.py:110,79` — `FactorAttribution`/`FactorRegressionResult`; `:376` `FF5FactorModel`
- `engine/analysis/factors.py:130` — `FactorAttribution` (multi-factor regression)
- `engine/analytics/strategy_scorecard.py:217,227` — `attribution_of`
- `engine/portfolio/optimizer.py:3` — pypfopt adapter (lazy import)
- `engine/risk/drawdown.py:41,55,93,170,225,260` — `DrawdownMonitor` (CVaR `:225`, risk-of-ruin `:260`, recovery `:299`)
- `engine/risk/manager.py:740-800` — constitutional 10% drawdown veto (`P2a-RISK-TRUTH`)
- `engine/risk/manager.py:120,1345` — `update_drawdown`; `risk:peak_equity` persistence (does NOT feed `DrawdownMonitor._peak`)
- `engine/risk/kill_switch.py:423,131` — `KillSwitch` + `KillSwitchTrigger.DRAWDOWN_EXCEEDED`
- `engine/execution/guards/{cooldown,max_position,whitelist}.py` — existing guards (divergent return types)
- `engine/backtest/risk_models.py:1235` — QNA's CDaR (mirrors pypfopt's `EfficientCDaR`)
- `docs/SHIP_VERDICT_2026-10-01.md:208` — C4 blind drawdown veto (Peak never persisted)
- `docs/GAPS.md:313` — drawdown flatten/LEVEL-1 escalation bug
- `ADVISOR.md:96-103,124-130,206-216` — QuantMuse/QuantDinger/FinancePy/P1 adapter status

---

## 8. Methodology note

All findings are from static source inspection (file reads + `grep` over the repo trees). No code in any surveyed repo was executed. No QNA source file was modified. QNA test status (1914 passed / 0 failed, per task premise) was taken as given; this survey did not re-run tests. Where QNA already ports/re-implements a pattern from an E:\ repo (QuantMuse, QuantDinger, FinancePy, PyPortfolioOpt optimizer), the survey cites the QNA-native file rather than re-deriving.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
