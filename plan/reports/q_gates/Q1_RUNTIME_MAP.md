# Q1_RUNTIME_MAP.md — Process Topology and Dependency Map

Generated: 2026-11-25 (read-only Q1 audit)

## Process topology
- **API server**: `quant_nanggroe/api/app.py` FastAPI; lifespan starts scheduler if `QNA_SCHEDULER_ENABLED=1` (line 113); closes exchanges on shutdown.
- **Scheduler daemons**: `quant_nanggroe/engine/candle_scheduler.py` (`PipelineScheduler`); `quant_nanggroe/engine/scheduler.py` (`run_batch`).
- **PID / cross-process**: `data/daemons/qna_daemon.pid` file; file lock mechanism for single-scheduler guard.
- **MT5 terminal**: external process `C:\Program Files\MetaTrader 5\terminal64.exe` (present); IPC via MetaTrader5 Python connector.
- **Dashboard**: Next.js dev server / standalone build; proxies to FastAPI backend at `localhost:8000`.

## Dependency graph
- `graphify-out/graph.json` **not found** in repo (missing artifact; node count unknown).
- Scan-scope exclusions: `quant_nanggroe/engine/scan_scope.py`, `scripts/graph_filter.py` exclude `archive/`, `docs/_attic/`, `node_modules`, venv.

## Classified modules (from grep)
| Module | Classification | Evidence |
|--------|----------------|----------|
| `quant_nanggroe.pipeline.factory` | **phantom / not found** | 4 dead branches in qna.py (:873, :951, :967, :1096) |
| `quant_nanggroe.engine.strategy.multi_timeframe` | **phantom import** | `engine/live/adaptive_integration.py:107` |
| `quant_nanggroe.engine.strategy.strategy_selector` | **phantom import** | `engine/live/adaptive_integration.py:88`, `api/routes/strategies.py:124` |
| `quant_nanggroe.engine.event_engine` | **phantom import** | `agents/manus.py:14` |
| `quant_nanggroe.engine.pattern_recorder.dtw/.embedding/.matrix_profile` | **phantom import** | `scripts/test_pattern_recorder.py`, `hedge_fund/portfolio/main.py:805` |
| `quant_nanggroe.engine.risk.strategy_auto_disable` | **phantom import** | `scripts/auto_rotate.py:29` |
| `quant_nanggroe.engine.visualization.dashboard` | **phantom import** | `scripts/test_visualization.py:7` |
| `quant_nanggroe.warp_provider` | **phantom / not found** | `quant_nanggroe/live_engine.py:1456` |
| `quant_nanggroe.engine.strategies` (registry) | **implemented** | 103 decorators / 98 files |
| `quant_nanggroe.engine.risk.trading_permission` | **implemented** | gate shut; 0 admitted |
| `quant_nanggroe.engine.risk.kill_switch` | **implemented** | 3 levels; flatten at :1211 |
| `quant_nanggroe.engine.execution.manager` | **implemented** | ExecutionManager.execute_order :325 |
| `quant_nanggroe.api.routes` (41 `.py` files) | **implemented** | `find quant_nanggroe/api/routes -name '*.py' \| wc -l` = 41; OpenAPI exposes 193 paths |

## Commands run / exit codes
| Command | Result |
|---------|--------|
| `ls quant_nanggroe/engine/scan_scope.py scripts/graph_filter.py` | both exist |
| `ls graphify-out/graph.json` | **not found** (`No such file or directory`) |
| `grep -r "pipeline.factory" qna.py` | 4 hits (dead branches) |
| `grep -r "multi_timeframe\|strategy_selector" quant_nanggroe/` | hits in adaptive_integration.py, api/routes/strategies.py |

## Verified entry points (2026-11-25)
| Location | Fact |
|----------|------|
| `qna.py` | `def main() -> int` (search symbol, line shifts) |
| `qna.py` | `if __name__ == "__main__"` |
| `qna.py` | imports `create_app`, calls `uvicorn.run(app, ...)` |
| `qna_tray.py:143` | tray entry point |
| `quant_nanggroe/api/app.py:205` | `def create_app() -> FastAPI` |
| `quant_nanggroe/api/app.py:726` | module-level `app = create_app()` |
| `quant_nanggroe/api/app.py:113` | scheduler starts only when `QNA_SCHEDULER_ENABLED=1` |
| `quant_nanggroe/api/app.py:234-235` | shared kill-switch state configured at boot |
| `qna.py:59` | `PID_FILE = PID_DIR / "qna_daemon.pid"` |
| `qna.py:557-558` | daemon starts `start_candle_scheduler()` |

The API module cannot be imported without `QNAI_JWT_SECRET`; import exits with
`RuntimeError: REFUSING TO BOOT` (boot guard at `app.py:216-223`). OpenAPI export
therefore used a throwaway test secret and an isolated kill-switch state path.

## Gate evidence
- Gate: Q1
- Generated: 2026-11-25
- Commands: `rg -n "__main__|uvicorn.run|create_app" qna.py qna_tray.py quant_nanggroe/api`; `find quant_nanggroe/api/routes -name '*.py' | wc -l`
- Result: PASS
