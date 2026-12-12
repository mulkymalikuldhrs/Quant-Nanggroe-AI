ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# P1 QuantDinger Strategy-Registry Integration Plan

> Status: plan — adapter-layer reuse only, no wholesale drops.
> Source repo: `E:\QuantDinger`
> Target repo: `D:\repositories\Quant-Nanggroe-AI-worktree`

## 1) Top-level structure of `E:\QuantDinger`

- `backend_api_python/` — Flask backend with API, services, data adapters, tests
- `mcp_server/` — MCP server package
- `docs/` — user/developer docs, architecture, examples
- `scripts/` — repo maintenance scripts
- `ops/` — monitoring/observability configs
- Root packaging/deployment: `docker-compose*.yml`, installers, `README.md`, `LICENSE`, `VERSION`

Relevant to QNA is concentrated under `backend_api_python/app/`, especially:
- `services/strategy_v2/` — Strategy API V2 compiler/runtime/backtest service
- `services/strategy_runtime/signals.py` — canonical signal model
- `docs/examples/` — executable strategy authoring examples
- `docs/trading/STRATEGY_DEV_GUIDE.md` — strategy contract/source format

## 2) Most reusable components

1. Strategy API V2 source contract + compiler
   - File: `E:\QuantDinger\backend_api_python\app\services\strategy_v2\contract.py`
   - Reuse value: defines manifest discovery, handler contract, and validation for portable strategy source. Provides a normalized compilation path we can mirror or delegate to.
   - QNA fit: QNA strategies are class-based; QuantDinger is source-script-based. Reuse is pattern-level rather than direct drop.

2. Canonical signal/output model
   - File: `E:\QuantDinger\backend_api_python\app\services\strategy_runtime\signals.py`
   - Reuse value: explicit action vocabulary (`open_long`, `close_short`, ...), normalization helpers, order-intent conversion.
   - QNA fit: map QNA `StrategySignal` fields into this canonical action vocabulary in an adapter.

3. Backtest runner / simulation runtime
   - Files: `E:\QuantDinger\backend_api_python\app\services\strategy_v2\runtime.py`, `service.py`, `E:\QuantDinger\backend_api_python\app\routes\backtest_center.py`
   - Reuse value: event-driven runtime with `StrategyRuntimeContext`, order intents, portfolio state, and backtest orchestration.
   - QNA fit: reuse ordering/portfolio math and result shaping; route/wiring stays in QuantDinger.

4. Strategy parameter decorator/authoring pattern
   - File: `E:\QuantDinger\docs\examples\strategy_v2_dual_ema_long.py`
   - Reuse value: declared params with metadata in source via `# @param` lines; standardize authoring.
   - QNA fit: optional schema enrichment for registry metadata, not required.

5. Architecture/extension conventions
   - Files: `E:\QuantDinger\docs\architecture\EXTENSION_GUIDE.md`, `MODULE_BOUNDARIES.md`, `API_CONVENTIONS.md`
   - Reuse value: adapter rules, route/service boundaries, visibility tiers, and compatibility rules.
   - QNA fit: align adapter design with these boundaries to keep coupling low.

## 3) License summary

- License: Apache License 2.0 (`E:\QuantDinger\LICENSE`)
- Permissive reuse with attribution.
- Derivative/modified files MUST carry prominent notices retaining original copyright/attribution notices.
- No trademark rights are granted.
- QNA adapter files can be new works; include QuantDinger attribution where applicable.

## 4) Coupling risks and mitigations

