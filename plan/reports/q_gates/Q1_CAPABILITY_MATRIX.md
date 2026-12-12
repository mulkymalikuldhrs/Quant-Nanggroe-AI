# Q1_CAPABILITY_MATRIX.md — Implemented / Partial / Stub / Dead / Unknown

Generated: 2026-11-25 (read-only Q1 audit)

## Classification snapshot

| Capability | State | Evidence |
|-----------|-------|----------|
| Trading permission gate | implemented (shut) | `quant_nanggroe/engine/risk/trading_permission.py`; 0 strategies admitted; PF floor 1.30 |
| Kill switch | implemented (levels 1-3) | `quant_nanggroe/engine/risk/kill_switch.py`; NO_STATE_FILE |
| Execution gateway | implemented (single) | `quant_nanggroe/engine/execution/manager.py`; ExecutionManager.execute_order :325 |
| Account policy | implemented (fail-closed, hardcoded deny 214157/fundedelite) | `quant_nanggroe/engine/execution/account_policy.py`; :97-98 |
| Walk-forward harness v2 | implemented | `scripts/run_wf_validation.py`; 12/13 anchors |
| Journal | implemented | `quant_nanggroe/engine/journal_sync.py`; 72 rows, unresolved 2 |
| Self-eval | implemented | strategy_evaluator; demote on registry |
| Hedge fund bridge | implemented (abstains) | 95 providers measured; 0 voting |
| API health/doctor | implemented | `quant_nanggroe/api/routes/`; /health, /order, /api/system/doctor |
| Scheduler | implemented | candle_scheduler + scheduler; cross-process lock |
| Dashboard | implemented | 42 pages; honesty sweep pending (T6.x) |
| Rust port | **blocked** | no cargo/rustc/rustup toolchain |

## Partial / stub / dead / unknown
- **Partial**: Dashboard honesty sweep (T6.x status pending); API websocket layer unverified in this snapshot.
- **Stub**: Hedge fund bridge abstains (no voting) — documented as honest DEGRADED, not stub-with-fake.
- **Dead**: `quant_nanggroe.pipeline.factory` branches (4 in qna.py) — documented, not yet fixed.
- **Unknown**: Rust port toolchain; graphify graph file.

## Commands run / exit codes
| Command | Result |
|---------|--------|
| `grep -rn "class HedgeFundBridge\|available" agents/hedge_fund_bridge.py` | ok |
| `grep -rn "ExecutionManager" quant_nanggroe/` | ok |

## Verification refresh (2026-11-25)

| Check | Observed |
|-------|----------|
| `python scripts/check_imports.py` | exit 0 — “clean, no module imports an undefined package name” |
| `python scripts/phantom_gate.py` | exit 0 — 101 baseline phantom names, 0 new, 300 orphans, 1306 files |
| `python scripts/r0_baseline.py --check` | exit 0 — “OK: baseline matches” |
| API app import | `RuntimeError: REFUSING TO BOOT` without `QNAI_JWT_SECRET` (fail-closed, expected) |
| OpenAPI export | 193 paths, 65 component schemas, 312,262 bytes under an isolated test env |
| Engine wiring log | `WIRED 96/96 engine strategy providers` |
| Rust toolchain | `rustc`, `cargo`, `rustup` absent |

Classification correction: Rust port is **blocked/absent**, not “unknown”.
Graphify graph is **absent**, not “unknown”. Both are now recorded as facts.

## Gate evidence
- Gate: Q1
- Generated: 2026-11-25
- Commands: `python scripts/check_imports.py`; `python scripts/phantom_gate.py`; `python scripts/r0_baseline.py --check`
- Result: PASS
