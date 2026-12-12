# T2b.8 — Propose-only safety rails (2026-11-30)

## Gate evidence

- Gate: G2b
- Result: PASS
- Scope: self-evaluation cannot move a money gate. `pytest tests/test_self_eval_propose_only.py -q` → 4 passed; `grep -c trading_permission strategy_evaluator.py` = 0; `grep -c constants strategy_evaluator.py` = 0.

## Rails

Two layers, both pinned by `tests/test_self_eval_propose_only.py`:

1. **Import ban** — `quant_nanggroe/engine/analytics/self_eval.py` must not
   import risk, lifecycle, strategy registry, execution, or
   `trading_permission`. A measurement module that can reach the gate can turn
   a finding into a permission. Checked by AST.
2. **Write spy** — during a run that produces a demote proposal, every file
   write is observed; the only permitted path is the self-eval state file, and a
   canary `trading_permission.json` must be byte-identical afterwards.
3. **Static ownership** — `strategy_evaluator.py`, the module that propagates a
   demotion, writes neither `trading_permission.json` nor the risk constants
   (`grep -c` = 0 / 0). It acts through the lifecycle ledger, which is
   reversible and auditable; the trading gate is not.

## Commands

```
.venv\Scripts\python.exe -m pytest tests/test_self_eval_propose_only.py -q
....                                                                     [100%]
4 passed in 5.38s
```

No production code changed: the rails existed; the task was to prove they hold,
including on the demote path rather than only the no-op path.
