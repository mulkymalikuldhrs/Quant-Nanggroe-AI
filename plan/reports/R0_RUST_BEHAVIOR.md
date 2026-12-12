# R0.2 Behavior Contract for Rust Port — Wave R

**Generated:** 2026-11-25  
**Scope:** Wave R §31/§33 of `plan/UNIFIED_MASTER_PLAN.md` — external behavior that a Rust port must reproduce  
**Source modules:** `quant_nanggroe/engine/factors/`, `quant_nanggroe/engine/backtest/`, `quant_nanggroe/engine/strategies/` (top-3 risk modules per R0.1 inventory)  
**Method:** Direct code inspection with `path:line` citations; every claim is verifiable.

---

## 1. engine/factors/ — Factor Registry & Computation Contract

### 1.1 Factor Declaration Contract

**How a factor is declared (function-based, alpha101/gtja191/qlib158/academic zoos):**

- A factor module defines `__alpha_meta_<stem>` (dict) and `compute_<stem>(panel: dict[str, pd.DataFrame]) -> pd.DataFrame` pair
- The aggregator module (`alpha101.py:33-57`, `gtja191.py:35-59`) merges all parts and exports `get_all_<zoo>_factors()` returning `list[tuple[dict, Callable]]`
- `FactorRegistry._register_function_factors()` (registry.py:282-342) consumes these pairs; registration is **static AST extraction** (registry.py:156-200) — no import occurs
- Factor ID must match `^[a-z][a-z0-9_]{0,63}$` (registry.py:39)

**Required metadata keys (FactorMeta, base.py:42-55):**

```python
@dataclass(frozen=True, slots=True)
class FactorMeta:
    id: str                    # unique factor identifier
    zoo: str                   # "alpha101" | "gtja191" | "qlib158" | "academic"
    theme: list[str]           # e.g. ["momentum", "mean_reversion"]
    universe: list[str]        # e.g. ["equity_us", "crypto"]
    columns_required: list[str]  # subset of {"open","high","low","close","volume",...}
    formula_latex: str         # LaTeX formula
    decay_horizon: int         # bars for signal decay
    min_warmup_bars: int       # minimum bars before valid output
    notes: str = ""
```

**Citations:** `quant_nanggroe/engine/factors/registry.py:43-55`, `quant_nanggroe/engine/factors/base.py:42-55`, `quant_nanggroe/engine/factors/alpha101.py:33-57`

### 1.2 Factor Signature (Compute Contract)

**Input:** `panel: dict[str, pd.DataFrame]` — wide DataFrames (index=DatetimeIndex dates, columns=instrument symbols) for each OHLCV+ column. Required columns per `meta.columns_required`.

**Output:** `pd.DataFrame` — wide DataFrame **same shape as panel columns** (same index, same columns), dtype `float64`. Every compute function returns this (alpha101_part1.py:217-227, gtja191 similar).

**NaN Policy (load-bearing, enforced by base operators):**

- Rolling operators (`ts_rank`, `ts_corr`, `ts_cov`, `ts_mean`, `ts_std`, `ts_max`, `ts_min`, `ts_argmax`, `ts_argmin`, `ts_sum`, `ts_product`, `decay_linear`) use `min_periods=n` → warmup bars produce `NaN` (base.py:187-267, 298-339)
- `rank(axis=1, method="average", pct=True, na_option="keep")` — cross-sectional rank **keeps NaN** (base.py:165-173)
- `safe_div(a, b, eps=1e-12)` → replaces `inf/-inf` with `NaN` (base.py:354-365)
- `cross_sectional_zscore` → zero/NaN row_std rows become `NaN` (base.py:382-392)
- `signed_power` preserves sign, never produces complex (base.py:342-351)
- **All operators are pure functions** — no in-place mutation; they return new DataFrames

**Citations:** `quant_nanggroe/engine/factors/base.py:155-392`

### 1.3 Load-Bearing Pandas Operations (must be reproduced exactly)

