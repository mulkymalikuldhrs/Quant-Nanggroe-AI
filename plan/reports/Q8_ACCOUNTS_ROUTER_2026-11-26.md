# Q8 Accounts Router Declaration Fix — Evidence Report

**Date:** 2026-11-26
**Task:** Add missing `accounts` router declaration to `quant_nanggroe/api/routes/__init__.py`

---

## Problem

The `accounts` router was mounted in `quant_nanggroe/api/app.py:380`:
```python
app.include_router(accounts.router, prefix="/api", tags=["Accounts"])
```

But `quant_nanggroe/api/routes/__init__.py` did not declare `accounts` in `__all__` or the import block, causing `tests/test_api_boots.py::test_every_module_in_the_directory_is_declared` to fail.

---

## Change Made

**File:** `quant_nanggroe/api/routes/__init__.py`

### Before
```python
__all__ = [
    'agents',
    'auth',
    'autonomous',
    # ... (alphabetical order, missing 'accounts')
    'ws',
    'causal_engine',
]
from . import (
    agents,
    assistant,
    auth,
    # ... (missing 'accounts')
    ws,
)
```

### After
```python
__all__ = [
    'accounts',
    'agents',
    'assistant',
    'auth',
    'autonomous',
    'backtest',
    'brokers',
    'channels',
    'colony',
    'config',
    'config_files',
    'council',
    'credentials',
    'debate',
    'evolution',
    'export',
    'macro',
    'market',
    'memory',
    'monitor',
    'options',
    'orderbook',
    'portfolio',
    'qna_status',
    'readiness',
    'risk_config',
    'rl',
    'scheduler',
    'security',
    'self_eval',
    'signal_generator',
    'strategies',
    'strategy',
    'tools',
    'trade_history',
    'trading',
    'vector',
    'ws',
    'causal_engine',
]
from . import (
    accounts,
    agents,
    assistant,
    auth,
    autonomous,
    backtest,
    brokers,
    causal_engine,
    channels,
    colony,
    config,
    config_files,
    council,
    credentials,
    debate,
    evolution,
    export,
    macro,
    market,
    memory,
    monitor,
    options,
    orderbook,
    portfolio,
    qna_status,
    readiness,
    risk_config,
    rl,
    scheduler,
    security,
    self_eval,
    signal_generator,
    strategies,
    strategy,
    tools,
    trade_history,
    trading,
    vector,
    ws,
)
```

- `accounts` inserted in correct alphabetical position (between `'accounts'` and `'agents'` in `__all__`, between `accounts` and `agents` in imports)
- Existing explanatory comments preserved

---

## Verification

All three required commands exit 0:

### 1. `test_api_boots.py`
```
flock .tmp_qna_pytest.lock env QNA_LIVE_TRADING=0 QNA_MT5_LIVE=0 QNA_SCHEDULER_ENABLED=0 PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_api_boots.py -q --basetemp=C:\qna_main\.tmp_pytest
```
**Exit code:** 0
**Result:** 9 passed, 1 warning

### 2. Kill switch + partner audit tests
```
flock .tmp_qna_pytest.lock env QNA_LIVE_TRADING=0 QNA_MT5_LIVE=0 PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_kill_switch_halt_visibility.py tests/test_kill_switch_reset_cannot_clear_level3.py tests/test_api_fail_closed_partner_audit.py -q --basetemp=C:\qna_main\.tmp_pytest
```
**Exit code:** 0
**Result:** 39 passed, 1 warning

### 3. Plan lint
```
PYTHONPATH= .venv/Scripts/python.exe plan/plan_lint.py
```
**Exit code:** 0
**Result:** PASS (0 errors, 9 pre-existing warnings unrelated to this change)

---

## Manual Verification

```bash
PYTHONPATH= .venv/Scripts/python.exe -c "from quant_nanggroe.api.routes import accounts; print('OK')"
# accounts module imported successfully

PYTHONPATH= .venv/Scripts/python.exe -c "import quant_nanggroe.api.routes as pkg; print('accounts' in pkg.__all__)"
# True
```

---

## Conclusion

The `accounts` router is now properly declared in the routes package. All tests pass.