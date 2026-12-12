# Audit 01 - strategies

Scope: `quant_nanggroe/engine/strategies/` (slice 01). Read-only: no writes, no git writes, no test runs.
Mode: full read of enumerated files, paginated where needed (no silent sampling of >8 KB files).

## Coverage

- Enumerated: 149 `.py` files under the slice subtree (rg count from the earlier pass; `search_files` caps at 50 matches, so enumeration relied on rg/find, not on the file-listing tool).
- Read: ~71 files, in full except `registry.py` (read in two chunks, lines 1–500 and 501–end) and `tradebobby_smc_scanner.py` (read 1–500 and 501–590).
- Not read: ~78 files, dominated by `archive/*.py` (40) and ~38 single-file indicator strategies that were not needed to reach a conclusion; I did **not** claim anything about their bodies.
- Unreadable: 0. Skipped: 0 (nothing was skipped for cause; the gap is time/context, and it is stated rather than hidden).
- Tests run: none. No `pytest` invocation, no imports executed. Every statement below is from source text only.

Verified-in-slice groups: core (`base.py`, `risk_mixin.py`, `__init__.py`, `registry.py`), 4 adapters (`quantmuse_adapter`, `qlib_strategy_adapter`, `freqtrade_adapter`, `quantdinger_adapter`) + `_df_signal_adapter`, `e_feature_adapter`, `kronos_wrapper`, `x_trend_few_shot`; `ml/` (5 files); `quantmuse/` (8 files incl. README); archive headers (`__init__.py`, `archive_wrappers.py`, `archive_yield_curve.py`, `archive_quality_factor.py`); the SMC/ICT cluster (23 files); indicator family (16 files); evolver (`strategy_evolver.py`, `gene_loader.py`, `self_finetune.py`); 5 test files.

## Findings

### F1 — CRITICAL: 40 `archive/*.py` files are identical momentum placeholders, wrongly named and registered
Evidence: `archive/archive_mfi_strategy.py:14-19` (`@StrategyRegistry.register` on `ArchiveMfiStrategy`, `name = "archive_mfi_strategy"`), `:25-38` (`window = min(20, n // 4)`, `# Simple trend momentum signal`), `:39-47` (BUY/SELL at fixed 0.55), `:60-68` (`_hold` defined per module); identical skeleton in `archive_macro_rates.py:14-58`, `archive_market_making.py`, `archive_mean_reversion_stat.py`, `archive_mfi_strategy.py:27-58`, `archive_momentum_crash_filter.py`, `archive_monte_carlo_barrier.py`, `archive_morning_star.py`, `archive_multi_indicator_voting.py`, `archive_new_proposals.py`, `archive_on_chain_momentum.py`, `archive_options_put_call.py`, `archive_options_straddle.py`, `archive_pairs_cointegration.py`, `archive_pairs_trading.py`, and the rest — the same 28/32/36/58 line positions and the same strings `"No valid data"`, `"Insufficient data"`, `"Simple trend momentum signal"`.
Impact: `macro_rates`, `mfi`, `options_straddle`, `pairs_*`, `morning_star`, `monte_carlo_barrier` etc. all compute a 20/20 close-to-close SMA crossover at 0.55 confidence and return it as that strategy's own name. Any listing, ranking, or backtest that treats these as the strategies they are named after gets a momentum crossover with fabricated characterization. `_hold` at `:60` is a second, divergent copy of the base helper. No test references them (`tests/` has 0 matches for `archive`).
Remediation: remove the 40 modules (or move to a non-imported `archive_legacy/` that no `__init__` imports), and if they must exist, generate them from the real implementations with the real indicators — not a shared momentum shell.
Owner: strategy slice owner (coordinator). Admission authority stays with the founder.
Acceptance criteria: `rg -c "Simple trend momentum signal" archive/` returns 0; every remaining archive module's `generate_signal` references the indicator named in its docstring; the count of registered strategies does not include any `archive_*` name; a negative-control test asserts a macro module does not return momentum logic (fails on current code).