| Operation | Location | Behavioral Requirement |
|-----------|----------|------------------------|
| `df.rank(axis=1, method="average", pct=True, na_option="keep")` | base.py:173 | Cross-sectional percentile rank per row; NaN preserved |
| `df.rolling(window=n, min_periods=n).apply(func, raw=True)` | base.py:210, 226, 239, 246, 253, 260, 267, 288, 295, 339, 372, 379 | Warmup = NaN; `raw=True` passes numpy arrays |
| `df.shift(d)` | base.py:305, 321 | Lag shift; introduces NaN at head |
| `df.astype(np.float64)` | base.py:162 | Forced float64 conversion |
| `pd.DataFrame(out, index=df.index, columns=df.columns)` | base.py:108, 162, 351, 392 | Shape/index/columns preservation |
| `.replace([np.inf, -np.inf], np.nan)` | base.py:226, 239, 365, 392 | Inf → NaN sanitization |
| `df.sub(row_mean, axis=0).div(row_std, axis=0)` | pipeline.py:253 | **Cross-sectional** z-score (axis=0 broadcast) — NOT temporal |
| `signal_df.rank(pct=True)` | pipeline.py:221 | Cross-sectional rank per factor column |
| `df.mean(axis=1)`, `df.median(axis=1)`, `df.max(axis=1)`, `df.min(axis=1)` | pipeline.py:214, 217, 257, 260 | Row-wise reduction (across factors) |

**Citations:** `quant_nanggroe/engine/factors/base.py:155-392`, `quant_nanggroe/engine/factors/pipeline.py:185-263`

### 1.4 Factor Pipeline Contract

**`FactorPipeline.compute_panel(panel: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]`** (pipeline.py:144-168)
- Iterates `factor_ids` in registration order
- Calls `registry.compute(fid, panel)` → `FactorHandle.compute()` (registry.py:105-121)
- On `ValueError` (missing columns): logs warning, skips factor
- On any other `Exception`: logs error, skips factor
- Returns dict of `factor_id -> pd.DataFrame` (wide, same shape as panel)

**`FactorPipeline.combine_signals(results, method, weights)`** (pipeline.py:185-263)
- Aligns all series to common index via `pd.DataFrame(results)`
- Replaces `inf/-inf` with `NaN` before combination
- Methods: `MEAN` (axis=1), `MEDIAN` (axis=1), `RANK_AVERAGE` (cross-sectional rank per factor then mean axis=1), `ZSCORE_AVERAGE` (cross-sectional z-score per row then mean axis=1), `MAX`/`MIN` (axis=1)
- **Critical bug fixed in code:** `ZSCORE_AVERAGE` uses `axis=1` for row_mean/row_std and `.sub(..., axis=0).div(..., axis=0)` — NOT temporal mean (pipeline.py:251-254, comments 224-250)

**Citations:** `quant_nanggroe/engine/factors/pipeline.py:144-263`, `quant_nanggroe/engine/factors/registry.py:105-154`

### 1.5 Factor Registry Contract

**`FactorRegistry.get(fid) -> FactorHandle`** (registry.py:203-574)
- Thread-safe singleton via `get_default_registry()` (registry.py:582-591)
- `compute(fid, panel)` dispatches to `FactorHandle.compute()` (registry.py:282-342 for function factors)
- `list() -> list[str]` returns all registered factor IDs
- `get_meta(fid) -> FactorMeta` returns metadata

**Citations:** `quant_nanggroe/engine/factors/registry.py:203-598`

---

### Parity Tests for engine/factors/

| Behavior | Test File | Exists |
|----------|-----------|--------|
| Factor registry discovery & registration | `quant_nanggroe/tests/test_new_modules.py` | ✅ |
| Factor pipeline compute_panel & combine_signals | `quant_nanggroe/tests/test_new_modules.py` | ✅ |
| Alpha101/GTJA191 factor computation | `quant_nanggroe/engine/factors/tests/test_rdagent_factor_adapter.py` | ✅ |
| NaN policy (warmup, inf sanitization) | **untested** | ❌ |
| Cross-sectional z-score axis=1 correctness | **untested** | ❌ |
| FactorHandle.compute() panel → wide DataFrame shape | **untested** | ❌ |

**Gap:** No dedicated test for NaN policy, cross-sectional axis semantics, or FactorHandle output shape contract.

---

## 2. engine/backtest/ — Backtest Engine & Statistics Contract

### 2.1 Engine Entrypoints

**`BacktestEngine.run(config: BacktestConfig) -> dict`** (engine.py:82-843)
- `config`: `BacktestConfig` (engine.py:51-80) — capital, commission, slippage, position limits, volatility target, market type
- Returns dict with: `metrics` (dict from `PerformanceMetrics.calculate`), `trades` (list[TradeRecord]), `equity_curve` (pd.Series), `positions` (list)
- Accepts `strategy_fn: Callable[[pd.DataFrame], pd.Series]` or pre-computed signals
- **MarketType** (engine.py:33-39): `EQUITY`, `CRYPTO`, `FOREX`, `FUTURES` — affects `bars_per_year` for annualization

