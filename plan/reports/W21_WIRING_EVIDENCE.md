# W21b wiring evidence — 2026-11-30

## Gate command

```
.venv/Scripts/python.exe -m pytest tests/test_self_eval_wiring.py tests/test_autonomous_evolution_wiring.py tests/test_e_feature_surface.py -q -p no:cacheprovider
```

Result: **12 passed** (captured 2026-11-30; see ADVISOR.md 2026-11-30 entry and task T21.6 checklist).

## Scope wired

1. **Self-eval cadence** (`AutonomousPipeline._run_self_eval`, called from `run()` inside the fail-closed guard): `engine.analytics.self_eval.record()` previously had no production caller, so `/self-eval` always reported "missing". Now refreshed when stale (`QNA_SELF_EVAL_INTERVAL_S`, default 24h). Contract pinned by `tests/test_self_eval_wiring.py`:
   - missing state -> record runs and writes;
   - fresh state -> skipped, nothing rewritten;
   - **corrupt state -> fail closed: reported as unreadable, never overwritten** (negative control `test_corrupt_state_fail_closed`);
   - API payload serves the record after a run.
2. **Self-improvement state anchor** (`self_improvement.py`): default state path was cwd-relative (`data/self_improvement_state.json`), so the tune-attempt retirement clock — the only thing that makes ARCHIVE reachable — reset on restart from another cwd. Now `DEFAULT_STATE_PATH` anchored to the repo root like `DEFAULT_DECISION_LOG_PATH`.
3. **Evolution scheduler never-run reason**: first-ever run reported "N days since last run" for a history that did not exist; now "no previous run recorded; interval N days". Negative test `tests/test_autonomous_evolution_wiring.py::test_never_run_reason_does_not_invent_history`.
4. **E-feature route prefix**: decorator `/api/e-feature-surface` on a router included under `/api` produced the doubled live path `/api/api/e-feature-surface`; fixed to `/e-feature-surface`, tests updated, live surface regenerated via `scripts/t15_catalogue_gate.py --write` (208 routes, OK; write made atomic write-then-rename against ENOSPC truncation).

## Negative controls demonstrated

- `tests/test_self_eval_wiring.py::test_corrupt_state_fail_closed` — corrupt state file is never overwritten with fresh baselines.
- `tests/test_autonomous_evolution_wiring.py::test_below_floor_refuses_and_never_disables` — below the 20-trade floor the evolution cycle refuses and disables nothing.
- `tests/test_e_feature_surface.py::test_endpoint_requires_auth` — unauthenticated request refused (401).
- `tests/test_e_feature_surface.py::test_no_broker_imports_in_surface_module` — surface route cannot reach execution/broker code.

## Safety posture

No execution-path change: all wired paths are measurement/review/reporting cadence behind existing gates. No strategy admitted, no permission change, capital NO-GO.