| Risk | Detail | Mitigation |
| --- | --- | --- |
| Heavy external dependencies | QuantDinger depends on Flask ecosystem, pandas, TA-Lib, ccxt, Redis/Celery, psycopg2, etc. | Adapter must NOT import backend modules. Import only minimal pure-Python models via lazy import inside methods. |
| Data format assumptions | QuantDinger strategies expect DataFrame history portal behavior and normalized OHLCV frames. | Translate explicitly: QNA data frame → QuantDinger `StrategySignal`/action vocabulary inside adapter; keep column contracts documented. |
| Python version mismatch | QuantDinger badges/docs reference Python 3.10+/3.12. | Verify target Python runtime in QNA; adapter should declare supported versions and fail-closed on unsupported runtimes. |
| Signal-semantic mismatch | QuantDinger uses `open_long/close_short/...`; QNA uses `BUY/SELL/HOLD/EXIT`. | Adapter owns direction mapping; unit-test all boundary cases and invalid actions. |
| Backtest harness entanglement | QuantDinger backtest path is tightly coupled to Flask routes and DB-backed repositories. | Do not call QuantDinger runtime directly. Reuse only portable runtime primitives if copied; otherwise emit canonical signals and let QNA backtester run them. |

## 5) Proposed adapter files

- `quant_nanggroe/engine/strategies/quantdinger_adapter.py`
- `quant_nanggroe/engine/strategies/tests/test_quantdinger_adapter.py`

Existing QNA references for shape:
- `quant_nanggroe/engine/strategies/registry.py`
- `quant_nanggroe/engine/strategies/base.py`
- `quant_nanggroe/engine/strategies/qlib_strategy_adapter.py`
- `quant_nanggroe/engine/strategies/quantmuse_adapter.py`

## 6) Implementation plan

### What to port
- Do not port QuantDinger backend code.
- Port **concepts and shapes** only:
  - Canonical signal action mapping from QuantDinger → QNA `StrategySignal`
  - Optionally a lightweight parameter-normalization helper mirroring `# @param` semantics into `StrategyParameters`
  - Optional read-only runtime-context translator if QNA supports strategy-local `get_history`/`get_position` abstraction later

### Adapter pattern
- Follow existing QNA adapter pattern: subclass `Strategy`, expose `name = "quantdinger_adapter"`, fail-closed on any translation error.
- Lazy imports of QuantDinger optional modules inside methods; wrap import failures with explicit error in `generate_signal()` return value or a typed exception.
- Keep QuantDinger attribution in module docstring.

### File shapes

`quant_nanggroe/engine/strategies/quantdinger_adapter.py`:
- Module docstring includes Apache-2.0 attribution.
- `QuantDingerAdapterError(Exception)` for adapter-specific failures.
- `class QuantDingerAdapter(Strategy)` with:
  - `name = "quantdinger_adapter"`
  - `description` noting source-vs-signal translation.
  - Constructor accepts optional `parameters` and a callable/wrapped decision object.
  - `generate_signal(data, symbol="", **kwargs)` maps QuantDinger-style action or decision object to `StrategySignal`.
  - `_hold(reason, symbol)` helper returning safe HOLD.
  - Optional `normalize_quantdinger_params(raw)` if parameter translation is included.
- `__all__` explicit.

`quant_nanggroe/engine/strategies/tests/test_quantdinger_adapter.py`:
- Tests:
  - valid buy action → BUY signal
  - valid sell action → SELL signal
  - invalid action → HOLD with logged/message-safe fallback
  - missing wrapped object → HOLD
  - bad confidence/NaN → clamped 0.0
  - lazy import failure scenario using monkeypatch `sys.modules`

### Acceptance criteria
- Registry integration:
  - `@StrategyRegistry.register` works for `QuantDingerAdapter`
  - `StrategyRegistry.list_strategies()` includes `quantdinger_adapter`
  - `StrategyRegistry.create("quantdinger_adapter")` returns instance without side effects
- Signal contract:
  - Adapter returns `StrategySignal` with valid enum values and clamped confidence
  - `StrategySignal` validation passes for produced signals
- Isolation:
  - Importing adapter does not instantiate unrelated QuantDinger backend objects
  - No Flask/PostgreSQL/Redis dependency activated at import time
- Test coverage:
  - happy path + failure modes; regression fixture for NaN confidence

### Test strategy
- Unit tests only, no network or MT5 dependency.
- Use existing QNA test conventions under `quant_nanggroe/engine/strategies/tests/`.
- Prefer parameterized tests for direction mapping.
- Add import-isolation test using `monkeypatch` to simulate missing QuantDinger package.

