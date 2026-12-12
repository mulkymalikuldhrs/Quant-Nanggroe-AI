# Self-improvement loop repairs — 2026-12-12

**Scope:** `/c/qna_main` (Python runtime), branch `reconstruct_rust`.
**Status:** repairs applied and targeted-tested; full suite result recorded separately. Capital remains **NO-GO**; no strategy was promoted, no risk limit changed, no live order is possible.

## Bottom line

The proposal-only self-improvement loop had three concrete gaps that made it refuse or degrade real work: the lifecycle consumed a `closed_trade` event that no pipeline step produced; the tune baseline was empty for most strategies because `get_parameters()` returns only explicitly supplied values; and `StrategyEvolver` had no mutator at all. All three are now repaired in code, with the proposal-only boundary intact.

## 1. What was missing

| Gap | Evidence before | Effect |
|---|---|---|
| No close producer | `AutonomousPipeline._run_self_improvement` read `exec_decision["closed_trade"]`, but no step emitted it; the reversal tracker's estimated exits were deliberately removed | The loop had no measured closed trades to evaluate |
| Empty tune baseline | `build_orchestrator_from_pipeline` used `StrategyRegistry.create(name).get_parameters()`, which returns only supplied params | Most strategies resolved to `{}`, so TUNE returned `INSUFFICIENT_DATA` |
| No mutator | `StrategyEvolver` had `evaluate` but no `propose_mutation` | The TUNE arm could not name what it would change |

## 2. Changes (coordinator-applied, uncommitted)

1. `quant_nanggroe/engine/agentic/autonomous.py`
   - Added a journal-close producer: a cursor (`paper_state/journal_close_cursor.json`) and a row mapper from the canonical MT5 journal to the `ClosedTrade` contract. The cursor is read strictly (unreadable/corrupt raises) so a bad cursor cannot replay trades into evolution.
   - Replaced the direct `SelfImprovementOrchestrator(...)` construction with `build_orchestrator_from_pipeline(self, ...)` and an explicit "not run" result when collaborators are missing, instead of constructing an orchestrator that would review nothing and report clean.
2. `quant_nanggroe/engine/agentic/self_improvement.py`
   - Added `effective_strategy_params(name)`: merges `get_parameters()` with numeric instance attributes (the effective defaults) and persisted evolved params, so the baseline is real without executing a decision.
   - `build_orchestrator_from_pipeline` uses it, and parameter updates carry `actor="self_improvement_tune"` so the registry gate can attribute the change.
3. `quant_nanggroe/engine/strategies/strategy_evolver.py`
   - Added `propose_mutation(strategy_name, baseline_params)`: perturbs exactly one numeric parameter (factors 0.8/0.9/1.1/1.2), optional `QNA_EVOLVE_SEED` for reproducibility, raises `ValueError` when there is no numeric parameter. One change at a time keeps walk-forward attribution honest.

Safety preserved: the loop remains proposal-only. There is no auto-promote, no auto risk-limit edit, and no broker/capital path. `update_params` still passes through the registry gate with a named actor.

## 3. Verification (executed 2026-12-12)

- `python -m py_compile` on all three files: OK.
- `git diff --check` on all three: clean (no whitespace errors).
- Targeted suite: **91 passed, 1 skipped** across
  `test_autonomous_evolution_wiring.py`, `test_autonomous_wiring_fixes.py`,
  `test_evolver_real_only.py`, `test_self_improvement_decisions.py`,
  `test_self_improvement_orchestrator.py`, `test_self_improvement_surface.py`.
- Additional targeted run: **19 passed** across
  `test_self_eval.py`, `test_self_eval_http.py`, `test_autonomous_wiring_fixes.py`
  (one file overlaps the first batch).
- The full suite was still running when this note was written; its result is recorded in `plan/reports/QNA_FULL_SUITE_2026-12-12.md` when it completes. The last complete pre-change run was 3,650 passed / 5 failed / 13 skipped, where all five failures were the secret-scan false negative now fixed (13/13 on the three provenance/scan files).

## 4. What this does not claim

- It does not make any strategy profitable or admissible. It makes the self-improvement loop able to propose a bounded, attributable mutation and to evaluate real closed trades.
- It does not provide an independent council verdict. The self-eval council remains `INSUFFICIENT_DATA` without a working independent LLM endpoint; a proposal still requires a human decision artifact.
- These edits are not committed. The worktree remains dirty with pre-existing user modifications plus these repairs.

## 5. Next

Run the full suite, then add a focused test that a proposal is written as a proposal (artifact + human decision required) and that a corrupt journal close cursor fails closed. Keep the promotion gate unchanged.