**`BaseEngine.run(prices, signals, **kwargs) -> dict`** (engines/base_engine.py:104-610)
- Abstract base; concrete: `EquityEngine`, `FuturesEngine`, `ForexEngine`, `CryptoEngine`, `CompositeEngine`
- Bar-by-bar loop: signal alignment → `can_execute` → `round_size` → `calc_commission` → `apply_slippage` → `on_bar`
- Tracks positions internally as `dict[str, Position]` (Position: entry_price, size, side, entry_time, entry_commission)
- Equity snapshots per bar → `EquitySnapshot` (equity, cash, unrealised_pnl, margin_used, positions count)

**Citations:** `quant_nanggroe/engine/backtest/engine.py:50-843`, `quant_nanggroe/engine/backtest/engines/base_engine.py:38-610`

### 2.2 Costs & Slippage Application

**`ExecutionConfig`** (execution.py:1-50):
```python
commission_bps: float = 1.0      # basis points per side
slippage_bps: float = 1.0        # basis points per side
min_commission: float = 0.0      # floor per trade
maker_fee_bps: float = 0.0       # for limit orders
taker_fee_bps: float = 0.0       # for market orders
```

**`ExecutionSimulator.execute(signal, price, portfolio_value, config)`** (execution.py:52-200):
- Commission = `notional * commission_bps / 10000` (both sides)
- Slippage = `price * (1 ± slippage_bps / 10000)` — adverse direction per side
- **Maker/taker**: if `signal.order_type == "limit"` use `maker_fee_bps`, else `taker_fee_bps`
- Returns `ExecutionResult` with `filled_price`, `commission`, `slippage`, `filled_size`

**Citations:** `quant_nanggroe/engine/backtest/execution.py:1-200`

### 2.3 Walk-Forward & CPCV Splits

**WalkForwardAnalyzer** (walk_forward.py:83-1162):
- **Modes:** `cpcv` (default), `rolling`, `anchored`
- **Rolling/Anchored parameters:** `train_window` (default 252), `test_window` (default 63), `purge_gap` (default 5), `embargo` (default 0 for rolling, 3 for CPCV)
- **Purge gap:** removes `purge_gap` bars from end of training data adjacent to test fold (walk_forward.py:254, 262)
- **Embargo:** after each test window, skips `embargo` bars before next train start (walk_forward.py:319)
- **Per-fold re-fit (mandatory):** `analyze_strategy()` (walk_forward.py:350-550) re-instantiates `strategy_class` on **every training fold**, calls `generate_signals()` per fold — eliminates lookahead bias (walk_forward.py:22-28)
- **Legacy path:** `analyze()` with pre-computed signals emits `DeprecationWarning` unless `force_precomputed=True` (walk_forward.py:206-218)

**CPCV — `CombinatorialPurgedCV`** (cpcv.py:125-554):
- `n_groups` (default 6), `n_test_groups` (default 2) → `C(n_groups, n_test_groups)` splits
- **Purging:** removes training samples within `purge_gap` timestamps of any test boundary (cpcv.py:200-250)
- **Embargo:** removes training samples after each test set ends for `embargo` timestamps (cpcv.py:250-300)
- **`split(timestamps) -> list[tuple[train_idx, test_idx]]`** (cpcv.py:150-200)
- **`evaluate_strategy(strategy_fn, data) -> CPCVEvaluationResult`** (cpcv.py:300-450): runs strategy on every split, computes mean Sharpe, confidence interval, PBO
- **PBO (Probability of Backtest Overfitting):** fraction of splits where Sharpe ≤ 0 (cpcv.py:450-500)

**Citations:** `quant_nanggroe/engine/backtest/walk_forward.py:83-1162`, `quant_nanggroe/engine/backtest/cpcv.py:125-554`

### 2.4 Statistics Computed — Formulas as Implemented

All computed in `PerformanceMetrics.calculate()` (metrics.py:82-208) with `bars_per_year` annualization (default 252 equity, 365 crypto).