## 7) Sequence

1. Inspect QNA registry + base contract and confirm exact expected attributes.
2. Implement `quantdinger_adapter.py` with minimal, explicit mapping and lazy import behavior.
3. Add targeted unit tests covering normal + failure paths.
4. Register adapter in QNA registry where appropriate.
5. Run scoped verification:
   - `python -m py_compile quant_nanggroe/engine/strategies/quantdinger_adapter.py`
   - targeted tests in `quant_nanggroe/engine/strategies/tests/test_quantdinger_adapter.py`
   - registry smoke check script if needed

## 8) Implementation notes — `QuantDingerStrategyAdapter` (COMPLETED)

### Delivered files
- `quant_nanggroe/engine/strategies/quantdinger_adapter.py` — adapter module
- `quant_nanggroe/engine/strategies/tests/test_quantdinger_adapter.py` — 29 tests

### Adapter shape
- `@StrategyRegistry.register class QuantDingerStrategyAdapter(Strategy)` with
  `name = "quantdinger_adapter"` (auto-discovered by the strategies package
  auto-import loop; no registry/init changes needed).
- Constructor: `QuantDingerStrategyAdapter(parameters=None, wrapped=None)`.
- `generate_signal(data, symbol="", **kwargs) -> StrategySignal`.
- `require_quantdinger()` — opt-in typed availability probe raising
  `QuantDingerAdapterError` when the QuantDinger package cannot be imported.
  `generate_signal` itself never raises for wrapped-strategy failures.

### Canonical action mapping (QuantDinger → QNA `SignalDirection`)

| QuantDinger canonical action | QNA direction |
| --- | --- |
| `open_long`, `add_long`, `close_short`, `reduce_short` | `BUY` |
| `open_short`, `add_short`, `close_long`, `reduce_long` | `SELL` |
| unknown / missing action | `HOLD` (fail-closed, confidence 0.0) |

The canonical action vocabulary is mirrored locally in
`QUANTDINGER_CANONICAL_ACTIONS` so importing the adapter never activates
QuantDinger's backend dependency stack (Flask, PostgreSQL, Redis, Celery,
TA-Lib, ccxt, psycopg2, ...).

### Fail-closed behavior
Every failure mode returns `StrategySignal(direction=HOLD, confidence=0.0,
strength=WEAK)` with actionable `reasoning`:
- wrapped strategy not provided → "No QuantDinger strategy provided"
- wrapped object lacks `generate_signal()` / `handle_data()` (and is not
  callable) → "Wrapped QuantDinger strategy missing generate_signal()/handle_data()"
- wrapped strategy raises → "QuantDinger error: {exc}"
- decision missing `action` / unknown action → HOLD with the offending value named
- NaN / inf / out-of-range confidence → clamped to `[0.0, 1.0]` by `_safe_confidence`

### Wrapped-object contract
The wrapped object may expose, in priority order:
1. `generate_signal(data, symbol="", **kwargs)` (QNA-shaped), or
2. `handle_data(data)` / `handle_data(context, data)` (QuantDinger script-shaped), or
3. be directly callable with the data.

The returned decision may be:
- a duck-typed object with an `action` attribute (mirrors QuantDinger's
  canonical `StrategySignal` dataclass; optional `confidence`, `reason`,
  `amount`, `quote_amount`, `price_hint`, `target_weight` fields are
  harvested into `indicators`), or
- a dict with an `"action"` key.

### Test results
```
python -m pytest quant_nanggroe/engine/strategies/tests/test_quantdinger_adapter.py -v
29 passed in 1.26s
```
Covers the four required cases (buy signal, HOLD without wrapped, HOLD on
exception, HOLD on missing method) plus all 8 canonical-action mappings,
invalid-action fail-closed, confidence clamping, dict decisions,
`handle_data`-style dispatch, registry registration/creation, and the typed
`QuantDingerAdapterError` availability contract.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
