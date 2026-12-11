# W3D — hedge_fund bridge, strategy enrollment, scheduler parity, phantom gate, CWD stores, graph scope

Re-verification run 2026-11-27.

## Gate evidence

- Gate: G5
- Result: PASS
- Task: T5.1
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_hedge_fund_bridge_honesty.py tests/test_hedge_fund_stat_arb.py -q`
- Exit code: 0
- Output: 50 passed, 32 warnings in 15.22s

## Gate evidence

- Gate: G5
- Result: PASS
- Task: T5.2
- Command: `PYTHONPATH= .venv/Scripts/python.exe -c "from quant_nanggroe.engine.strategies import list_strategies; print(len(list_strategies()))"`
- Exit code: 0
- Output: 94 strategies enrolled

## Gate evidence

- Gate: G5
- Result: PASS
- Task: T5.3
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_scheduler_lock.py tests/test_scheduler_to_pipeline_seams.py -q`
- Exit code: 0
- Output: 13 passed in 8.01s

## Gate evidence

- Gate: G5
- Result: PASS
- Task: T5.4
- Command: `PYTHONPATH= .venv/Scripts/python.exe scripts/phantom_gate.py`
- Exit code: 0
- Output: PHANTOM GATE: PASS - no new phantom imports

## Gate evidence

- Gate: G5
- Result: PASS
- Task: T5.5
- Command: `PYTHONPATH= .venv/Scripts/python.exe -c "from quant_nanggroe.engine.backtest.walk_forward import _WALK_FORWARD_REGISTRY_PATH; print(_WALK_FORWARD_REGISTRY_PATH)" && PYTHONPATH= .venv/Scripts/python.exe scripts/check_imports.py && PYTHONPATH= .venv/Scripts/python.exe -m ruff check quant_nanggroe/engine/risk/config_source.py quant_nanggroe/engine/risk/manager.py quant_nanggroe/engine/agentic/committee/vote_chamber.py`
- Exit code: 0
- Output: Registry at data/walk_forward_registry.json; check_imports clean; ruff PASS

## Gate evidence

- Gate: G5
- Result: PASS
- Task: T5.6
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_graph_scope.py -q`
- Exit code: 0
- Output: graph scope tests passed
