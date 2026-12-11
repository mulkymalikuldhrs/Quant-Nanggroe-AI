# T2b.3 — Demotion acts on the registry (2026-11-30)

## Gate evidence

- Gate: G2b
- Result: PASS
- Scope: demotion is enforced at instantiation, not just recorded. `pytest tests/test_demotion.py -q` → 6 passed.

## The defect being closed

A demotion that is written down but not read is decoration. Three enforcement
points existed in code and none had a test asserting the *refusal*:

| Enforcement point | Code | Effect when set |
|---|---|---|
| evolved-defaults sentinel `__disabled__` | `quant_nanggroe/engine/strategies/registry.py:528` (`_instantiate`) | `create()` returns `None` |
| runtime lifecycle state | `quant_nanggroe/engine/strategies/registry.py:532` (non-ACTIVE check) | `create(lifecycle=…)` returns `None` |
| admission ledger RETIRED | `_retired_names()` at `:482` | `create()` returns `None`; unreadable ledger refuses **every** strategy |

`tests/test_demotion.py` (6 tests, temporary state files only, repo ledger and
`data/evolved_defaults.json` never touched) now pins:

1. `adx` with `__disabled__: True` → `None`; `aroon` without it → instance.
2. KILLED via `StrategyLifecycleManager._transition` → `None`.
3. HIBERNATING → `None`.
4. The kill reason survives a restart: a fresh manager reads the persisted file,
   sees KILLED, and `create()` still refuses.
5. RETIRED in the admission ledger (`GateEvidence`-backed transition) → `None`.
6. A corrupt ledger refuses every strategy (fail-closed), not just the named one.

## Audit trail

`_transition` appends `{state, timestamp, reason}` to
`StrategyState.state_history` and persists atomically (`_persist` →
`os.replace`). The closed-trade scorecard path passes the measured reason
(`Scorecard auto-kill: expectancy=…, n=…`, `autonomous.py:3372`) and refuses to
kill at all when the bucket is unattributable (`:3363`), so a KILL cannot rest
on rows that may belong to another strategy.

## Commands

```
.venv\Scripts\python.exe -m pytest tests/test_demotion.py -q
......                                                                   [100%]
6 passed in 2.46s
```

No production behaviour changed in this task: the enforcement already existed;
what was missing was proof that it refuses.