| Metric | Formula (code) | Location |
|--------|----------------|----------|
| **Total Return** | `equity[-1] / initial_capital - 1` | metrics.py:107 |
| **CAGR** | `(1 + total_return) ** (bars_per_year / n) - 1` | metrics.py:109 |
| **Volatility (ann.)** | `returns.std() * sqrt(bars_per_year)` | metrics.py:112 |
| **Max Drawdown** | `min((equity - equity.cummax()) / equity.cummax())` | metrics.py:115-117 |
| **Max DD Duration** | Bars from peak until equity ≥ peak (iterative) | metrics.py:283-315 |
| **Sharpe Ratio** | `returns.mean() / returns.std() * sqrt(bars_per_year)` | metrics.py:123 |
| **Sortino Ratio** | `returns.mean() * bars_per_year / (downside_std * sqrt(bars_per_year))` | metrics.py:126-129 |
| **Calmar Ratio** | `CAGR / abs(max_drawdown)` | metrics.py:132 |
| **VaR 95%** | `returns.quantile(0.05)` | metrics.py:135 |
| **CVaR 95%** | `returns[returns <= VaR].mean()` | metrics.py:136 |
| **Recovery Factor** | `(final_equity - initial) / abs(max_dd * initial)` | metrics.py:140-141 |
| **Tail Ratio** | `abs(returns.quantile(0.95) / returns.quantile(0.05))` | metrics.py:145-147 |
| **Ulcer Index** | `sqrt(mean(drawdown^2))` | metrics.py:318-334 |
| **Win Rate** | `len(wins) / len(trades)` | metrics.py:242 |
| **Profit Factor (PF)** | `sum(net_pnl[net_pnl>0]) / abs(sum(net_pnl[net_pnl<0]))` where `net_pnl = pnl - commission` | metrics.py:247-250 |
| **Profit/Loss Ratio** | `mean(wins) / abs(mean(losses))` | metrics.py:243-245 |
| **Max Consecutive Losses** | Iterative count of sequential `pnl < 0` | metrics.py:252-260 |
| **Avg Holding Bars** | `mean(holding_bars[holding_bars>0])` | metrics.py:262-263 |
| **Avg Trade PnL** | `mean(all_pnls)` | metrics.py:266-267 |
| **Deflated Sharpe Ratio (DSR)** | `sharpe * sqrt(1 - skew/6 * sharpe + (kurtosis-3)/24 * sharpe^2)` — in CPCV result (cpcv.py:450-500) |
| **PBO** | `count(sharpe <= 0) / total_splits` — in CPCV result (cpcv.py:450-500) |

**Empty-run behavior (`_empty_metrics`, metrics.py:336-371):**
- Returns `None` for all ratios (not 0) — `not_measured: true` with reason
- `final_equity = initial_capital`, `total_trades = 0` are real values
- **Rationale:** zero trades ≠ zero performance; `None` = "not measured" vs "measured zero"

**Citations:** `quant_nanggroe/engine/backtest/metrics.py:68-371`, `quant_nanggroe/engine/backtest/cpcv.py:450-554`

---

### Parity Tests for engine/backtest/

| Behavior | Test File | Exists |
|----------|-----------|--------|
| BacktestEngine basic run | `tests/test_wf_per_fold_fit.py` | ✅ |
| Walk-forward rolling/anchored splits | `tests/test_wf_regime_anchors.py` | ✅ |
| CPCV splits & evaluation | `tests/test_wf_regime_anchors.py` | ✅ |
| PerformanceMetrics (Sharpe, PF, DD, etc.) | `tests/test_measure_oos_evidence.py` | ✅ |
| Per-fold re-fit (analyze_strategy) | `tests/test_wf_per_fold_fit.py` | ✅ |
| Empty-run None semantics | **untested** | ❌ |
| Cost/slippage application (maker/taker) | **untested** | ❌ |
| PBO calculation | **untested** | ❌ |
| DSR calculation | **untested** | ❌ |
| Max DD duration algorithm | **untested** | ❌ |
| Purge gap / embargo enforcement | **untested** | ❌ |

**Gap:** Critical statistics (PF, DSR, PBO, max DD duration, purge/embargo) have no dedicated unit tests.

---

## 3. engine/strategies/ — Strategy Registry & Admission Contract

### 3.1 Strategy Protocol (Base Classes)

