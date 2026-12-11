# W21 Wave Gate — blueprint-derived research controls

- **Wave:** W21 (strategy research blueprint integration)
- **Gate:** G21
- **Branch:** `reconstruct_rust`
- **Base commit at start of execution:** `8a1a51bd2d`
- **Executed:** 2026-12-01
- **Owner:** OMP (AGENTS §15)

## Gate command and result

```text
.venv/Scripts/python.exe -m pytest \
  tests/test_data_authenticity_gate.py \
  tests/test_experiment_contract.py \
  tests/test_portfolio_constraints.py \
  tests/test_strategy_families.py \
  tests/test_evolutionary_search.py -q -p no:cacheprovider

47 passed in 5.81s
```

| Task | Artifact | Tests | Negative control |
|---|---|---|---|
| T21.2 | `scripts/data_authenticity_gate.py` | `tests/test_data_authenticity_gate.py` — 11 passed | `test_unattributed_dataset_refused` |
| T21.3 | `quant_nanggroe/research/experiment_contract.py` | `tests/test_experiment_contract.py` — 10 passed | `test_backtest_without_contract_refused`; API route returns HTTP 428 |
| T21.4 | `quant_nanggroe/risk/portfolio_constraints.py` | `tests/test_portfolio_constraints.py` — 11 passed | `test_concentration_breach_reported`; report keeps measured > limit, no clamp |
| T21.5 | `quant_nanggroe/engine/strategies/fibonacci_family.py` | `tests/test_strategy_families.py` — 6 passed | `test_registry_names_unchanged_after_consolidation` |
| T21.7 | `quant_nanggroe/research/evolutionary_search.py` | `tests/test_evolutionary_search.py` — 9 passed | `test_non_finite_fitness_is_refused` |

## T21.5 consolidation evidence

Registry snapshot before/after removing `fibonacci_fan.py` and
`fibonacci_retracement.py`:

```text
plan/reports/_fib_registry_before.txt  → 94 strategy names
after consolidation                    → 94 strategy names, identical set
fibonacci names present: fibo, fibonacci, fibonacci_arc, fibonacci_extension,
                         fibonacci_fan, fibonacci_retracement, fibonacci_time
```

Both variants keep their published indicator key (`fib_level` vs `fan_level`)
so evidence consumers and the dashboard are unaffected. The two old modules are
deleted; nothing else imported them (`plan/reports/_orphan_imports_scan.txt`).

## T21.3 enforcement boundary

The contract gate is at the research request boundary:

- `POST /api/backtest` — HTTP 428 when the strategy has no registered contract.
- `/api/backtest/tune` — refuses with `NO_EXPERIMENT_CONTRACT`, and refuses a
  grid that exceeds the registered `parameter_grid` with
  `GRID_NOT_PREREGISTERED` plus the undeclared axes/values.

It is deliberately **not** wired into `scripts/run_wf_validation.py`: bulk
evidence regeneration would be blocked by the 97 unregistered legacy
strategies, and the selection-bias risk enters at hypothesis/backtest
submission, not at batch evidence refresh.

## T21.4 semantics

`check_book` is pure: it never mutates the book and never clamps a breach.
Violations carry `measured` and `limit`; `assert_book` raises with the full
report. Missing/invalid equity yields `MISSING_EQUITY`/`INVALID_EQUITY`, and an
absent constraint set yields `NO_CONSTRAINTS` — an unlimited book is not
reported as safe.

## T21.7 scope and non-goals

Implements the *search half* of an AlphaEvolve-style loop over numeric genomes
with a caller-supplied fitness oracle:

- deterministic seed → identical evaluated genomes and fitnesses;
- every evaluated genome recorded in `EvolutionResult.trials` (blueprint §12);
- non-finite / non-numeric / raising fitness aborts the search;
- bounded `max_evaluations`.

**Non-goal:** evolving executable code. QNA's `GeneLoader` is default-deny with
an allowlist; in-process loading of mutated code remains forbidden. Output is a
hypothesis candidate entering the normal pipeline (contract → backtest → WFO →
independent review), never an admitted or traded strategy.

## Boundaries preserved

- Capital **NO-GO**; nothing admitted; no risk constants changed.
- `MIN_OOS_PROFIT_FACTOR=1.30` and `MIN_OOS_TRADES=200` unchanged.
- No broker credentials, endpoints, or live modes touched.
