> **ARCHIVED from `.mimocode/` on 2026-10-02 — agent note, not a document of record.**
>
> Single agent note. Not referenced by any code.
>
> Nothing in the live tree references this file. It is preserved because it contains measurements that took real work to produce, and deleted from the repo root because an unreferenced note in a dot-directory is a reachability defect.
>
> For current state see [`../../REPO_CLEANUP_2026-10-02.md`](../../REPO_CLEANUP_2026-10-02.md) and [`../../GAPS.md`](../../GAPS.md). Content below is verbatim and UNVERIFIED.

---

# FINAL PUSH — Production Readiness

## CRITICAL FINDING

The entire risk system is decorative because `build_execution_manager()` creates a NEW `ExecutionManager + RiskManager + PaperBroker + KillSwitch` on every call. The autonomous pipeline calls this 2-3 times per cycle. All accumulated state (daily P&L, trade counts, positions, kill switch thresholds) is lost. The constitutional risk limits (1% daily loss, 5 trades/day, 3x leverage) never trigger.

---

## Fix 1: Singleton ExecutionManager (CRITICAL)

File: `quant_nanggroe/engine/execution/builder.py`

Add a module-level singleton with thread-safe lazy init:
```python
import threading
_em_singleton: Optional[ExecutionManager] = None
_em_lock = threading.Lock()

def build_execution_manager(allow_live: Optional[bool] = None) -> ExecutionManager:
    global _em_singleton
    if _em_singleton is not None:
        return _em_singleton
    with _em_lock:
        if _em_singleton is not None:
            return _em_singleton
        # ... existing build logic ...
        _em_singleton = em
        return _em_singleton
```

Then verify all 8 call sites use this singleton. Key files:
- `quant_nanggroe/engine/agentic/autonomous.py` (lines 1149, 1226)
- `quant_nanggroe/api/routes/trading.py`
- `quant_nanggroe/api/routes/wiring_compat.py`

## Fix 2: Pipeline caches ExecutionManager

File: `quant_nanggroe/engine/agentic/autonomous.py`

In `_init_services()` or `__init__`, cache the execution manager:
```python
from quant_nanggroe.engine.execution.builder import build_execution_manager
self._em = build_execution_manager()
```

Then in `_check_risk()` and `_make_decision()`, use `self._em` instead of calling `build_execution_manager()`.

## Fix 3: Clean up qna.py DEFAULT_AGENTS

File: `qna.py`

The DEFAULT_AGENTS dict references 8 nonexistent modules. Either:
- Remove the nonexistent agents and keep only `researcher`
- Or remove the daemon agent system entirely (it's not used by the API server)

Best approach: remove the broken references. The API server and autonomous pipeline don't use DEFAULT_AGENTS.

## Fix 4: Backend /api/qna-status route

File: quant_nanggroe/api/routes/ (create new or add to existing)

Create a simple route that returns system status:
```python
@router.get("/api/qna-status")
async def qna_status():
    return {
        "version": "4.3.4",
        "scheduler": _default_scheduler.is_running if _default_scheduler else False,
        "kill_switch": KillSwitch().status(),
        "uptime": ...,
    }
```

## Fix 5: Frontend backtest page null crash

File: dashboard/src/app/backtest/page.tsx

The `result` state starts as `null` but JSX accesses `result.totalReturn` without null check. Add guard:
```tsx
{result && (
  <div>... result.totalReturn ...</div>
)}
```

## Fix 6: Wire remaining stub endpoints

These endpoints currently return `_stub: True` but could return real data:

| Endpoint | Real data available? | Fix |
|----------|---------------------|-----|
| `/api/agents/decisions` | No — no decision history stored | Keep stub, document |
| `/api/backtest/engines` | Yes — dynamic from registry | Wire to `list_strategies()` |
| `/api/backtest/factors` | Partially — factor zoo exists | Wire to factor store |
| `/api/trading/exchanges` | Yes — ExchangeManager has status | Wire to ExchangeManager |
| `/api/market/sentiment` | No — no sentiment provider | Keep stub |
| `/api/market/signals` | Yes — pipeline generates signals | Wire to last pipeline result |
| `/api/portfolio/performance` | Yes — RiskManager has P&L data | Compute from trade history |

## Fix 7: Wire colony/channels or remove

These pages are entirely stub. Either:
- Implement real colony orchestration
- Or remove the pages from the sidebar and mark as "Coming Soon"

Recommendation: Mark as "Coming Soon" to avoid misleading users.

## Fix 8: Wire tools execute endpoint

File: quant_nanggroe/api/routes/tools.py

The `/api/tools/{id}/execute` endpoint recognizes tools but doesn't dispatch. Wire it:
```python
@router.post("/tools/{tool_id}/execute")
async def execute_tool(tool_id: str, params: dict = {}):
    from quant_nanggroe.agents.tools import get_tool
    tool = get_tool(tool_id)
    if tool is None:
        return {"error": f"Tool {tool_id} not found"}
    result = await tool.execute(**params) if hasattr(tool, 'execute') else tool.run(**params)
    return {"tool_id": tool_id, "result": result, "executed": True}
```

## Fix 9: Wire market/signals to pipeline results

File: quant_nanggroe/api/routes/market.py

The `/api/market/signals` endpoint returns hardcoded data. Wire to the last pipeline result:
```python
@router.get("/signals")
async def get_signals():
    from quant_nanggroe.engine.agentic import get_autonomous_pipeline
    pipeline = get_autonomous_pipeline()
    last = pipeline._last_result
    if last:
        return {"signals": [{"symbol": last.symbol, "signal": last.signal, "confidence": last.confidence}]}
    return {"signals": []}
```

## Fix 10: Wire portfolio/performance

File: quant_nanggroe/api/routes/portfolio.py

The `/portfolio/performance` returns zeros. Compute from trade history:
```python
@router.get("/performance")
async def get_performance():
    # Read from pnl.csv if available
    # Compute: total return, sharpe, sortino, win rate, profit factor
    from quant_nanggroe.engine.state_writer import PaperStateReader
    reader = PaperStateReader()
    pnl_data = reader.read_csv("pnl.csv")
    if not pnl_data:
        return {"total_return": 0, "sharpe": 0, "sortino": 0, "win_rate": 0, "profit_factor": 0}
    # ... compute metrics from pnl_data
```

---

## Execution: 4 Sub-agents

| Agent | Scope |
|-------|-------|
| **gen-1** | Fix 1+2: Singleton ExecutionManager + pipeline caching |
| **gen-2** | Fix 3+4+5: qna.py cleanup, qna-status route, backtest null crash |
| **gen-3** | Fix 6+8+9+10: Wire stub endpoints (exchanges, signals, performance, tools execute) |
| **gen-4** | Fix 7: Colony/channels — mark as "Coming Soon" in frontend |

## Verification
- `py_compile` all modified files
- `pytest tests/test_risk_checks.py tests/test_engine/test_risk.py -x -q`
- `tsc --noEmit` in dashboard/

---


---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