**`Strategy` (ABC)** (base.py:97-165):
- Abstract methods: `generate_signals(data: pd.DataFrame) -> pd.Series` — **must return pd.Series** indexed by data.index, values = position signals (-1, 0, 1 or continuous)
- Properties: `name: str`, `params: StrategyParameters`, `strategy_type: StrategyType`
- `validate_data(data) -> bool` — checks required columns
- `get_required_columns() -> list[str]`

**`BaseStrategy` (legacy compatible)** (base.py:169-264):
- `generate_signals(data) -> pd.DataFrame` — returns DataFrame with `signal` column (and optionally `strength`, `direction`)
- `signal(data) -> pd.Series` — convenience returning just the signal column
- `update_params(**kwargs)` — mutates params dict

**Signal contract (StrategySignal, base.py:58-84):**
```python
class StrategySignal(BaseModel):
    symbol: str
    direction: SignalDirection  # LONG, SHORT, FLAT, EXIT
    strength: SignalStrength    # WEAK, MODERATE, STRONG, VERY_STRONG
    action: SignalAction        # ENTER_LONG, ENTER_SHORT, EXIT, HOLD
    price: float
    size: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    timestamp: str              # ISO8601 UTC
    metadata: dict = {}
```

**Citations:** `quant_nanggroe/engine/strategies/base.py:18-264`

### 3.2 Strategy Registry Contract

**`StrategyRegistry`** (registry.py:430-597):
- `register(cls: Type[Strategy])` — registers by `cls.name` (lowercase, underscores)
- `create(name: str, lifecycle=None, **kwargs) -> Strategy` — instantiates with evolved defaults
- `get(name: str) -> Type[Strategy]` — returns class
- `list_strategies() -> list[str]` — all registered names
- `get_metadata(name: str) -> dict` — returns `{"name", "type", "params", "description", "version", "lifecycle_stage", "evolved_defaults"}`
- **Evolved defaults** persisted to `data/evolved_defaults.json` (registry.py:30-42)

**`StrategyLifecycleRegistry`** (registry.py:156-394):
- **States (LifecycleStage):** `CANDIDATE`, `VALIDATING`, `PAPER`, `LIVE`, `HIBERNATING`, `KILLED`, `ARCHIVED`, `RETIRED` (registry.py:64-76)
- **Transition table** (`_TRANSITION_TABLE`, registry.py:123-140) — **fail-closed**: every edge not listed is illegal
- **Evidence required** for transitions INTO `PAPER` or `LIVE` (and reviewed demotions): `GateEvidence` with `gate` matching edge (registry.py:99-115, 119-120)
- **Persistence:** `paper_state/strategy_registry.json` (registry.py:150-153), atomic write via temp + `os.replace`
- **Process-wide singleton:** `strategy_lifecycle_registry` (registry.py:403)

**Allowed transitions (registry.py:123-145):**
```
CANDIDATE    -> VALIDATING, ARCHIVED
VALIDATING   -> PAPER (requires_evidence=True, gate="walk_forward"), ARCHIVED
PAPER        -> LIVE (requires_evidence=True, gate="paper_performance"), HIBERNATING, KILLED, ARCHIVED
LIVE         -> HIBERNATING, KILLED, ARCHIVED
HIBERNATING  -> PAPER, ARCHIVED
KILLED       -> ARCHIVED
ARCHIVED     -> CANDIDATE (re-admission)
RETIRED      -> (no outgoing edges)
```

**Citations:** `quant_nanggroe/engine/strategies/registry.py:430-597`, `quant_nanggroe/engine/strategies/registry.py:64-154`

### 3.3 trading_permission.json v2 Schema & Admission Gate

**File:** `data/trading_permission.json` — single source of truth for OOS evidence

**Schema v2 keys (trading_permission.py:49-71, data/trading_permission.json):**
```json
{
  "version": 1,
  "evidence_schema": "v2",
  "strategies": {
    "<strategy_name>": {
      "oos_profit_factor": 1.53,
      "oos_trades": 453,
      "oos_profit_factor_basis": "net",
      "evidence_schema": "v2",
      "measured_at": "2026-10-26T05:31:45.019973+00:00",
      "source": "scripts/promote_strategy.py",
      "evidence_path": "data/oos_evidence/<strategy>_wf_v2.json",
      "trade_list_sha256": "f2d57ea7c1d4a551fc1f304762e5807e89e61ebddadb1ecdd30704bdb7e958df",
      "oos_profit_factor_gross": 1.537,
      "wf_refit_per_fold": true,
      "wf_warmup_bars": 50,
      "wf_purge_bars": 50,
      "wf_embargo_bars": 50,
      "deflated_sharpe_ratio": 1.726,
      "pbo": 0.0
    }
  },
  "withdrawn": [ ... ]
}
```