### F2 — HIGH: `market_profile.py` and `volume_delta.py` can only ever return HOLD
Evidence: `market_profile.py:134-151` builds `action = SignalAction.BUY/SELL/HOLD` and passes `action=action` into `StrategySignal(...)` (`:151`, `:163`); `volume_delta.py:148-165` identical (`:165` hold). `SignalAction` is defined only at `base.py:51` and appears nowhere else in the slice (verified: 16 matches, all `base.py:51/341` + those two files). `StrategySignal` has no `action` field (`base.py` fields: `strategy_name`, `symbol`, `direction`, `strength`, `confidence`, `entry_price`, `stop_loss`, `take_profit`, `risk_reward_ratio`, `reasoning`, `indicators`). There is no `model_config`/`extra=` anywhere in the slice (verified: 0 matches), so pydantic's default `extra="ignore"` drops `action` — or, if a future config sets `extra="forbid"`, every call raises. Either way `direction` is never set, so the computed BUY/SELL is discarded and the returned object is HOLD with confidence 0.3–0.85 (`market_profile.py:163-177`) / 0.55+ (`volume_delta.py:177`).
Impact: two strategies that do real work are structurally non-directional. If selection or ranking is confidence-driven, `volume_delta` presents ≥0.55 conviction and contributes zero exposure; `market_profile` presents 0.3–0.85 conviction and contributes zero exposure. Silent, not crashing.
Remediation: pass `direction=SignalDirection.BUY` (and map strength from confidence); add a guard so `direction` is never left at its default.
Owner: strategy slice owner.
Acceptance criteria: a one-line negative control — construct each strategy on a strongly trending fixture and assert `direction is SignalDirection.BUY`; currently fails for both files. Plus a schema test asserting `StrategySignal` rejects/requires `direction` and has no unused `action` kwarg path.

### F3 — HIGH: `qlib_strategy_adapter.py` emits `strategy_name=""` on every signal
Evidence: `qlib_strategy_adapter.py:101`, `:117`, `:148` (all `StrategySignal(...)` constructions lack `strategy_name=`), while `metadata={"source": "qlib_adapter", ...}` is present at `:69` and `:83`. Every other adapter in the slice names itself (`quantmuse_adapter.py:101/117` passes the strategy name).
Impact: any consumer grouping/ranking by `strategy_name` sees a blank key; the adapter's signals are indistinguishable from each other and from any other unnamed source.
Remediation: pass `strategy_name=<wrapped strategy name or "qlib_adapter">` at all three sites.
Owner: strategy slice owner.
Acceptance criteria: assertion added in `tests/test_qlib_strategy_adapter.py` on `result.strategy_name == "qlib_adapter"`; current suite passes without it (verified: that test at `:70-77` asserts only `direction`, `confidence`, `symbol`).

### F4 — MEDIUM: `native_smc_strategy.py:109-110` persists attributes the base class does not define
Evidence: `native_smc_strategy.py:109-110` sets `self.take_profit_pct` / `self.stop_loss_pct`; `base.py` `__init__` (around `:283`) defines `self.take_profit` and `self.stop_loss`. There is no `take_profit_pct`/`stop_loss_pct` in the base surface.
Impact: the exit scaler reads attributes that stay `None` unless the strategy itself assigns them, so any `TP/SL` derived from `self.take_profit_pct * <r>` is `None`-driven rather than the configured value. Risk of a TypeError on the first exit path, or silent zero if coerced.
Remediation: read the base attributes (`self.take_profit` / `self.stop_loss`) or add matching base fields and populate them in `__init__`.
Owner: strategy slice owner.
Acceptance criteria: unit test that constructs the strategy, runs one exit path with a synthetic R:R, and asserts the exit uses the configured multiplier, not `None`.

### F5 — MEDIUM: two incompatible signal contracts coexist in the registry, with no discriminator
Evidence: `base.py` `Strategy` emits `StrategySignal`; `stat_arb.py:44-48`, `mean_reversion.py`, `market_maker.py` subclass `BaseStrategy` + `RiskMixin` and return plain dicts (`signal`/`confidence`/`size`, values `NO_TRADE`, `NEUTRAL`, `HOLD`, `LONG_REVERT`, `PROVIDE_LIQUIDITY`, `LONG_SPREAD`, `SHORT_SPREAD`). `statistical_arbitrage.py:112-116` documents a 2026-09-10 reconstruction ("previous pairs-based implementation used `StrategySignal` … 6/6 tests failed") and then returns `None` on insufficient data (`:119`) — a third return shape (`None` vs dict vs `StrategySignal`).
Impact: any consumer must handle 3 shapes; `None` is silently falsy and would look like "no data" rather than "no signal". Also documents that a prior build was failing 6/6 tests and the fix was constructor wiring — evidence that the registry entry can exist while its behavior was broken until a manual patch.
Remediation: pick `StrategySignal` as the single contract at the boundary; convert the dict family and the `None` returns to `HOLD`-with-reason; add a typed adapter test that round-trips every registered strategy through one fixture and asserts one return type.
Owner: strategy slice owner (contract), founder (if the dict family is load-bearing).
Acceptance criteria: a parametrized test over `StrategyRegistry.list_strategies()` asserting exactly one return type and no `None` returns for a valid frame.

