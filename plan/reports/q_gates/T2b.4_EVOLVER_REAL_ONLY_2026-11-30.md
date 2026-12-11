# T2b.4 — Evolver accepts real OOS evidence only (2026-11-30)

## Gate evidence

- Gate: G2b
- Result: PASS
- Scope: mock/double backtests are refused at the evolution gate; default path is the real walk-forward backtest and fails closed. `pytest tests/test_evolver_real_only.py -q` → 7 passed.

## Gap

`StrategyEvolver.evaluate()` promotes mutated parameters via
`StrategyRegistry.update_params`. Its `backtest_fn` parameter was documented as
"optional callable → metrics" with nothing stopping a mock from being passed.
A mock returns scripted metrics, so an improvement measured that way is
fabricated — and the promotion it authorizes is durable.

The default path was already real (`_real_backtest` → `WalkForwardAnalyzer`
over `EURUSD=X`, returning `n_obs`, `oos_skew`, `oos_kurtosis` for the DSR
gate), but the *injected* path had no provenance check and no test.

## Change

`quant_nanggroe/engine/strategies/strategy_evolver.py`:

- new `StrategyEvolver._reject_mock_backtest(backtest_fn)` — structural
  detection: `__module__` starts with `unittest.mock`, class name in
  {`Mock`, `MagicMock`, `AsyncMock`, `NonCallableMock`}, or a recorder
  attribute (`assert_called`, `assert_called_once`, `mock_calls`).
  Raises `ValueError("mock backtest rejected: evolution gate requires real OOS
  evidence …")` before the function is called (the mock's call count stays 0).
- `evaluate()` calls it whenever a `backtest_fn` is supplied.

Plain functions and lambdas (the test seam, and any future real adapter) pass
the check; only doubles are refused.

## Fail-closed behaviour pinned by tests

| Case | Expected |
|---|---|
| `MagicMock` backtest | `ValueError`, mock never called |
| mock specced as a function | `ValueError` |
| default path returns `None` (baseline) | rejected, `"REAL BACKTEST FAILED — reject (fail-closed)"` |
| mutated backtest returns `None` | rejected, `"MUTATED BACKTEST FAILED — reject (fail-closed)"` |
| real improvement (+50% Sharpe, `n_obs=500`) | accepted, history row `accepted: true` |
| no improvement | rejected |
| source contract | `_real_backtest` source still emits `n_obs`, `oos_skew`, `oos_kurtosis`, `avg_oos_sharpe` |

## Commands

```
.venv\Scripts\python.exe -m pytest tests/test_evolver_real_only.py -q
.......                                                                  [100%]
7 passed in 6.53s

.venv\Scripts\python.exe -m ruff check tests/test_evolver_real_only.py \
    quant_nanggroe/engine/strategies/strategy_evolver.py
All checks passed!
```

The DSR gate downstream is unchanged: accepted mutants with `n_obs ≥ 30` must
still clear `dsr_gate(...)` or the acceptance is downgraded.