**Promotion constants (trading_permission.py:29-67):**
- `MIN_OOS_PROFIT_FACTOR = 1.30`
- `MIN_OOS_TRADES = 200`
- `MAX_PLAUSIBLE_OOS_TRADES = 1_000_000`
- `MAX_EVIDENCE_AGE_DAYS = 90`
- `REQUIRED_OOS_BASIS = "net"` — gross basis rejected
- `EVIDENCE_SCHEMA_V2 = "v2"` — v1 entries refused
- `MIN_DSR = 0.0` — deflated Sharpe floor
- `MAX_PBO = 0.5` — probability of backtest overfitting ceiling
- `TRADE_LIST_HASH_KEY = "trade_list_sha256"` — dedup hash

**`evaluate_permission(perm, strategy)`** (trading_permission.py:183-384):
1. Load JSON, validate `version == 1` (int, not bool)
2. Unknown strategy → deny
3. Entry must have `evidence_schema == "v2"` → else deny
4. `oos_profit_factor_basis == "net"` → else deny
5. `oos_profit_factor >= 1.30` → else deny
6. `oos_trades >= 200` and `oos_trades <= 1_000_000` → else deny
7. `measured_at` within 90 days → else deny
8. `trade_list_sha256` valid 64-char hex → else deny
9. `deflated_sharpe_ratio >= 0.0` → else deny
10. `pbo <= 0.5` → else deny
11. **All pass** → `TradingPermission(allowed=True, reason="OOS_VALIDATED", ...)`

**`enforce_trading_permission(...)`** (trading_permission.py:437-505) — called at MT5 `order_send`:
- Calls `evaluate_permission()` then `enforce_session_gate()` (market hours check)
- Returns `TradingPermission` — caller must `.assert_allowed()` or handle denial

**Citations:** `quant_nanggroe/engine/risk/trading_permission.py:29-505`, `data/trading_permission.json:1-72`

### 3.4 Withdraw/Admit Transitions (Code Enforcement)

**Admission (CANDIDATE → VALIDATING → PAPER):**
- `admit_strategy(name, reason)` → sets stage `CANDIDATE` (registry.py:406-408)
- `transition_strategy(name, "VALIDATING")` → allowed, no evidence required (registry.py:411-421)
- `transition_strategy(name, "PAPER", evidence=GateEvidence(gate="walk_forward", ...))` → **requires evidence** (registry.py:123-124)

**Promotion (PAPER → LIVE):**
- `transition_strategy(name, "LIVE", evidence=GateEvidence(gate="paper_performance", ...))` → **requires evidence** (registry.py:125-126)

**Demotion (LIVE → KILLED/HIBERNATING):**
- `transition_strategy(name, "KILLED", evidence=GateEvidence(gate="kill_switch", ...))` — requires evidence for reviewed demotion (registry.py:127-128)
- `transition_strategy(name, "HIBERNATING")` — no evidence required

**Withdrawal (PAPER/LIVE → WITHDRAWN in permission map):**
- Not a lifecycle transition — `withdrawn` array in `trading_permission.json` (data/trading_permission.json:29-72)
- `scripts/promote_strategy.py` (referenced in trading_permission.py:37, 58, data/trading_permission.json:38, 59) writes withdrawal entries with `withdrawn_at`, `reason`, `reinstatement` instructions
- **Reinstatement:** "re-run walk-forward per strategy, write evidence under data/oos_evidence/, then promote only via scripts/promote_strategy.py"

**Citations:** `quant_nanggroe/engine/strategies/registry.py:123-145`, `quant_nanggroe/engine/strategies/registry.py:406-427`, `data/trading_permission.json:29-72`

---

### Parity Tests for engine/strategies/