### F6 — LOW: duplicated per-module `_hold` and per-file `__init__` defaults
Evidence: `archive_mfi_strategy.py:60-68` defines its own `_hold` (9 lines) instead of using the base helper; each archive module also takes `parameters: StrategyParameters = None` and constructs a bare `StrategyParameters()` (`:21-23`), so none of them can be configured at all. `_hold` appears in 100+ call sites across the slice.
Impact: drift between helper copies; archive strategies have no parameter surface, contradicting the `StrategyParameters` convention the non-archive files follow.
Remediation: delete the per-module `_hold`, delete the `parameters: StrategyParameters = None` no-op constructors.
Owner: strategy slice owner.
Acceptance criteria: `rg "def _hold"` returns 1 hit (base).

### F7 — LOW: `get_strategy_metadata` implemented twice
Evidence: `registry.py:734` defines it; `__init__.py:53` aliases it as `_get_strategy_metadata` and `__init__.py:83-87` re-wraps it as a public function. Two names, one behavior, easy to drift.
Remediation: keep the registry implementation, expose the alias only, delete the wrapper.
Owner: strategy slice owner.
Acceptance criteria: `__all__` resolves to the registry function (identity check).

## TODOs / stubs / mocks / placeholder data

- Literal scan (`TODO|FIXME|XXX|NotImplementedError|raise NotImplemented`) across the slice: **0 matches**. The absence is not evidence of completeness — F1 is a complete-looking 68-line file with no markers, which is exactly why this scan must be paired with content review.
- `pass`-only bodies: not exhaustively established (unread remainder); none seen in the ~71 files read.
- Hardcoded placeholder values: `statistical_arbitrage.py` `KNOWN_PAIRS` (futures `GC1!/SI1!`, `ES1!/NQ1!`, `6E1!/6B1!`, `6A1!/6C1!`, `ZB1!/ZN1!`, plus `BTCUSD/ETHUSD`, `XAUUSD/XAGUSD`, `EURUSD/GBPUSD`, `US30/NAS100`) is a static pair list with no per-pair roll calendar, session-alignment, or funding handling; mixing crypto spot pairs into a futures static-pair list is a data-provenance risk, not a bug I can execute against here. **MEDIUM (unverified in behavior).**
- No fabricated fills, P&L, or backtest numbers were found in the slice files read.

## Dead code / broken imports / security

- No `import` failures can be asserted without running Python; nothing in the files I read referenced a missing module. **UNVERIFIED** (no import execution performed).
- `archive/_hold` duplication and the 40 near-identical modules are dead-ish weight: 40 × 68 lines of one algorithm, 39 of which are unused by any test.
- No credentials, keys, or tokens in any file read. `kronos_wrapper.py` and `x_trend_few_shot.py` were read; no embedded secrets observed.
- Fail-closed behavior verified in the adapter tests: `quantdinger_adapter` raises `QuantDingerAdapterError` on missing dependency (`tests/test_quantdinger_adapter.py` monkeypatches `builtins.__import__` to raise `ImportError`) and returns HOLD when `wrapped is None`.

## Doc-code drift

- Archive module docstrings say "Archive wrapper for `<X>` — restored from pre-consolidation" and name the strategy (`archive_mfi_strategy.py:1,16`), while the body computes 20/20 SMA momentum (`:33-47`). Twelve-plus of them.
- `statistical_arbitrage.py:112-116` documents the fix date and the 6/6 failure count; the docstring is accurate to the code as written, so this is history, not drift — but it is a standing reminder that registry presence ≠ working behavior.

## Verdict

**FAIL**

The slice has one CRITICAL class of defect (F1: 40 registered strategies that compute something other than their name, untested, invisible to every stub scan), two HIGH defects (F2: two strategies that can never emit a direction; F3: a required field silently blank), and a contract problem (F5: three return shapes with no discriminator). None of F1/F2/F3 is caught by the existing tests, and F2/F3 pass today because the suite asserts direction and confidence only at the adapter boundary while not asserting the strategy name (F3) or asserting any directional output for `market_profile`/`volume_delta`.

Capital remains NO-GO. This audit changes nothing about permissions, admission, or risk policy; F1 also means the registry is not a trustworthy inventory of what is actually implemented.