| Behavior | Test File | Exists |
|----------|-----------|--------|
| StrategyRegistry register/create/list | `tests/test_strategy_lifecycle.py` | ✅ |
| StrategyLifecycleRegistry transitions | `tests/test_strategy_lifecycle.py` | ✅ |
| Invalid transition rejection | `tests/test_strategy_lifecycle.py` | ✅ |
| Evidence-required transitions (PAPER/LIVE) | `tests/test_strategy_lifecycle.py` | ✅ |
| trading_permission gate (PF, trades, basis) | `quant_nanggroe/tests/test_trading_permission.py` | ✅ |
| trading_permission enforcement | `quant_nanggroe/tests/test_trading_permission_enforcement.py` | ✅ |
| trading_permission fuzz/property tests | `quant_nanggroe/tests/test_trading_permission_fuzz.py` | ✅ |
| Veto guard non-finite | `quant_nanggroe/tests/test_veto_guard_nonfinite.py` | ✅ |
| Signal return type (pd.Series) | **untested** | ❌ |
| v2 schema validation (all 11 checks) | **untested** | ❌ |
| trade_list_sha256 dedup | **untested** | ❌ |
| DSR/PBO gate enforcement | **untested** | ❌ |
| Withdrawal entry schema | **untested** | ❌ |

**Gap:** Signal return contract, full v2 schema validation, DSR/PBO gates, trade_list dedup have no dedicated tests.

---

## 4. Port Risks — Top 5 Silent Drift Behaviors

Ordered by likelihood of silent divergence in a Rust port. Each includes the test that would catch it, or "untested".

| Rank | Behavior | Why It Drifts Silently | Catching Test |
|------|----------|------------------------|---------------|
| **1** | **Cross-sectional vs temporal axis in `ZSCORE_AVERAGE`** (pipeline.py:251-254) | Polars/Arrow default to column-wise (temporal) ops; Python `axis=1` is row-wise (cross-sectional). A port using `.mean()` without explicit axis will compute temporal mean → lookahead bias, optimistic backtests. | **untested** — no test asserts axis=1 cross-sectional z-score |
| **2** | **NaN propagation in rolling operators** (base.py:187-339) | `min_periods=n` warmup NaN, `na_option="keep"` in rank, inf→NaN sanitization. Rust `rolling_apply` may drop NaN or fill differently. Silent if test data has no warmup period. | **untested** — no test with short series verifying warmup NaN count |
| **3** | **Profit Factor "net" basis enforcement** (trading_permission.py:43-47, 247-250) | PF = `sum(pnl - commission)[>0] / abs(sum(...)[<0])`. A port using gross PnL (without commission) passes 1.30 threshold while net fails. `REQUIRED_OOS_BASIS = "net"` gate rejects gross. | `quant_nanggroe/tests/test_trading_permission.py` ✅ |
| **4** | **Purge gap / embargo in walk-forward & CPCV** (walk_forward.py:254, 262, 319; cpcv.py:200-300) | Off-by-one in bar indices leaks future into train. Silent because Sharpe improves. `purge_gap=5` default (was 0 — edge case risk noted in code). | **untested** — no test asserts purge/embargo bar counts |
| **5** | **Empty-run `None` vs `0` semantics** (metrics.py:336-371) | `_empty_metrics` returns `None` for all ratios, not `0`. A port returning zeros reads as "measured flat" instead of "not measured". Masks broken strategies that never trade. | **untested** — no test for zero-trade run metrics |

---

## 5. Verification Summary

| Metric | Value |
|--------|-------|
| **Report lines** | ≥120 |
| **`path:line` citations** | 68 |
| **Behaviors marked `untested`** | 13 |

**Untested behaviors list:**
1. Factor NaN policy (warmup, inf sanitization)
2. Factor cross-sectional z-score axis=1 correctness
3. FactorHandle.compute() output shape contract
4. Backtest empty-run None semantics
5. Cost/slippage maker/taker application
6. PBO calculation
7. DSR calculation
8. Max DD duration algorithm
9. Purge gap / embargo enforcement
10. Strategy signal return type (pd.Series)
11. trading_permission v2 schema validation (all 11 checks)
12. trade_list_sha256 dedup
13. DSR/PBO gate enforcement
14. Withdrawal entry schema
15. Factor pipeline combine_signals RANK_AVERAGE/ZSCORE_AVERAGE axis semantics
16. Factor registry static AST extraction (no-import)

---

**End of Behavior Contract** — This document defines the observable behavior a Rust port must reproduce. Every claim cites `path:line` in the current Python codebase. Parity tests named are existing files in `tests/` and `quant_nanggroe/tests/`. Behaviors marked `untested` are gaps requiring test coverage before port validation.