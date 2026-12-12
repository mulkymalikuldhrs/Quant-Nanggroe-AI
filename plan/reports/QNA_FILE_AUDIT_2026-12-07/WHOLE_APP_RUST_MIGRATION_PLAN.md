# Rust migration plan: qna_main (Python)

1 package, 1247 source files (238295 lines), 346 test files, 0 UI files, grouped into 139 units.

| Ready | Caution | Blocked | Keep in source language |
| ---: | ---: | ---: | ---: |
| 41 | 69 | 29 | 0 |

## Start here

Best first ports: safe to port (readiness) and worth porting (loops and string work, tests, size).

| # | Unit | Lines | Priority | Readiness | Tests | Bridge | Main risks |
| ---: | --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | `quant_nanggroe/risk/` | 163 | 85 | 100 | 1 | PyO3 | Dynamic typing (1); Class inheritance (1); Exceptions (1) |
| 2 | `qna_journal_analysis.py` | 79 | 85 | 99 | 0 | PyO3 | Dynamic typing (1); Exceptions (1) |
| 3 | `quant_nanggroe/engine/strategy/strategies/` | 86 | 77 | 100 | 2 | PyO3 | Dynamic typing (1); Exceptions (1) |
| 4 | `temp_audit/` | 110 | 76 | 100 | 0 | PyO3 | Exceptions (4) |
| 5 | `quant_nanggroe/hedge_fund/risk/` | 131 | 75 | 100 | 1 | PyO3 | Exceptions (1) |
| 6 | `plan/` | 245 | 73 | 64 | 0 | PyO3 | Hash iteration order (9); String offsets and slicing (3); Regex features the `regex` crate lacks (1) |
| 7 | `quant_nanggroe/engine/orchestrator/` | 305 | 70 | 94 | 0 | PyO3 | Clock and random numbers (3); Exceptions (1) |
| 8 | `quant_nanggroe/skills/` | 176 | 70 | 91 | 0 | PyO3 | Hash iteration order (1); Dynamic typing (1); Class inheritance (1) |
| 9 | `quant_nanggroe/engine/volmodels/` | 198 | 70 | 90 | 1 | PyO3 | numpy array parameters (3); Integer width and overflow (3); Exceptions (6) |
| 10 | `quant_nanggroe/engine/monitoring/` | 514 | 70 | 77 | 2 | PyO3 | Hash iteration order (3); Dynamic typing (4); Division and modulo (1) |

### `quant_nanggroe/risk/`

163 lines in 2 files, wave 0, priority 85, readiness 100, bridge **PyO3**.

- Leaf: imports no other unit.
- 1 test file imports it directly.
- Dynamic typing x1: `quant_nanggroe/risk/portfolio_constraints.py:104`
- Class inheritance x1: `quant_nanggroe/risk/portfolio_constraints.py:97`
- Exceptions x1: `quant_nanggroe/risk/portfolio_constraints.py:175`

### `qna_journal_analysis.py`

79 lines in 1 file, wave 5, priority 85, readiness 99, bridge **PyO3**.

- Imports `quant_nanggroe/engine/`: port it first, or port them together.
- Dynamic typing x1: `qna_journal_analysis.py:32`
- Exceptions x1: `qna_journal_analysis.py:25`

### `quant_nanggroe/engine/strategy/strategies/`

86 lines in 5 files, wave 4, priority 77, readiness 100, bridge **PyO3**.

- Import cycle with quant_nanggroe/engine/monitoring/, quant_nanggroe/engine/live/, quant_nanggroe/exchange/solana/, quant_nanggroe/security/, quant_nanggroe/engine/api/, quant_nanggroe/channels/, quant_nanggroe/api/, quant_nanggroe/agents/debate/, quant_nanggroe/engine/colony/, quant_nanggroe/agents/council/, quant_nanggroe/exchange/clients/, quant_nanggroe/exchange/, quant_nanggroe/engine/nvidia_nim/, quant_nanggroe/engine/guardian/, quant_nanggroe/engine/execution/guards/, quant_nanggroe/engine/execution/brokers/, quant_nanggroe/connectors/, quant_nanggroe/engine/execution/, quant_nanggroe/hedge_fund/utils/, quant_nanggroe/hedge_fund/tools/, quant_nanggroe/engine/causal/, quant_nanggroe/hedge_fund/signals/, quant_nanggroe/engine/evolution/, quant_nanggroe/engine/strategy/, quant_nanggroe/strategies/, quant_nanggroe/engine/strategies/ml/, quant_nanggroe/engine/strategies/quantmuse/, quant_nanggroe/engine/strategies/, quant_nanggroe/engine/backtest/engines/, quant_nanggroe/engine/backtest/, quant_nanggroe/engine/analytics/, quant_nanggroe/engine/agentic/committee/, quant_nanggroe/utils/, quant_nanggroe/engine/core/, quant_nanggroe/data/, quant_nanggroe/engine/agentic/, quant_nanggroe/engine/, quant_nanggroe/engine/risk/, quant_nanggroe/agents/bridges/, quant_nanggroe/agents/, quant_nanggroe/api/routes/, quant_nanggroe/accounts/, quant_nanggroe/: port them together.
- Imports `quant_nanggroe/engine/strategies/`: port it first, or port them together.
- 2 test files import it directly.
- Dynamic typing x1: `quant_nanggroe/engine/strategy/strategies/crypto_specific.py:20`
- Exceptions x1: `quant_nanggroe/engine/strategy/strategies/crypto_specific.py:17`

### `temp_audit/`

110 lines in 1 file, wave 0, priority 76, readiness 100, bridge **PyO3**.

- Leaf: imports no other unit.
- Exceptions x4: `temp_audit/traverse_qna.py:45`, `temp_audit/traverse_qna.py:59`, `temp_audit/traverse_qna.py:85`

### `quant_nanggroe/hedge_fund/risk/`

131 lines in 2 files, wave 5, priority 75, readiness 100, bridge **PyO3**.

- Imports `quant_nanggroe/engine/risk/`, `quant_nanggroe/hedge_fund/tools/`, `quant_nanggroe/hedge_fund/utils/`: port them first, or port them together.
- 1 test file imports it directly.
- Exceptions x1: `quant_nanggroe/hedge_fund/risk/guard.py:111`

## Order by package

Packages come after the workspace packages they use. Inside a package, port by wave: a unit's imports are in earlier waves.

### 1. quant-nanggroe-ai (`.`, portable, 346 test files)

| Wave | Unit | Status | Lines | Readiness | Bridge | Main risks |
| ---: | --- | --- | ---: | ---: | --- | --- |
| 0 | `quant_nanggroe/bridge/` | ready | 1 | 100 | PyO3 | - |
| 0 | `quant_nanggroe/daemons/` | ready | 0 | 100 | PyO3 | - |
| 0 | `quant_nanggroe/engine/integration/` | ready | 1 | 100 | PyO3 | - |
| 0 | `quant_nanggroe/engine/pattern_recorder/` | ready | 1 | 100 | PyO3 | - |
| 0 | `quant_nanggroe/risk/` | ready | 163 | 100 | PyO3 | Dynamic typing (1); Class inheritance (1) |
| 0 | `temp_audit/` | ready | 110 | 100 | PyO3 | Exceptions (4) |
| 0 | `fedwatch/` | ready | 44 | 99 | PyO3 | Dynamic typing (1); Exceptions (2) |
| 0 | `quant_nanggroe/core/regime/` | caution | 125 | 99 | PyO3 | Dynamic typing (3); Class inheritance (1) |
| 0 | `quant_nanggroe/database/alembic/versions/` | caution | 182 | 99 | PyO3 | - |
| 0 | `quant_nanggroe/engine/state/` | caution | 184 | 97 | PyO3 | Clock and random numbers (4); Exceptions (1) |
| 0 | `quant_nanggroe/core/config/` | ready | 118 | 96 | PyO3 | Class inheritance (2) |
| 0 | `quant_nanggroe/engine/scanner/` | caution | 135 | 96 | PyO3 | Integer width and overflow (1); Clock and random numbers (1) |
| 0 | `quant_nanggroe/engine/visualization/` | caution | 197 | 96 | PyO3 | numpy array parameters (1); Exceptions (3) |
| 0 | `config/` | caution | 77 | 94 | PyO3 | Dynamic typing (9); Exceptions (1) |
| 0 | `quant_nanggroe/skills/` | ready | 176 | 91 | PyO3 | Hash iteration order (1); Dynamic typing (1) |
| 0 | `qna_tray.py` | caution | 119 | 90 | PyO3 | State outside the arguments (globals, environment) (2); Concurrency (1) |
| 0 | `quant_nanggroe/engine/volmodels/` | ready | 198 | 90 | PyO3 | numpy array parameters (3); Integer width and overflow (3) |
| 0 | `quant_nanggroe/engine/pricing/curves/` | ready | 262 | 88 | PyO3 | Class inheritance (2); Integer width and overflow (2) |
| 0 | `quant_nanggroe/core/advisory/` | ready | 236 | 86 | PyO3 | Dynamic typing (23); Exceptions (2) |
| 0 | `quant_nanggroe/engine/risk/optim/` | ready | 66 | 85 | PyO3 | String offsets and slicing (1); Dynamic typing (5) |
| 0 | `quant_nanggroe/data/models/` | ready | 79 | 80 | PyO3 | Integer width and overflow (2); Exceptions (4) |
| 0 | `quant_nanggroe/agents/personas/` | caution | 342 | 78 | PyO3 | Class inheritance (6); Integer width and overflow (2) |
| 0 | `quant_nanggroe/engine/smc/` | ready | 273 | 78 | PyO3 | String offsets and slicing (4); Hash iteration order (3) |
| 0 | `quant_nanggroe/engine/backtest/optimizers/` | ready | 336 | 77 | PyO3 | numpy array parameters (2); String offsets and slicing (1) |
| 0 | `quant_nanggroe/engine/kelly/` | ready | 478 | 74 | PyO3 | String offsets and slicing (2); Class inheritance (9) |
| 0 | `quant_nanggroe/engine/data/processors/` | ready | 564 | 73 | PyO3 | Hash iteration order (1); Dynamic typing (1) |
| 0 | `quant_nanggroe/engine/ml/` | caution | 524 | 71 | PyO3 | String offsets and slicing (1); Dynamic typing (12) |
| 0 | `plan/reports/q_gates/migrations/` | ready | 748 | 69 | PyO3 | String offsets and slicing (1); Hash iteration order (1) |
| 0 | `quant_nanggroe/engine/api/ws/` | blocked | 144 | 69 | PyO3 | Hash iteration order (1); Async and promises (47) |
| 0 | `gui/` | blocked | 397 | 67 | PyO3 | String offsets and slicing (1); Dynamic code (eval, code built at runtime, computed import) (1) |
| 0 | `plan/` | ready | 245 | 64 | PyO3 | Hash iteration order (9); String offsets and slicing (3) |
| 0 | `quant_nanggroe/engine/pricing/` | blocked | 258 | 64 | PyO3 | Dynamic code (eval, code built at runtime, computed import) (3); Regex features the `regex` crate lacks (1) |
| 0 | `quant_nanggroe/engine/analysis/` | ready | 485 | 61 | PyO3 | String offsets and slicing (6); numpy array parameters (4) |
| 0 | `quant_nanggroe/types/` | caution | 722 | 61 | PyO3 | Class inheritance (40); Dynamic typing (2) |
| 0 | `quant_nanggroe/engine/cot/` | ready | 800 | 60 | PyO3 | String offsets and slicing (1); Hash iteration order (1) |
| 0 | `quant_nanggroe/engine/stress_testing/` | caution | 618 | 54 | PyO3 | String offsets and slicing (14); numpy array parameters (8) |
| 0 | `quant_nanggroe/research/` | ready | 775 | 54 | PyO3 | String offsets and slicing (7); Dynamic typing (9) |
| 0 | `quant_nanggroe/engine/intermarket/` | caution | 465 | 52 | PyO3 | String offsets and slicing (6); numpy array parameters (6) |
| 0 | `quant_nanggroe/engine/risk/quantlib/` | ready | 456 | 51 | PyO3 | numpy array parameters (12); String offsets and slicing (7) |
| 0 | `quant_nanggroe/llm/` | ready | 265 | 51 | PyO3 | String offsets and slicing (2); Hash iteration order (2) |
| 0 | `plan/reports/QNA_FILE_AUDIT_2026-12-07/` | caution | 1083 | 47 | PyO3 | String offsets and slicing (6); Hash iteration order (5) |
| 0 | `quant_nanggroe/core/` | blocked | 391 | 47 | PyO3 | Regex features the `regex` crate lacks (6); Regexes built at runtime (1) |
| 0 | `quant_nanggroe/engine/backtest/loaders/` | caution | 555 | 46 | PyO3 | String offsets and slicing (3); Hash iteration order (3) |
| 0 | `quant_nanggroe/engine/options/` | caution | 1035 | 46 | PyO3 | Hash iteration order (2); numpy array parameters (2) |
| 0 | `quant_nanggroe/engine/screener/` | caution | 1016 | 46 | PyO3 | String offsets and slicing (4); Dynamic typing (16) |
| 0 | `quant_nanggroe/engine/shadow/` | caution | 1097 | 42 | PyO3 | String offsets and slicing (4); Regexes built at runtime (3) |
| 0 | `quant_nanggroe/engine/rl/` | caution | 482 | 39 | PyO3 | String offsets and slicing (14); numpy array parameters (9) |
| 0 | `quant_nanggroe/mcp/` | caution | 1156 | 39 | PyO3 | Hash iteration order (1); Class inheritance (22) |
| 0 | `quant_nanggroe/engine/macro/` | caution | 1266 | 33 | PyO3 | String offsets and slicing (2); Regex features the `regex` crate lacks (1) |
| 0 | `quant_nanggroe/engine/mlanalytics/` | caution | 1117 | 33 | PyO3 | numpy array parameters (22); String offsets and slicing (11) |
| 0 | `quant_nanggroe/backtest/` | caution | 1204 | 31 | PyO3 | String offsets and slicing (30); Dynamic typing (30) |
| 0 | `scratchpad/` | caution | 623 | 28 | PyO3 | String offsets and slicing (32); Hash iteration order (12) |
| 0 | `quant_nanggroe/engine/regime/` | caution | 754 | 25 | PyO3 | String offsets and slicing (13); numpy array parameters (6) |
| 0 | `quant_nanggroe/engine/portfolio/` | blocked | 964 | 22 | PyO3 | numpy array parameters (23); String offsets and slicing (10) |
| 0 | `quant_nanggroe/database/` | blocked | 1115 | 21 | PyO3 | String offsets and slicing (2); Dynamic code (eval, code built at runtime, computed import) (2) |
| 0 | `quant_nanggroe/engine/factors/` | blocked | 12311 | 0 | PyO3 | String offsets and slicing (10); Hash iteration order (5) |
| 0 | `quant_nanggroe/memory/` | caution | 2873 | 0 | PyO3 | Hash iteration order (31); String offsets and slicing (16) |
| 1 | `quant_nanggroe/engine/orchestrator/` | ready | 305 | 94 | PyO3 | Clock and random numbers (3); Exceptions (1) |
| 1 | `quant_nanggroe/db/` | caution | 86 | 91 | PyO3 | Class inheritance (4); Generators (2) |
| 1 | `quant_nanggroe/config/` | ready | 305 | 72 | PyO3 | Hash iteration order (1); Dynamic typing (2) |
| 1 | `gui/screens/` | caution | 565 | 62 | PyO3 | String offsets and slicing (1); Dynamic typing (20) |
| 1 | `quant_nanggroe/observability/` | caution | 555 | 49 | PyO3 | String offsets and slicing (3); Regex features the `regex` crate lacks (1) |
| 1 | `quant_nanggroe/engine/data/` | caution | 1216 | 23 | PyO3 | String offsets and slicing (7); Hash iteration order (2) |
| 1 | `quant_nanggroe/data/providers/` | blocked | 5030 | 0 | PyO3 | String offsets and slicing (23); Hash iteration order (11) |
| 2 | `quant_nanggroe/database/alembic/` | caution | 112 | 95 | PyO3 | Async and promises (5); Exceptions (2) |
| 2 | `quant_nanggroe/engine/fundamental/` | caution | 131 | 89 | PyO3 | String offsets and slicing (2); Number semantics (2) |
| 2 | `quant_nanggroe/providers/` | blocked | 637 | 53 | PyO3 | String offsets and slicing (1); Dynamic code (eval, code built at runtime, computed import) (1) |
| 3 | `quant_nanggroe/core/scoring/` | caution | 1210 | 36 | PyO3 | String offsets and slicing (5); Class inheritance (12) |
| 4 | `quant_nanggroe/engine/strategy/strategies/` | ready | 86 | 100 | PyO3 | Dynamic typing (1); Exceptions (1) |
| 4 | `quant_nanggroe/core/news/` | caution | 72 | 96 | PyO3 | Dynamic typing (1); Class inheritance (1) |
| 4 | `quant_nanggroe/engine/strategies/ml/` | caution | 289 | 81 | PyO3 | Dynamic typing (14); Class inheritance (3) |
| 4 | `quant_nanggroe/engine/execution/guards/` | blocked | 327 | 77 | PyO3 | Hash iteration order (5); String offsets and slicing (1) |
| 4 | `quant_nanggroe/engine/monitoring/` | ready | 514 | 77 | PyO3 | Hash iteration order (3); Dynamic typing (4) |
| 4 | `quant_nanggroe/engine/strategy/` | blocked | 337 | 77 | PyO3 | String offsets and slicing (1); Dynamic code (eval, code built at runtime, computed import) (1) |
| 4 | `quant_nanggroe/agents/bridges/` | caution | 831 | 73 | PyO3 | Dynamic typing (4); Class inheritance (1) |
| 4 | `quant_nanggroe/accounts/` | ready | 420 | 66 | PyO3 | String offsets and slicing (2); Hash iteration order (1) |
| 4 | `quant_nanggroe/hedge_fund/utils/` | ready | 348 | 64 | PyO3 | String offsets and slicing (5); Dynamic typing (4) |
| 4 | `quant_nanggroe/engine/live/` | ready | 621 | 63 | PyO3 | String offsets and slicing (2); Hash iteration order (1) |
| 4 | `quant_nanggroe/engine/colony/` | blocked | 374 | 53 | PyO3 | Hash iteration order (3); String offsets and slicing (1) |
| 4 | `quant_nanggroe/engine/agentic/committee/` | caution | 629 | 47 | PyO3 | String offsets and slicing (27); Hash iteration order (1) |
| 4 | `quant_nanggroe/agents/council/` | caution | 558 | 46 | PyO3 | String offsets and slicing (46); Regex features the `regex` crate lacks (1) |
| 4 | `quant_nanggroe/engine/strategies/quantmuse/` | caution | 946 | 46 | PyO3 | String offsets and slicing (8); Hash iteration order (1) |
| 4 | `quant_nanggroe/engine/core/` | caution | 963 | 45 | PyO3 | String offsets and slicing (1); numpy array parameters (1) |
| 4 | `quant_nanggroe/hedge_fund/tools/` | caution | 842 | 41 | PyO3 | String offsets and slicing (7); Dynamic typing (7) |
| 4 | `quant_nanggroe/engine/guardian/` | caution | 916 | 40 | PyO3 | String offsets and slicing (9); Regexes built at runtime (1) |
| 4 | `quant_nanggroe/engine/evolution/` | caution | 1385 | 33 | PyO3 | String offsets and slicing (4); Hash iteration order (4) |
| 4 | `quant_nanggroe/agents/debate/` | caution | 1045 | 29 | PyO3 | String offsets and slicing (17); Hash iteration order (3) |
| 4 | `quant_nanggroe/strategies/` | blocked | 409 | 29 | PyO3 | String offsets and slicing (34); numpy array parameters (12) |
| 4 | `quant_nanggroe/channels/` | caution | 509 | 26 | PyO3 | String offsets and slicing (11); Hash iteration order (3) |
| 4 | `quant_nanggroe/engine/api/` | blocked | 832 | 23 | PyO3 | Dynamic code (eval, code built at runtime, computed import) (2); String offsets and slicing (1) |
| 4 | `quant_nanggroe/engine/execution/brokers/` | blocked | 1297 | 22 | PyO3 | Dynamic code (eval, code built at runtime, computed import) (1); Dynamic typing (62) |
| 4 | `quant_nanggroe/hedge_fund/signals/` | blocked | 842 | 17 | PyO3 | String offsets and slicing (4); Hash iteration order (2) |
| 4 | `quant_nanggroe/engine/backtest/engines/` | caution | 1479 | 14 | PyO3 | Hash iteration order (12); Regex features the `regex` crate lacks (8) |
| 4 | `quant_nanggroe/exchange/solana/` | caution | 1916 | 5 | PyO3 | String offsets and slicing (4); Hash iteration order (1) |
| 4 | `quant_nanggroe/` | blocked | 4293 | 0 | PyO3 | String offsets and slicing (34); Hash iteration order (6) |
| 4 | `quant_nanggroe/agents/` | blocked | 5342 | 0 | PyO3 | String offsets and slicing (33); Hash iteration order (7) |
| 4 | `quant_nanggroe/api/` | blocked | 1099 | 0 | PyO3 | String offsets and slicing (5); Hash iteration order (3) |
| 4 | `quant_nanggroe/api/routes/` | blocked | 11005 | 0 | PyO3 | String offsets and slicing (75); Hash iteration order (33) |
| 4 | `quant_nanggroe/connectors/` | caution | 2179 | 0 | PyO3 | Hash iteration order (4); String offsets and slicing (3) |
| 4 | `quant_nanggroe/data/` | caution | 2463 | 0 | PyO3 | String offsets and slicing (8); Hash iteration order (4) |
| 4 | `quant_nanggroe/engine/` | blocked | 14362 | 0 | PyO3 | String offsets and slicing (85); Hash iteration order (40) |
| 4 | `quant_nanggroe/engine/agentic/` | blocked | 7301 | 0 | PyO3 | String offsets and slicing (34); Hash iteration order (11) |
| 4 | `quant_nanggroe/engine/analytics/` | caution | 2059 | 0 | PyO3 | Hash iteration order (10); String offsets and slicing (9) |
| 4 | `quant_nanggroe/engine/backtest/` | caution | 8989 | 0 | PyO3 | String offsets and slicing (51); numpy array parameters (39) |
| 4 | `quant_nanggroe/engine/causal/` | caution | 3024 | 0 | PyO3 | String offsets and slicing (11); Dynamic typing (5) |
| 4 | `quant_nanggroe/engine/execution/` | caution | 6268 | 0 | PyO3 | Hash iteration order (21); String offsets and slicing (16) |
| 4 | `quant_nanggroe/engine/nvidia_nim/` | caution | 1855 | 0 | PyO3 | String offsets and slicing (6); Hash iteration order (2) |
| 4 | `quant_nanggroe/engine/risk/` | caution | 12475 | 0 | PyO3 | numpy array parameters (59); String offsets and slicing (41) |
| 4 | `quant_nanggroe/engine/strategies/` | blocked | 12988 | 0 | PyO3 | String offsets and slicing (154); Hash iteration order (49) |
| 4 | `quant_nanggroe/exchange/` | blocked | 9984 | 0 | PyO3 | Hash iteration order (26); String offsets and slicing (12) |
| 4 | `quant_nanggroe/exchange/clients/` | blocked | 2950 | 0 | PyO3 | String offsets and slicing (10); Dynamic code (eval, code built at runtime, computed import) (1) |
| 4 | `quant_nanggroe/security/` | blocked | 1771 | 0 | PyO3 | Hash iteration order (4); String offsets and slicing (1) |
| 4 | `quant_nanggroe/utils/` | caution | 2048 | 0 | PyO3 | String offsets and slicing (6); Regex features the `regex` crate lacks (4) |
| 5 | `quant_nanggroe/engine/grid_executor_pkg/` | ready | 12 | 100 | PyO3 | - |
| 5 | `quant_nanggroe/engine/risk/causal_engine_pkg/` | ready | 20 | 100 | PyO3 | - |
| 5 | `quant_nanggroe/engine/risk/orderflow_monitor_pkg/` | ready | 8 | 100 | PyO3 | - |
| 5 | `quant_nanggroe/engine/risk/profile_mapper_pkg/` | ready | 22 | 100 | PyO3 | - |
| 5 | `quant_nanggroe/engine/risk/quick_veto_pkg/` | ready | 7 | 100 | PyO3 | - |
| 5 | `quant_nanggroe/engine/risk/vix_gate_pkg/` | ready | 7 | 100 | PyO3 | - |
| 5 | `quant_nanggroe/hedge_fund/risk/` | ready | 131 | 100 | PyO3 | Exceptions (1) |
| 5 | `qna_journal_analysis.py` | ready | 79 | 99 | PyO3 | Dynamic typing (1); Exceptions (1) |
| 5 | `quant_nanggroe/engine/online/` | caution | 67 | 89 | PyO3 | Dynamic typing (5); Class inheritance (1) |
| 5 | `quant_nanggroe/hedge_fund/execution/` | ready | 198 | 78 | PyO3 | String offsets and slicing (4); Dynamic typing (5) |
| 5 | `quant_nanggroe/agents/execution/` | caution | 537 | 71 | PyO3 | String offsets and slicing (3); Dynamic typing (6) |
| 5 | `quant_nanggroe/agents/trader/` | caution | 468 | 55 | PyO3 | String offsets and slicing (5); Regex features the `regex` crate lacks (1) |
| 5 | `quant_nanggroe/agents/risk/` | caution | 807 | 52 | PyO3 | Hash iteration order (6); String offsets and slicing (3) |
| 5 | `quant_nanggroe/engine/models/` | caution | 713 | 49 | PyO3 | numpy array parameters (13); String offsets and slicing (12) |
| 5 | `quant_nanggroe/engine/strategies/archive/` | blocked | 3580 | 0 | PyO3 | String offsets and slicing (110); Dynamic code (eval, code built at runtime, computed import) (1) |
| 5 | `scripts/` | blocked | 37895 | 0 | PyO3 | String offsets and slicing (401); Hash iteration order (240) |
| 6 | `quant_nanggroe/hedge_fund/portfolio/` | caution | 1011 | 45 | PyO3 | String offsets and slicing (2); Hash iteration order (1) |
| 6 | `quant_nanggroe/agents/tools/` | caution | 6111 | 0 | PyO3 | String offsets and slicing (52); Hash iteration order (4) |
| 7 | `quant_nanggroe/agents/crypto/` | caution | 310 | 76 | PyO3 | String offsets and slicing (2); Dynamic typing (2) |
| 7 | `quant_nanggroe/agents/forex/` | caution | 329 | 69 | PyO3 | String offsets and slicing (9); Dynamic typing (2) |
| 7 | `quant_nanggroe/agents/macro/` | caution | 449 | 69 | PyO3 | String offsets and slicing (3); Dynamic typing (3) |
| 7 | `quant_nanggroe/agents/portfolio/` | caution | 367 | 65 | PyO3 | String offsets and slicing (6); Hash iteration order (1) |
| 7 | `quant_nanggroe/agents/researcher/` | caution | 562 | 59 | PyO3 | String offsets and slicing (3); Async and promises (5) |
| 7 | `quant_nanggroe/agents/strategist/` | caution | 392 | 51 | PyO3 | String offsets and slicing (5); Regex features the `regex` crate lacks (3) |
| 7 | `quant_nanggroe/hedge_fund/` | caution | 682 | 45 | PyO3 | String offsets and slicing (1); Hash iteration order (1) |
| 8 | `qna.py` | blocked | 1726 | 0 | PyO3 | String offsets and slicing (10); Dynamic code (eval, code built at runtime, computed import) (1) |

## PyPI dependencies

| Package | Units | Rust | Fit | Note |
| --- | ---: | --- | --- | --- |
| `fastapi` | 6 | - | none | Web framework: keep the app in Python. |
| `uvicorn` | 2 | axum | none | a server is an application rewrite, not a port |
| `pytest` | 1 | - | none | Tooling, not runtime. |
| `starlette` | 1 | - | none | Web framework: keep the app in Python. |
| `yfinance` | 17 | ? | unknown |  |
| `langchain-core` | 16 | ? | unknown |  |
| `metatrader5` | 15 | ? | unknown |  |
| `ccxt` | 6 | ? | unknown |  |
| `alpaca` | 3 | ? | unknown |  |
| `dotenv` | 3 | ? | unknown |  |
| `hidden-regime` | 3 | ? | unknown |  |
| `langchain-openai` | 3 | ? | unknown |  |
| `pypfopt` | 3 | ? | unknown |  |
| `cot-reports` | 2 | ? | unknown |  |
| `financepy` | 2 | ? | unknown |  |
| `fredapi` | 2 | ? | unknown |  |
| `langchain-anthropic` | 2 | ? | unknown |  |
| `langchain-google-genai` | 2 | ? | unknown |  |
| `prometheus-client` | 2 | ? | unknown |  |
| `pydantic-settings` | 2 | ? | unknown |  |
| `pyqt6` | 2 | ? | unknown |  |
| `qlib` | 2 | ? | unknown |  |
| `rdagent` | 2 | ? | unknown |  |
| `src` | 2 | ? | unknown |  |
| `statsmodels` | 2 | ? | unknown |  |
| `torch` | 2 | ? | unknown |  |
| `aimm` | 1 | ? | unknown |  |
| `akshare` | 1 | ? | unknown |  |
| `arch` | 1 | ? | unknown |  |
| `base58` | 1 | ? | unknown |  |
| `build-oos-evidence-v2` | 1 | ? | unknown |  |
| `chromadb` | 1 | ? | unknown |  |
| `docx` | 1 | ? | unknown |  |
| `econml` | 1 | ? | unknown |  |
| `ffn` | 1 | ? | unknown |  |
| `gs-quant` | 1 | ? | unknown |  |
| `hmmlearn` | 1 | ? | unknown |  |
| `ib-insync` | 1 | ? | unknown |  |
| `joblib` | 1 | ? | unknown |  |
| `langgraph` | 1 | ? | unknown |  |
| `lse` | 1 | ? | unknown |  |
| `mnemonic` | 1 | ? | unknown |  |
| `model` | 1 | ? | unknown |  |
| `mtf-framework` | 1 | ? | unknown |  |
| `multi-pair-scanner` | 1 | ? | unknown |  |
| `nautilus-trader` | 1 | ? | unknown |  |
| `openbb` | 1 | ? | unknown |  |
| `openpyxl` | 1 | ? | unknown |  |
| `opentelemetry` | 1 | ? | unknown |  |
| `plotly` | 1 | ? | unknown |  |
| `polygon` | 1 | ? | unknown |  |
| `ptc-cli` | 1 | ? | unknown |  |
| `pyql` | 1 | ? | unknown |  |
| `pystray` | 1 | ? | unknown |  |
| `readiness-score` | 1 | ? | unknown |  |
| `reportlab` | 1 | ? | unknown |  |
| `risk-module` | 1 | ? | unknown |  |
| `solders` | 1 | ? | unknown |  |
| `stockstats` | 1 | ? | unknown |  |
| `tradingagents` | 1 | ? | unknown |  |
| `vollib` | 1 | ? | unknown |  |
| `numpy` | 50 | ndarray | partial | Broadcasting and dtype rules differ; check numerics. |
| `pandas` | 49 | polars | partial | Different API; port by behavior, not by call. |
| `pydantic` | 24 | serde, garde | partial | Validation errors will differ. |
| `scipy` | 13 | ndarray, statrs | partial |  |
| `sklearn` | 6 | linfa | partial | estimators have to be retrained or the model loaded |
| `yaml` | 6 | serde_yaml_ng, saphyr | partial | Round-tripping comments is not covered. |
| `cryptography` | 4 | ring, RustCrypto crates | partial |  |
| `sqlalchemy` | 4 | sqlx | partial | ORM layers port by hand. |
| `xgboost` | 3 | linfa | partial | estimators have to be retrained or the model loaded |
| `matplotlib` | 2 | plotters | partial |  |
| `pil` | 1 | image | partial |  |
| `httpx` | 12 | reqwest | good |  |
| `requests` | 4 | reqwest | good |  |
| `aiohttp` | 2 | reqwest | good |  |
| `structlog` | 2 | tracing | good |  |
| `redis` | 1 | redis | good |  |
| `rich` | 1 | owo-colors, anstream | good |  |
| `websockets` | 1 | tokio-tungstenite | good |  |

## Blocked

- `gui/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `qna.py`: `uvicorn` has no Rust equivalent.
- `quant_nanggroe/`: `fastapi` has no Rust equivalent.
- `quant_nanggroe/agents/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/api/`: `fastapi` has no Rust equivalent.
- `quant_nanggroe/api/routes/`: `fastapi` has no Rust equivalent.
- `quant_nanggroe/core/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/data/providers/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/database/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/`: `pytest` has no Rust equivalent.
- `quant_nanggroe/engine/agentic/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/api/`: `fastapi` has no Rust equivalent.
- `quant_nanggroe/engine/api/ws/`: `fastapi` has no Rust equivalent.
- `quant_nanggroe/engine/colony/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/execution/brokers/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/execution/guards/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/factors/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/portfolio/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/pricing/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/strategies/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/strategies/archive/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/engine/strategy/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/exchange/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/exchange/clients/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/hedge_fund/signals/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/providers/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `quant_nanggroe/security/`: `fastapi` has no Rust equivalent.
- `quant_nanggroe/strategies/`: Uses dynamic code (eval, code built at runtime or computed imports).
- `scripts/`: `uvicorn` has no Rust equivalent.

## Risk guide

- **String offsets and slicing** (High): Rust slices strings at UTF-8 byte offsets that fall on character boundaries. Convert offsets from the source's indexing units as needed and test with non-ASCII text.
- **Regex features the `regex` crate lacks** (High): Lookaround, backreferences and the `y` flag are not in the `regex` crate. Use `fancy-regex` for those patterns, or rewrite them, and test them on non-ASCII text: `\w`, `\b` and case-insensitive matching differ between engines even where a pattern compiles. JS `/i` without `u` never matches a non-ASCII letter to an ASCII one, Rust `(?i)` does (`ſ` matches `s`, the Kelvin sign `K` matches `k`): write `(?i-u)` or compare with `eq_ignore_ascii_case`.
- **Regexes built at runtime** (High): Patterns come from data or config, in the original language's regex syntax. Rust regex syntax differs, so user-visible behavior can change. Pin it with tests on real patterns.
- **Dynamic code (eval, code built at runtime, computed import)** (High): eval, code built and run at runtime, and computed imports have no Rust equivalent. Keep this part in the original language or replace it with an explicit registry.
- **Dynamic typing** (Medium): Values whose shape is checked at runtime need an explicit Rust enum or `serde_json::Value`.
- **Exceptions** (Low): Represent source exceptions with `Result`. Preserve the original exception type and message when errors cross the bridge.
- **Async and promises** (Medium): Promises become futures. Bridge with napi-rs `async fn` or `wasm-bindgen-futures`, or keep the async shell in JS and port the sync core.
- **Generators** (Medium): Lazy generators become iterators, or return a collected Vec across the bridge.
- **Class inheritance** (Medium): Class hierarchies become traits plus composition; `instanceof` checks become enums.
- **Reflection and prototypes** (Medium): Proxy, Reflect, Symbol and prototype tricks need a redesign, not a translation.
- **Number semantics** (Low): JS numbers are f64; bitwise ops truncate to i32; parseInt is lenient. Pick Rust integer types deliberately. Printing differs: `${n}` gives `1e+21`, `1e-7` and `0` for -0 where Rust's `{}` does not, so use `js::number_to_string`. `Math.round` rounds halves up (-2.5 gives -2), Rust's `round` away from zero: use `js::math_round`. `toFixed` rounds exact halves up ((2.5).toFixed(0) is "3"), Rust's `{:.0}` to even.
- **Integer width and overflow** (Medium): Python ints never overflow; C, Go and Java ints wrap or are undefined on overflow. Pick i64, i128 or a bignum crate deliberately, and use wrapping_* where the source wraps.
- **Division and modulo** (Medium): Python `//` and `%` floor toward negative infinity (the remainder takes the sign of the divisor); Rust `/` and `%` truncate. `div_euclid` and `rem_euclid` equal the floor forms only for a positive divisor (`7.div_euclid(-2)` is -3, Python's `7 // -2` is -4): write `q = a / b; if a % b != 0 && (a < 0) != (b < 0) { q - 1 }` and `r = a % b; if r != 0 && (r < 0) != (b < 0) { r + b }`, and record negative divisors. C division by zero is undefined.
- **Hash iteration order** (High): Set and map iteration order comes from the source language's hash function. A port cannot reproduce it: sort before output, or make the order part of the contract.
- **Concurrency** (Medium): Threads, goroutines and locks need a design in Rust (channels, Send/Sync), not a line-by-line translation; keep concurrency in the caller where possible.
- **Runtime changes to code** (High): Code that rewrites classes or modules at runtime has no Rust equivalent: keep it in the source language and port the stable parts.
- **numpy array parameters** (High): `record` passes JSON values, never numpy arrays, so a function that takes `np.ndarray` gets no valid cases on the unit path. Record the app instead (`app record`, `app replay`), or port the function together with a caller that takes and returns plain lists.
- **Clock and random numbers** (Low): Results that depend on the time or on random numbers differ on every run, so a plain recording cannot pin them down. Record with `record --pin-clock` (TS/JS with the napi bridge, Python): `Date.now()`, `new Date()` and `Math.random` (`time.time`, `datetime.now` and `random`) then return fixed values during record, diff and gate, and the port reads the same ones from `src/port/pinned.rs` (`now_ms()`, `random()`, a documented mulberry32). Or pass the time and the seed in as parameters.
- **State outside the arguments (globals, environment)** (Medium): A function that reads or changes a module, package or global variable, or reads the environment, does not depend on its arguments alone: a port owns a second copy of the variable (other code of the source module no longer sees its changes) and a recording holds this machine's value. `bridge` keeps such an export in the source language; port it together with the state, or pass the state in as a parameter.

## Whole app

Shape: **server**.

| Entry point | Kind | Found from |
| --- | --- | --- |
| qna: `qna:main` | cli | pyproject.toml scripts |
| `fedwatch/fedwatch_simple.py` | cli | `if __name__ == '__main__'` at fedwatch/fedwatch_simple.py:47 |
| `gui/main.py` | cli | `if __name__ == "__main__"` at gui/main.py:138 |
| `plan/plan_lint.py` | cli | `if __name__ == "__main__"` at plan/plan_lint.py:278 |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/build_inventory.py` | cli | `if __name__ == "__main__"` at plan/reports/QNA_FILE_AUDIT_2026-12-07/build_inventory.py:179 |
| `plan/reports/q_gates/migrations/add_q_tasks_2026-11-25.py` | server | `uvicorn.run` at plan/reports/q_gates/migrations/add_q_tasks_2026-11-25.py:88 |
| `plan/reports/q_gates/migrations/migrate_plan_2026-11-25.py` | cli | `if __name__ == "__main__"` at plan/reports/q_gates/migrations/migrate_plan_2026-11-25.py:206 |
| `plan/reports/q_gates/migrations/readd_q_tasks_2026-11-29.py` | server | `uvicorn.run` at plan/reports/q_gates/migrations/readd_q_tasks_2026-11-29.py:101 |
| `qna.py` | server | `uvicorn.run` at qna.py:214 |
| `qna_tray.py` | cli | `if __name__ == "__main__"` at qna_tray.py:143 |
| `quant_nanggroe/agents/coder.py` | cli | `if __name__ == '__main__'` at quant_nanggroe/agents/coder.py:163 |
| `quant_nanggroe/api/app.py` | server | `FastAPI(` at quant_nanggroe/api/app.py:303 |
| `quant_nanggroe/engine/agentic/loop_base.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/agentic/loop_base.py:302 |
| `quant_nanggroe/engine/browser_tester.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/browser_tester.py:141 |
| `quant_nanggroe/engine/edge_automation.py` | cli | `if __name__=="__main__"` at quant_nanggroe/engine/edge_automation.py:20 |
| `quant_nanggroe/engine/options/black_scholes.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/options/black_scholes.py:203 |
| `quant_nanggroe/engine/options/implied_vol.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/options/implied_vol.py:167 |
| `quant_nanggroe/engine/options/ssvi.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/options/ssvi.py:250 |
| `quant_nanggroe/engine/qa_server.py` | server | `HTTPServer(` at quant_nanggroe/engine/qa_server.py:85 |
| `quant_nanggroe/engine/qna_autonomous_loop.py` | cli | `if __name__=="__main__"` at quant_nanggroe/engine/qna_autonomous_loop.py:81 |
| `quant_nanggroe/engine/qna_final_integration.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/qna_final_integration.py:95 |
| `quant_nanggroe/engine/strategy_audit_runner.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/strategy_audit_runner.py:332 |
| `quant_nanggroe/engine/uacc_automation.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/engine/uacc_automation.py:115 |
| `quant_nanggroe/research/experiment_contract.py` | cli | `if __name__ == "__main__"` at quant_nanggroe/research/experiment_contract.py:206 |
| `scripts/AUTO_RELEASE_SYSTEM.py` | cli | `if __name__ == "__main__"` at scripts/AUTO_RELEASE_SYSTEM.py:652 |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | cli | `if __name__ == "__main__"` at scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py:1118 |
| `scripts/alpha_destruction.py` | cli | `if __name__ == "__main__"` at scripts/alpha_destruction.py:503 |
| `scripts/anomaly_reporter.py` | cli | `if __name__ == "__main__"` at scripts/anomaly_reporter.py:683 |
| `scripts/audit_all_strategies.py` | cli | `if __name__ == "__main__"` at scripts/audit_all_strategies.py:988 |
| `scripts/audit_forex_data.py` | cli | `if __name__ == "__main__"` at scripts/audit_forex_data.py:60 |
| `scripts/audit_journal_reconciliation.py` | cli | `if __name__ == "__main__"` at scripts/audit_journal_reconciliation.py:242 |
| `scripts/audit_ohlcv_authenticity.py` | cli | `if __name__ == '__main__'` at scripts/audit_ohlcv_authenticity.py:141 |
| `scripts/audit_pipeline_visibility.py` | cli | `if __name__ == "__main__"` at scripts/audit_pipeline_visibility.py:1205 |
| `scripts/auto_rotate.py` | cli | `if __name__ == "__main__"` at scripts/auto_rotate.py:339 |
| `scripts/auto_tune.py` | cli | `if __name__ == "__main__"` at scripts/auto_tune.py:289 |
| `scripts/autonomous_cron.py` | cli | `if __name__ == "__main__"` at scripts/autonomous_cron.py:70 |
| `scripts/backfill_journal.py` | cli | `if __name__ == "__main__"` at scripts/backfill_journal.py:70 |
| `scripts/backtest_all.py` | cli | `if __name__ == "__main__"` at scripts/backtest_all.py:234 |
| `scripts/backtest_animus.py` | cli | `if __name__ == "__main__"` at scripts/backtest_animus.py:365 |
| `scripts/backtest_baseline.py` | cli | `if __name__ == "__main__"` at scripts/backtest_baseline.py:237 |
| `scripts/backtest_dhaher_sltp.py` | cli | `if __name__ == "__main__"` at scripts/backtest_dhaher_sltp.py:125 |
| `scripts/backtest_gate_all.py` | cli | `if __name__ == "__main__"` at scripts/backtest_gate_all.py:269 |
| `scripts/backtest_gate_war.py` | cli | `if __name__ == "__main__"` at scripts/backtest_gate_war.py:221 |
| `scripts/backtest_strategies.py` | cli | `if __name__ == '__main__'` at scripts/backtest_strategies.py:837 |
| `scripts/bench_rust_risk.py` | cli | `if __name__ == "__main__"` at scripts/bench_rust_risk.py:77 |
| `scripts/bh-cli.py` | cli | `if __name__ == "__main__"` at scripts/bh-cli.py:484 |
| `scripts/bootstrap_lifecycle.py` | cli | `if __name__ == "__main__"` at scripts/bootstrap_lifecycle.py:95 |
| `scripts/broker_diagnostic.py` | cli | `if __name__ == "__main__"` at scripts/broker_diagnostic.py:279 |
| `scripts/build_file_index.py` | cli | `if __name__ == "__main__"` at scripts/build_file_index.py:294 |
| `scripts/build_oos_evidence_v2.py` | cli | `if __name__ == "__main__"` at scripts/build_oos_evidence_v2.py:456 |
| `scripts/build_rust_risk.py` | cli | `if __name__ == "__main__"` at scripts/build_rust_risk.py:69 |
| `scripts/build_static.py` | cli | `if __name__ == "__main__"` at scripts/build_static.py:656 |
| `scripts/calibrate_slippage.py` | cli | `if __name__ == "__main__"` at scripts/calibrate_slippage.py:376 |
| `scripts/campaign_strategies.py` | cli | `if __name__ == "__main__"` at scripts/campaign_strategies.py:526 |
| `scripts/check_exchange_ready.py` | cli | `if __name__ == "__main__"` at scripts/check_exchange_ready.py:279 |
| `scripts/check_graph_report.py` | cli | `if __name__ == "__main__"` at scripts/check_graph_report.py:79 |
| `scripts/check_imports.py` | cli | `if __name__ == "__main__"` at scripts/check_imports.py:175 |
| `scripts/check_lifecycle.py` | cli | `if __name__ == "__main__"` at scripts/check_lifecycle.py:82 |
| `scripts/ci_compliance_gate.py` | cli | `if __name__ == "__main__"` at scripts/ci_compliance_gate.py:81 |
| `scripts/classify_fx_strategies.py` | cli | `if __name__ == "__main__"` at scripts/classify_fx_strategies.py:206 |
| `scripts/cot_weekly_review.py` | cli | `if __name__ == "__main__"` at scripts/cot_weekly_review.py:429 |
| `scripts/council_baseline_scan.py` | cli | `if __name__ == "__main__"` at scripts/council_baseline_scan.py:71 |
| `scripts/council_expectancy_scan.py` | cli | `if __name__ == "__main__"` at scripts/council_expectancy_scan.py:84 |
| `scripts/dashboard_server.py` | server | `HTTPServer(` at scripts/dashboard_server.py:102 |
| `scripts/data_authenticity_gate.py` | cli | `if __name__ == "__main__"` at scripts/data_authenticity_gate.py:229 |
| `scripts/deploy.py` | cli | `if __name__ == "__main__"` at scripts/deploy.py:310 |
| `scripts/disaster_recovery_drill.py` | cli | `if __name__ == "__main__"` at scripts/disaster_recovery_drill.py:360 |
| `scripts/docs_drift_audit.py` | cli | `if __name__ == "__main__"` at scripts/docs_drift_audit.py:400 |
| `scripts/factor_regression.py` | cli | `if __name__ == "__main__"` at scripts/factor_regression.py:537 |
| `scripts/fetch_backtest_data.py` | cli | `if __name__ == "__main__"` at scripts/fetch_backtest_data.py:83 |
| `scripts/fetch_forex_ohlcv.py` | cli | `if __name__ == "__main__"` at scripts/fetch_forex_ohlcv.py:135 |
| `scripts/fetch_real_ohlcv.py` | cli | `if __name__ == "__main__"` at scripts/fetch_real_ohlcv.py:253 |
| `scripts/find_mt5_import_side_effect.py` | cli | `if __name__ == "__main__"` at scripts/find_mt5_import_side_effect.py:75 |
| `scripts/find_orphans.py` | cli | `if __name__ == "__main__"` at scripts/find_orphans.py:313 |
| `scripts/fuzz_trading_permission.py` | cli | `if __name__ == "__main__"` at scripts/fuzz_trading_permission.py:113 |
| `scripts/generate_openapi.py` | cli | `if __name__ == "__main__"` at scripts/generate_openapi.py:38 |
| `scripts/generate_state_snapshot.py` | cli | `if __name__ == "__main__"` at scripts/generate_state_snapshot.py:373 |
| `scripts/generate_strategies.py` | cli | `if __name__ == "__main__"` at scripts/generate_strategies.py:998 |
| `scripts/graph_filter.py` | cli | `if __name__ == "__main__"` at scripts/graph_filter.py:241 |
| `scripts/graph_gate.py` | cli | `if __name__ == "__main__"` at scripts/graph_gate.py:131 |
| `scripts/graphify.py` | cli | `if __name__ == "__main__"` at scripts/graphify.py:154 |
| `scripts/graphify_scan.py` | cli | `if __name__ == "__main__"` at scripts/graphify_scan.py:297 |
| `scripts/health_check.py` | cli | `if __name__ == "__main__"` at scripts/health_check.py:129 |
| `scripts/ingest_panel.py` | cli | `if __name__ == "__main__"` at scripts/ingest_panel.py:388 |
| `scripts/install_graph_filter_hooks.py` | cli | `if __name__ == "__main__"` at scripts/install_graph_filter_hooks.py:196 |
| `scripts/kill_negative_strategies.py` | cli | `if __name__ == "__main__"` at scripts/kill_negative_strategies.py:58 |
| `scripts/kill_switch_drill.py` | cli | `if __name__ == "__main__"` at scripts/kill_switch_drill.py:400 |
| `scripts/launch_full.py` | cli | `if __name__ == "__main__"` at scripts/launch_full.py:269 |
| `scripts/live_account_readonly_probe.py` | cli | `if __name__ == "__main__"` at scripts/live_account_readonly_probe.py:128 |
| `scripts/log_coverage.py` | cli | `if __name__ == "__main__"` at scripts/log_coverage.py:106 |
| `scripts/map_wiring.py` | cli | `if __name__ == "__main__"` at scripts/map_wiring.py:150 |
| `scripts/measure_oos_evidence.py` | cli | `if __name__ == "__main__"` at scripts/measure_oos_evidence.py:906 |
| `scripts/measure_oos_evidence_by_magic.py` | cli | `if __name__ == "__main__"` at scripts/measure_oos_evidence_by_magic.py:131 |
| `scripts/measure_oos_evidence_momentum.py` | cli | `if __name__ == "__main__"` at scripts/measure_oos_evidence_momentum.py:127 |
| `scripts/migrate_strategies.py` | cli | `if __name__ == "__main__"` at scripts/migrate_strategies.py:76 |
| `scripts/migrate_unresolved_null.py` | cli | `if __name__ == "__main__"` at scripts/migrate_unresolved_null.py:153 |
| `scripts/momentum_magic_verify.py` | cli | `if __name__ == "__main__"` at scripts/momentum_magic_verify.py:225 |
| `scripts/momentum_sweep.py` | cli | `if __name__ == "__main__"` at scripts/momentum_sweep.py:280 |
| `scripts/monthly_council.py` | cli | `if __name__ == "__main__"` at scripts/monthly_council.py:413 |
| `scripts/oos_decay_tracker.py` | cli | `if __name__ == "__main__"` at scripts/oos_decay_tracker.py:105 |
| `scripts/opt_dhaher_grid.py` | cli | `if __name__ == '__main__'` at scripts/opt_dhaher_grid.py:143 |
| `scripts/optimize_params.py` | cli | `if __name__ == '__main__'` at scripts/optimize_params.py:150 |
| `scripts/order_send_gate.py` | cli | `if __name__ == "__main__"` at scripts/order_send_gate.py:76 |
| `scripts/paper_completion_gate.py` | cli | `if __name__ == "__main__"` at scripts/paper_completion_gate.py:497 |
| `scripts/paper_trade_hedge_fund.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_hedge_fund.py:385 |
| `scripts/paper_trade_new_quant.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_new_quant.py:215 |
| `scripts/paper_trade_prob_dist.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_prob_dist.py:419 |
| `scripts/paper_trade_run.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_run.py:361 |
| `scripts/paper_trade_run_all.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_run_all.py:266 |
| `scripts/paper_trade_run_all_canonical.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_run_all_canonical.py:264 |
| `scripts/paper_trade_run_all_temp.py` | cli | `if __name__ == "__main__"` at scripts/paper_trade_run_all_temp.py:271 |
| `scripts/path_portability_gate.py` | cli | `if __name__ == "__main__"` at scripts/path_portability_gate.py:198 |
| `scripts/permission_evidence_gate.py` | cli | `if __name__ == "__main__"` at scripts/permission_evidence_gate.py:393 |
| `scripts/phantom_gate.py` | cli | `if __name__ == "__main__"` at scripts/phantom_gate.py:345 |
| `scripts/phase5_fangbot_grid.py` | cli | `if __name__ == '__main__'` at scripts/phase5_fangbot_grid.py:123 |
| `scripts/phase5_risk_optimizer.py` | cli | `if __name__ == "__main__"` at scripts/phase5_risk_optimizer.py:247 |
| `scripts/port_vibe_factors.py` | cli | `if __name__ == "__main__"` at scripts/port_vibe_factors.py:381 |
| `scripts/promote_strategy.py` | cli | `if __name__ == "__main__"` at scripts/promote_strategy.py:310 |
| `scripts/purge_archive_wf.py` | cli | `if __name__ == "__main__"` at scripts/purge_archive_wf.py:56 |
| `scripts/qa_live_monitor.py` | cli | `if __name__ == "__main__"` at scripts/qa_live_monitor.py:176 |
| `scripts/qna-architect.py` | cli | `if __name__ == "__main__"` at scripts/qna-architect.py:697 |
| `scripts/qna-cli.py` | server | `uvicorn.run` at scripts/qna-cli.py:341 |
| `scripts/qna-export.py` | cli | `if __name__ == "__main__"` at scripts/qna-export.py:292 |
| `scripts/qna-toggle.py` | cli | `if __name__ == "__main__"` at scripts/qna-toggle.py:219 |
| `scripts/qna-warehouse-query.py` | cli | `if __name__ == "__main__"` at scripts/qna-warehouse-query.py:82 |
| `scripts/qna-watchdog.py` | cli | `if __name__ == "__main__"` at scripts/qna-watchdog.py:227 |
| `scripts/qna_autonomous_cycle.py` | cli | `if __name__ == "__main__"` at scripts/qna_autonomous_cycle.py:450 |
| `scripts/qnai.py` | server | `uvicorn.run` at scripts/qnai.py:272 |
| `scripts/quality_gate.py` | cli | `if __name__ == "__main__"` at scripts/quality_gate.py:192 |
| `scripts/r0_baseline.py` | cli | `if __name__ == "__main__"` at scripts/r0_baseline.py:734 |
| `scripts/reachability.py` | cli | `if __name__ == "__main__"` at scripts/reachability.py:378 |
| `scripts/readiness_score.py` | cli | `if __name__ == "__main__"` at scripts/readiness_score.py:631 |
| `scripts/regime_adaptive_execution.py` | cli | `if __name__ == "__main__"` at scripts/regime_adaptive_execution.py:316 |
| `scripts/register_api_key.py` | cli | `if __name__ == "__main__"` at scripts/register_api_key.py:34 |
| `scripts/renew_docs.py` | cli | `if __name__ == "__main__"` at scripts/renew_docs.py:1602 |
| `scripts/riset_delay_sensitivity.py` | cli | `if __name__ == "__main__"` at scripts/riset_delay_sensitivity.py:603 |
| `scripts/risk_param_grid.py` | cli | `if __name__ == "__main__"` at scripts/risk_param_grid.py:145 |
| `scripts/run_walk_forward_evidence.py` | cli | `if __name__ == "__main__"` at scripts/run_walk_forward_evidence.py:266 |
| `scripts/run_wf_validation.py` | cli | `if __name__ == "__main__"` at scripts/run_wf_validation.py:1190 |
| `scripts/security_audit.py` | cli | `if __name__ == "__main__"` at scripts/security_audit.py:253 |
| `scripts/security_scan.py` | cli | `if __name__ == "__main__"` at scripts/security_scan.py:325 |
| `scripts/seed_paper_state.py` | cli | `if __name__ == "__main__"` at scripts/seed_paper_state.py:80 |
| `scripts/self_eval_council.py` | cli | `if __name__ == "__main__"` at scripts/self_eval_council.py:388 |
| `scripts/self_eval_idempotence_check.py` | cli | `if __name__ == "__main__"` at scripts/self_eval_idempotence_check.py:47 |
| `scripts/start_production.py` | cli | `if __name__ == "__main__"` at scripts/start_production.py:44 |
| `scripts/start_system.py` | cli | `if __name__ == "__main__"` at scripts/start_system.py:196 |
| `scripts/strategy_inventory.py` | cli | `if __name__ == '__main__'` at scripts/strategy_inventory.py:179 |
| `scripts/sync_obsidian_vault.py` | cli | `if __name__ == "__main__"` at scripts/sync_obsidian_vault.py:140 |
| `scripts/t15_catalogue_gate.py` | cli | `if __name__ == "__main__"` at scripts/t15_catalogue_gate.py:245 |
| `scripts/token_aware_budget.py` | cli | `if __name__ == "__main__"` at scripts/token_aware_budget.py:355 |
| `scripts/tune_dhaher.py` | cli | `if __name__ == "__main__"` at scripts/tune_dhaher.py:560 |
| `scripts/tune_risk_params.py` | cli | `if __name__ == "__main__"` at scripts/tune_risk_params.py:378 |
| `scripts/update_wiki_reconciliation.py` | cli | `if __name__ == "__main__"` at scripts/update_wiki_reconciliation.py:55 |
| `scripts/verify_archive_manifest.py` | cli | `if __name__ == "__main__"` at scripts/verify_archive_manifest.py:92 |
| `scripts/verify_q_gate.py` | cli | `if __name__ == "__main__"` at scripts/verify_q_gate.py:174 |
| `scripts/verify_truth.py` | cli | `if __name__ == "__main__"` at scripts/verify_truth.py:1204 |
| `scripts/walk_forward_validator.py` | cli | `if __name__ == "__main__"` at scripts/walk_forward_validator.py:165 |
| `scripts/walkforward_runner.py` | cli | `if __name__ == "__main__"` at scripts/walkforward_runner.py:492 |
| `scripts/weekly_alpha_report.py` | cli | `if __name__ == "__main__"` at scripts/weekly_alpha_report.py:205 |
| `scripts/weekly_maintenance.py` | cli | `if __name__ == "__main__"` at scripts/weekly_maintenance.py:226 |
| `scripts/weekly_secret_scan.py` | cli | `if __name__ == "__main__"` at scripts/weekly_secret_scan.py:227 |
| `temp_audit/traverse_qna.py` | cli | `if __name__ == "__main__"` at temp_audit/traverse_qna.py:137 |

### Every dependency

| Dependency | Declared | Used by | Rust | Fit | Note |
| --- | --- | --- | --- | --- | --- |
| `fastapi` (also `starlette`) | yes | 6 | - | none | Web framework: keep the app in Python. |
| `uvicorn` | yes | 2 | axum | none | a server is an application rewrite, not a port |
| `pytest` | no | 1 | - | none | Tooling, not runtime. |
| `yfinance` | yes | 17 | ? | unknown |  |
| `langchain-core` | yes | 16 | ? | unknown |  |
| `metatrader5` | no | 15 | ? | unknown |  |
| `ccxt` | yes | 6 | ? | unknown |  |
| `alpaca` | no | 3 | ? | unknown |  |
| `dotenv` | no | 3 | ? | unknown |  |
| `hidden-regime` | no | 3 | ? | unknown |  |
| `langchain-openai` | yes | 3 | ? | unknown |  |
| `pypfopt` | no | 3 | ? | unknown |  |
| `cot-reports` | no | 2 | ? | unknown |  |
| `financepy` | no | 2 | ? | unknown |  |
| `fredapi` | no | 2 | ? | unknown |  |
| `langchain-anthropic` | yes | 2 | ? | unknown |  |
| `langchain-google-genai` | yes | 2 | ? | unknown |  |
| `prometheus-client` | yes | 2 | ? | unknown |  |
| `pydantic-settings` | yes | 2 | ? | unknown |  |
| `pyqt6` | no | 2 | ? | unknown |  |
| `qlib` | no | 2 | ? | unknown |  |
| `rdagent` | no | 2 | ? | unknown |  |
| `src` | no | 2 | ? | unknown |  |
| `statsmodels` | yes | 2 | ? | unknown |  |
| `torch` | no | 2 | ? | unknown |  |
| `aimm` | no | 1 | ? | unknown |  |
| `akshare` | no | 1 | ? | unknown |  |
| `arch` | no | 1 | ? | unknown |  |
| `base58` | no | 1 | ? | unknown |  |
| `build-oos-evidence-v2` | no | 1 | ? | unknown |  |
| `chromadb` | no | 1 | ? | unknown |  |
| `docx` | no | 1 | ? | unknown |  |
| `econml` | no | 1 | ? | unknown |  |
| `ffn` | no | 1 | ? | unknown |  |
| `gs-quant` | no | 1 | ? | unknown |  |
| `hmmlearn` | yes | 1 | ? | unknown |  |
| `ib-insync` | no | 1 | ? | unknown |  |
| `joblib` | no | 1 | ? | unknown |  |
| `langgraph` | yes | 1 | ? | unknown |  |
| `lse` | no | 1 | ? | unknown |  |
| `mnemonic` | no | 1 | ? | unknown |  |
| `model` | no | 1 | ? | unknown |  |
| `mtf-framework` | no | 1 | ? | unknown |  |
| `multi-pair-scanner` | no | 1 | ? | unknown |  |
| `nautilus-trader` | no | 1 | ? | unknown |  |
| `openbb` | no | 1 | ? | unknown |  |
| `openpyxl` | yes | 1 | ? | unknown |  |
| `opentelemetry` | no | 1 | ? | unknown |  |
| `plotly` | no | 1 | ? | unknown |  |
| `polygon` | no | 1 | ? | unknown |  |
| `ptc-cli` | no | 1 | ? | unknown |  |
| `pyql` | no | 1 | ? | unknown |  |
| `pystray` | no | 1 | ? | unknown |  |
| `readiness-score` | no | 1 | ? | unknown |  |
| `reportlab` | yes | 1 | ? | unknown |  |
| `risk-module` | no | 1 | ? | unknown |  |
| `solders` | no | 1 | ? | unknown |  |
| `stockstats` | no | 1 | ? | unknown |  |
| `tradingagents` | no | 1 | ? | unknown |  |
| `vollib` | no | 1 | ? | unknown |  |
| `alembic` | yes | 0 | ? | unknown |  |
| `anthropic` | yes | 0 | ? | unknown |  |
| `langchain` | yes | 0 | ? | unknown |  |
| `openai` | yes | 0 | ? | unknown |  |
| `python-docx` | yes | 0 | ? | unknown |  |
| `python-socketio` | yes | 0 | ? | unknown |  |
| `numpy` | yes | 50 | ndarray | partial | Broadcasting and dtype rules differ; check numerics. |
| `pandas` | yes | 49 | polars | partial | Different API; port by behavior, not by call. |
| `pydantic` | yes | 24 | serde, garde | partial | Validation errors will differ. |
| `scipy` | yes | 13 | ndarray, statrs | partial |  |
| `scikit-learn` (also `sklearn`, `xgboost`) | yes | 7 | linfa | partial | estimators have to be retrained or the model loaded |
| `yaml` | no | 6 | serde_yaml_ng, saphyr | partial | Round-tripping comments is not covered. |
| `cryptography` | yes | 4 | ring, RustCrypto crates | partial |  |
| `sqlalchemy` | yes | 4 | sqlx | partial | ORM layers port by hand. |
| `matplotlib` | no | 2 | plotters | partial |  |
| `pil` | no | 1 | image | partial |  |
| `aiohttp` (also `httpx`, `requests`) | yes | 15 | reqwest | good |  |
| `structlog` | yes | 2 | tracing | good |  |
| `redis` | yes | 1 | redis | good |  |
| `rich` | yes | 1 | owo-colors, anstream | good |  |
| `websockets` | yes | 1 | tokio-tungstenite | good |  |
| `click` | yes | 0 | clap | good |  |

### Pieces, in port order

- wave 0: `config/` (77 lines)
- wave 0: `fedwatch/` (44 lines)
- wave 0: `gui/` (397 lines)
- wave 0: `plan/` (245 lines)
- wave 0: `plan/reports/QNA_FILE_AUDIT_2026-12-07/` (1083 lines)
- wave 0: `plan/reports/q_gates/migrations/` (748 lines)
- wave 0: `qna_tray.py` (119 lines)
- wave 0: `quant_nanggroe/agents/personas/` (342 lines)
- wave 0: `quant_nanggroe/backtest/` (1204 lines)
- wave 0: `quant_nanggroe/bridge/` (1 line)
- wave 0: `quant_nanggroe/core/` (391 lines)
- wave 0: `quant_nanggroe/core/advisory/` (236 lines)
- wave 0: `quant_nanggroe/core/config/` (118 lines)
- wave 0: `quant_nanggroe/core/regime/` (125 lines)
- wave 0: `quant_nanggroe/daemons/` (0 lines)
- wave 0: `quant_nanggroe/data/models/` (79 lines)
- wave 0: `quant_nanggroe/database/` (1115 lines)
- wave 0: `quant_nanggroe/database/alembic/versions/` (182 lines)
- wave 0: `quant_nanggroe/engine/analysis/` (485 lines)
- wave 0: `quant_nanggroe/engine/api/ws/` (144 lines)
- wave 0: `quant_nanggroe/engine/backtest/loaders/` (555 lines)
- wave 0: `quant_nanggroe/engine/backtest/optimizers/` (336 lines)
- wave 0: `quant_nanggroe/engine/cot/` (800 lines)
- wave 0: `quant_nanggroe/engine/data/processors/` (564 lines)
- wave 0: `quant_nanggroe/engine/factors/` (12311 lines)
- wave 0: `quant_nanggroe/engine/integration/` (1 line)
- wave 0: `quant_nanggroe/engine/intermarket/` (465 lines)
- wave 0: `quant_nanggroe/engine/kelly/` (478 lines)
- wave 0: `quant_nanggroe/engine/macro/` (1266 lines)
- wave 0: `quant_nanggroe/engine/ml/` (524 lines)
- wave 0: `quant_nanggroe/engine/mlanalytics/` (1117 lines)
- wave 0: `quant_nanggroe/engine/options/` (1035 lines)
- wave 0: `quant_nanggroe/engine/pattern_recorder/` (1 line)
- wave 0: `quant_nanggroe/engine/portfolio/` (964 lines)
- wave 0: `quant_nanggroe/engine/pricing/` (258 lines)
- wave 0: `quant_nanggroe/engine/pricing/curves/` (262 lines)
- wave 0: `quant_nanggroe/engine/regime/` (754 lines)
- wave 0: `quant_nanggroe/engine/risk/optim/` (66 lines)
- wave 0: `quant_nanggroe/engine/risk/quantlib/` (456 lines)
- wave 0: `quant_nanggroe/engine/rl/` (482 lines)
- wave 0: `quant_nanggroe/engine/scanner/` (135 lines)
- wave 0: `quant_nanggroe/engine/screener/` (1016 lines)
- wave 0: `quant_nanggroe/engine/shadow/` (1097 lines)
- wave 0: `quant_nanggroe/engine/smc/` (273 lines)
- wave 0: `quant_nanggroe/engine/state/` (184 lines)
- wave 0: `quant_nanggroe/engine/stress_testing/` (618 lines)
- wave 0: `quant_nanggroe/engine/visualization/` (197 lines)
- wave 0: `quant_nanggroe/engine/volmodels/` (198 lines)
- wave 0: `quant_nanggroe/llm/` (265 lines)
- wave 0: `quant_nanggroe/mcp/` (1156 lines)
- wave 0: `quant_nanggroe/memory/` (2873 lines)
- wave 0: `quant_nanggroe/research/` (775 lines)
- wave 0: `quant_nanggroe/risk/` (163 lines)
- wave 0: `quant_nanggroe/skills/` (176 lines)
- wave 0: `quant_nanggroe/types/` (722 lines)
- wave 0: `scratchpad/` (623 lines)
- wave 0: `temp_audit/` (110 lines)
- wave 1: `gui/screens/` (565 lines)
- wave 1: `quant_nanggroe/config/` (305 lines)
- wave 1: `quant_nanggroe/data/providers/` (5030 lines)
- wave 1: `quant_nanggroe/db/` (86 lines)
- wave 1: `quant_nanggroe/engine/data/` (1216 lines)
- wave 1: `quant_nanggroe/engine/orchestrator/` (305 lines)
- wave 1: `quant_nanggroe/observability/` (555 lines)
- wave 2: `quant_nanggroe/database/alembic/` (112 lines)
- wave 2: `quant_nanggroe/engine/fundamental/` (131 lines)
- wave 2: `quant_nanggroe/providers/` (637 lines)
- wave 3: `quant_nanggroe/core/scoring/` (1210 lines)
- wave 4: `quant_nanggroe/`, `quant_nanggroe/accounts/`, `quant_nanggroe/agents/`, `quant_nanggroe/agents/bridges/`, `quant_nanggroe/agents/council/`, `quant_nanggroe/agents/debate/`, `quant_nanggroe/api/`, `quant_nanggroe/api/routes/`, `quant_nanggroe/channels/`, `quant_nanggroe/connectors/`, `quant_nanggroe/data/`, `quant_nanggroe/engine/`, `quant_nanggroe/engine/agentic/`, `quant_nanggroe/engine/agentic/committee/`, `quant_nanggroe/engine/analytics/`, `quant_nanggroe/engine/api/`, `quant_nanggroe/engine/backtest/`, `quant_nanggroe/engine/backtest/engines/`, `quant_nanggroe/engine/causal/`, `quant_nanggroe/engine/colony/`, `quant_nanggroe/engine/core/`, `quant_nanggroe/engine/evolution/`, `quant_nanggroe/engine/execution/`, `quant_nanggroe/engine/execution/brokers/`, `quant_nanggroe/engine/execution/guards/`, `quant_nanggroe/engine/guardian/`, `quant_nanggroe/engine/live/`, `quant_nanggroe/engine/monitoring/`, `quant_nanggroe/engine/nvidia_nim/`, `quant_nanggroe/engine/risk/`, `quant_nanggroe/engine/strategies/`, `quant_nanggroe/engine/strategies/ml/`, `quant_nanggroe/engine/strategies/quantmuse/`, `quant_nanggroe/engine/strategy/`, `quant_nanggroe/engine/strategy/strategies/`, `quant_nanggroe/exchange/`, `quant_nanggroe/exchange/clients/`, `quant_nanggroe/exchange/solana/`, `quant_nanggroe/hedge_fund/signals/`, `quant_nanggroe/hedge_fund/tools/`, `quant_nanggroe/hedge_fund/utils/`, `quant_nanggroe/security/`, `quant_nanggroe/strategies/`, `quant_nanggroe/utils/`, tangled: one piece (131170 lines)
- wave 4: `quant_nanggroe/core/news/` (72 lines)
- wave 5: `qna_journal_analysis.py` (79 lines)
- wave 5: `quant_nanggroe/agents/execution/` (537 lines)
- wave 5: `quant_nanggroe/agents/risk/` (807 lines)
- wave 5: `quant_nanggroe/agents/trader/` (468 lines)
- wave 5: `quant_nanggroe/engine/grid_executor_pkg/` (12 lines)
- wave 5: `quant_nanggroe/engine/models/` (713 lines)
- wave 5: `quant_nanggroe/engine/online/` (67 lines)
- wave 5: `quant_nanggroe/engine/risk/causal_engine_pkg/` (20 lines)
- wave 5: `quant_nanggroe/engine/risk/orderflow_monitor_pkg/` (8 lines)
- wave 5: `quant_nanggroe/engine/risk/profile_mapper_pkg/` (22 lines)
- wave 5: `quant_nanggroe/engine/risk/quick_veto_pkg/` (7 lines)
- wave 5: `quant_nanggroe/engine/risk/vix_gate_pkg/` (7 lines)
- wave 5: `quant_nanggroe/engine/strategies/archive/` (3580 lines)
- wave 5: `quant_nanggroe/hedge_fund/execution/` (198 lines)
- wave 5: `quant_nanggroe/hedge_fund/risk/` (131 lines)
- wave 5: `scripts/` (37895 lines)
- wave 6: `quant_nanggroe/agents/tools/` (6111 lines)
- wave 6: `quant_nanggroe/hedge_fund/portfolio/` (1011 lines)
- wave 7: `quant_nanggroe/agents/crypto/` (310 lines)
- wave 7: `quant_nanggroe/agents/forex/` (329 lines)
- wave 7: `quant_nanggroe/agents/macro/` (449 lines)
- wave 7: `quant_nanggroe/agents/portfolio/` (367 lines)
- wave 7: `quant_nanggroe/agents/researcher/` (562 lines)
- wave 7: `quant_nanggroe/agents/strategist/` (392 lines)
- wave 7: `quant_nanggroe/hedge_fund/` (682 lines)
- wave 8: `qna.py` (1726 lines)

### Decisions for the user

**D1** (shape): The app is a server, entered through qna (qna:main), fedwatch/fedwatch_simple.py, gui/main.py, plan/plan_lint.py, plan/reports/QNA_FILE_AUDIT_2026-12-07/build_inventory.py, plan/reports/q_gates/migrations/add_q_tasks_2026-11-25.py, plan/reports/q_gates/migrations/migrate_plan_2026-11-25.py, plan/reports/q_gates/migrations/readd_q_tasks_2026-11-29.py, qna.py, qna_tray.py, quant_nanggroe/agents/coder.py, quant_nanggroe/api/app.py, quant_nanggroe/engine/agentic/loop_base.py, quant_nanggroe/engine/browser_tester.py, quant_nanggroe/engine/edge_automation.py, quant_nanggroe/engine/options/black_scholes.py, quant_nanggroe/engine/options/implied_vol.py, quant_nanggroe/engine/options/ssvi.py, quant_nanggroe/engine/qa_server.py, quant_nanggroe/engine/qna_autonomous_loop.py, quant_nanggroe/engine/qna_final_integration.py, quant_nanggroe/engine/strategy_audit_runner.py, quant_nanggroe/engine/uacc_automation.py, quant_nanggroe/research/experiment_contract.py, scripts/AUTO_RELEASE_SYSTEM.py, scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py, scripts/alpha_destruction.py, scripts/anomaly_reporter.py, scripts/audit_all_strategies.py, scripts/audit_forex_data.py, scripts/audit_journal_reconciliation.py, scripts/audit_ohlcv_authenticity.py, scripts/audit_pipeline_visibility.py, scripts/auto_rotate.py, scripts/auto_tune.py, scripts/autonomous_cron.py, scripts/backfill_journal.py, scripts/backtest_all.py, scripts/backtest_animus.py, scripts/backtest_baseline.py, scripts/backtest_dhaher_sltp.py, scripts/backtest_gate_all.py, scripts/backtest_gate_war.py, scripts/backtest_strategies.py, scripts/bench_rust_risk.py, scripts/bh-cli.py, scripts/bootstrap_lifecycle.py, scripts/broker_diagnostic.py, scripts/build_file_index.py, scripts/build_oos_evidence_v2.py, scripts/build_rust_risk.py, scripts/build_static.py, scripts/calibrate_slippage.py, scripts/campaign_strategies.py, scripts/check_exchange_ready.py, scripts/check_graph_report.py, scripts/check_imports.py, scripts/check_lifecycle.py, scripts/ci_compliance_gate.py, scripts/classify_fx_strategies.py, scripts/cot_weekly_review.py, scripts/council_baseline_scan.py, scripts/council_expectancy_scan.py, scripts/dashboard_server.py, scripts/data_authenticity_gate.py, scripts/deploy.py, scripts/disaster_recovery_drill.py, scripts/docs_drift_audit.py, scripts/factor_regression.py, scripts/fetch_backtest_data.py, scripts/fetch_forex_ohlcv.py, scripts/fetch_real_ohlcv.py, scripts/find_mt5_import_side_effect.py, scripts/find_orphans.py, scripts/fuzz_trading_permission.py, scripts/generate_openapi.py, scripts/generate_state_snapshot.py, scripts/generate_strategies.py, scripts/graph_filter.py, scripts/graph_gate.py, scripts/graphify.py, scripts/graphify_scan.py, scripts/health_check.py, scripts/ingest_panel.py, scripts/install_graph_filter_hooks.py, scripts/kill_negative_strategies.py, scripts/kill_switch_drill.py, scripts/launch_full.py, scripts/live_account_readonly_probe.py, scripts/log_coverage.py, scripts/map_wiring.py, scripts/measure_oos_evidence.py, scripts/measure_oos_evidence_by_magic.py, scripts/measure_oos_evidence_momentum.py, scripts/migrate_strategies.py, scripts/migrate_unresolved_null.py, scripts/momentum_magic_verify.py, scripts/momentum_sweep.py, scripts/monthly_council.py, scripts/oos_decay_tracker.py, scripts/opt_dhaher_grid.py, scripts/optimize_params.py, scripts/order_send_gate.py, scripts/paper_completion_gate.py, scripts/paper_trade_hedge_fund.py, scripts/paper_trade_new_quant.py, scripts/paper_trade_prob_dist.py, scripts/paper_trade_run.py, scripts/paper_trade_run_all.py, scripts/paper_trade_run_all_canonical.py, scripts/paper_trade_run_all_temp.py, scripts/path_portability_gate.py, scripts/permission_evidence_gate.py, scripts/phantom_gate.py, scripts/phase5_fangbot_grid.py, scripts/phase5_risk_optimizer.py, scripts/port_vibe_factors.py, scripts/promote_strategy.py, scripts/purge_archive_wf.py, scripts/qa_live_monitor.py, scripts/qna-architect.py, scripts/qna-cli.py, scripts/qna-export.py, scripts/qna-toggle.py, scripts/qna-warehouse-query.py, scripts/qna-watchdog.py, scripts/qna_autonomous_cycle.py, scripts/qnai.py, scripts/quality_gate.py, scripts/r0_baseline.py, scripts/reachability.py, scripts/readiness_score.py, scripts/regime_adaptive_execution.py, scripts/register_api_key.py, scripts/renew_docs.py, scripts/riset_delay_sensitivity.py, scripts/risk_param_grid.py, scripts/run_walk_forward_evidence.py, scripts/run_wf_validation.py, scripts/security_audit.py, scripts/security_scan.py, scripts/seed_paper_state.py, scripts/self_eval_council.py, scripts/self_eval_idempotence_check.py, scripts/start_production.py, scripts/start_system.py, scripts/strategy_inventory.py, scripts/sync_obsidian_vault.py, scripts/t15_catalogue_gate.py, scripts/token_aware_budget.py, scripts/tune_dhaher.py, scripts/tune_risk_params.py, scripts/update_wiki_reconciliation.py, scripts/verify_archive_manifest.py, scripts/verify_q_gate.py, scripts/verify_truth.py, scripts/walk_forward_validator.py, scripts/walkforward_runner.py, scripts/weekly_alpha_report.py, scripts/weekly_maintenance.py, scripts/weekly_secret_scan.py, temp_audit/traverse_qna.py. Port every entry point, in that shape?

> Yes: an axum front door (`app front-door`) takes the server over first

**D2** (blocked gui/): gui/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D3** (blocked qna.py): qna.py is blocked: `uvicorn` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D4** (blocked quant_nanggroe/): quant_nanggroe/ is blocked: `fastapi` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D5** (blocked quant_nanggroe/agents/): quant_nanggroe/agents/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D6** (blocked quant_nanggroe/api/): quant_nanggroe/api/ is blocked: `fastapi` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D7** (blocked quant_nanggroe/api/routes/): quant_nanggroe/api/routes/ is blocked: `fastapi` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D8** (blocked quant_nanggroe/core/): quant_nanggroe/core/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D9** (blocked quant_nanggroe/data/providers/): quant_nanggroe/data/providers/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D10** (blocked quant_nanggroe/database/): quant_nanggroe/database/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D11** (blocked quant_nanggroe/engine/): quant_nanggroe/engine/ is blocked: `pytest` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D12** (blocked quant_nanggroe/engine/agentic/): quant_nanggroe/engine/agentic/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D13** (blocked quant_nanggroe/engine/api/): quant_nanggroe/engine/api/ is blocked: `fastapi` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D14** (blocked quant_nanggroe/engine/api/ws/): quant_nanggroe/engine/api/ws/ is blocked: `fastapi` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D15** (blocked quant_nanggroe/engine/colony/): quant_nanggroe/engine/colony/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D16** (blocked quant_nanggroe/engine/execution/brokers/): quant_nanggroe/engine/execution/brokers/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D17** (blocked quant_nanggroe/engine/execution/guards/): quant_nanggroe/engine/execution/guards/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D18** (blocked quant_nanggroe/engine/factors/): quant_nanggroe/engine/factors/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D19** (blocked quant_nanggroe/engine/portfolio/): quant_nanggroe/engine/portfolio/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D20** (blocked quant_nanggroe/engine/pricing/): quant_nanggroe/engine/pricing/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D21** (blocked quant_nanggroe/engine/strategies/): quant_nanggroe/engine/strategies/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D22** (blocked quant_nanggroe/engine/strategies/archive/): quant_nanggroe/engine/strategies/archive/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D23** (blocked quant_nanggroe/engine/strategy/): quant_nanggroe/engine/strategy/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D24** (blocked quant_nanggroe/exchange/): quant_nanggroe/exchange/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D25** (blocked quant_nanggroe/exchange/clients/): quant_nanggroe/exchange/clients/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D26** (blocked quant_nanggroe/hedge_fund/signals/): quant_nanggroe/hedge_fund/signals/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D27** (blocked quant_nanggroe/providers/): quant_nanggroe/providers/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D28** (blocked quant_nanggroe/security/): quant_nanggroe/security/ is blocked: `fastapi` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D29** (blocked quant_nanggroe/strategies/): quant_nanggroe/strategies/ is blocked: Uses dynamic code (eval, code built at runtime or computed imports). Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D30** (blocked scripts/): scripts/ is blocked: `uvicorn` has no Rust equivalent. Rework that part in Rust, or keep the unit outside?

> Research the blocker first; then port it with the piece that uses it

**D31** (dependency fastapi): No crate does what fastapi does (used by 6 units; Web framework: keep the app in Python). Reimplement what the app uses, or drop the feature?

> Reimplement only the part the app uses, proved by its recorded cases

**D32** (dependency uvicorn): No crate does what uvicorn does (used by 2 units; a server is an application rewrite, not a port). Reimplement what the app uses, or drop the feature?

> Reimplement only the part the app uses, proved by its recorded cases

**D33** (dependency pytest): No crate does what pytest does (used by 1 unit; Tooling, not runtime). Reimplement what the app uses, or drop the feature?

> Reimplement only the part the app uses, proved by its recorded cases

**D34** (dependency yfinance): Which crate replaces yfinance (used by 17 units)?

> Research it against primary sources into rust/research/yfinance.md before porting what uses it

**D35** (dependency langchain-core): Which crate replaces langchain-core (used by 16 units)?

> Research it against primary sources into rust/research/langchain-core.md before porting what uses it

**D36** (dependency metatrader5): Which crate replaces metatrader5 (used by 15 units)?

> Research it against primary sources into rust/research/metatrader5.md before porting what uses it

**D37** (dependency ccxt): Which crate replaces ccxt (used by 6 units)?

> Research it against primary sources into rust/research/ccxt.md before porting what uses it

**D38** (dependency alpaca): Which crate replaces alpaca (used by 3 units)?

> Research it against primary sources into rust/research/alpaca.md before porting what uses it

**D39** (dependency dotenv): Which crate replaces dotenv (used by 3 units)?

> Research it against primary sources into rust/research/dotenv.md before porting what uses it

**D40** (dependency hidden-regime): Which crate replaces hidden-regime (used by 3 units)?

> Research it against primary sources into rust/research/hidden-regime.md before porting what uses it

**D41** (dependency langchain-openai): Which crate replaces langchain-openai (used by 3 units)?

> Research it against primary sources into rust/research/langchain-openai.md before porting what uses it

**D42** (dependency pypfopt): Which crate replaces pypfopt (used by 3 units)?

> Research it against primary sources into rust/research/pypfopt.md before porting what uses it

**D43** (dependency cot-reports): Which crate replaces cot-reports (used by 2 units)?

> Research it against primary sources into rust/research/cot-reports.md before porting what uses it

**D44** (dependency financepy): Which crate replaces financepy (used by 2 units)?

> Research it against primary sources into rust/research/financepy.md before porting what uses it

**D45** (dependency fredapi): Which crate replaces fredapi (used by 2 units)?

> Research it against primary sources into rust/research/fredapi.md before porting what uses it

**D46** (dependency langchain-anthropic): Which crate replaces langchain-anthropic (used by 2 units)?

> Research it against primary sources into rust/research/langchain-anthropic.md before porting what uses it

**D47** (dependency langchain-google-genai): Which crate replaces langchain-google-genai (used by 2 units)?

> Research it against primary sources into rust/research/langchain-google-genai.md before porting what uses it

**D48** (dependency prometheus-client): Which crate replaces prometheus-client (used by 2 units)?

> Research it against primary sources into rust/research/prometheus-client.md before porting what uses it

**D49** (dependency pydantic-settings): Which crate replaces pydantic-settings (used by 2 units)?

> Research it against primary sources into rust/research/pydantic-settings.md before porting what uses it

**D50** (dependency pyqt6): Which crate replaces pyqt6 (used by 2 units)?

> Research it against primary sources into rust/research/pyqt6.md before porting what uses it

**D51** (dependency qlib): Which crate replaces qlib (used by 2 units)?

> Research it against primary sources into rust/research/qlib.md before porting what uses it

**D52** (dependency rdagent): Which crate replaces rdagent (used by 2 units)?

> Research it against primary sources into rust/research/rdagent.md before porting what uses it

**D53** (dependency src): Which crate replaces src (used by 2 units)?

> Research it against primary sources into rust/research/src.md before porting what uses it

**D54** (dependency statsmodels): Which crate replaces statsmodels (used by 2 units)?

> Research it against primary sources into rust/research/statsmodels.md before porting what uses it

**D55** (dependency torch): Which crate replaces torch (used by 2 units)?

> Research it against primary sources into rust/research/torch.md before porting what uses it

**D56** (dependency aimm): Which crate replaces aimm (used by 1 unit)?

> Research it against primary sources into rust/research/aimm.md before porting what uses it

**D57** (dependency akshare): Which crate replaces akshare (used by 1 unit)?

> Research it against primary sources into rust/research/akshare.md before porting what uses it

**D58** (dependency arch): Which crate replaces arch (used by 1 unit)?

> Research it against primary sources into rust/research/arch.md before porting what uses it

**D59** (dependency base58): Which crate replaces base58 (used by 1 unit)?

> Research it against primary sources into rust/research/base58.md before porting what uses it

**D60** (dependency build-oos-evidence-v2): Which crate replaces build-oos-evidence-v2 (used by 1 unit)?

> Research it against primary sources into rust/research/build-oos-evidence-v2.md before porting what uses it

**D61** (dependency chromadb): Which crate replaces chromadb (used by 1 unit)?

> Research it against primary sources into rust/research/chromadb.md before porting what uses it

**D62** (dependency docx): Which crate replaces docx (used by 1 unit)?

> Research it against primary sources into rust/research/docx.md before porting what uses it

**D63** (dependency econml): Which crate replaces econml (used by 1 unit)?

> Research it against primary sources into rust/research/econml.md before porting what uses it

**D64** (dependency ffn): Which crate replaces ffn (used by 1 unit)?

> Research it against primary sources into rust/research/ffn.md before porting what uses it

**D65** (dependency gs-quant): Which crate replaces gs-quant (used by 1 unit)?

> Research it against primary sources into rust/research/gs-quant.md before porting what uses it

**D66** (dependency hmmlearn): Which crate replaces hmmlearn (used by 1 unit)?

> Research it against primary sources into rust/research/hmmlearn.md before porting what uses it

**D67** (dependency ib-insync): Which crate replaces ib-insync (used by 1 unit)?

> Research it against primary sources into rust/research/ib-insync.md before porting what uses it

**D68** (dependency joblib): Which crate replaces joblib (used by 1 unit)?

> Research it against primary sources into rust/research/joblib.md before porting what uses it

**D69** (dependency langgraph): Which crate replaces langgraph (used by 1 unit)?

> Research it against primary sources into rust/research/langgraph.md before porting what uses it

**D70** (dependency lse): Which crate replaces lse (used by 1 unit)?

> Research it against primary sources into rust/research/lse.md before porting what uses it

**D71** (dependency mnemonic): Which crate replaces mnemonic (used by 1 unit)?

> Research it against primary sources into rust/research/mnemonic.md before porting what uses it

**D72** (dependency model): Which crate replaces model (used by 1 unit)?

> Research it against primary sources into rust/research/model.md before porting what uses it

**D73** (dependency mtf-framework): Which crate replaces mtf-framework (used by 1 unit)?

> Research it against primary sources into rust/research/mtf-framework.md before porting what uses it

**D74** (dependency multi-pair-scanner): Which crate replaces multi-pair-scanner (used by 1 unit)?

> Research it against primary sources into rust/research/multi-pair-scanner.md before porting what uses it

**D75** (dependency nautilus-trader): Which crate replaces nautilus-trader (used by 1 unit)?

> Research it against primary sources into rust/research/nautilus-trader.md before porting what uses it

**D76** (dependency openbb): Which crate replaces openbb (used by 1 unit)?

> Research it against primary sources into rust/research/openbb.md before porting what uses it

**D77** (dependency openpyxl): Which crate replaces openpyxl (used by 1 unit)?

> Research it against primary sources into rust/research/openpyxl.md before porting what uses it

**D78** (dependency opentelemetry): Which crate replaces opentelemetry (used by 1 unit)?

> Research it against primary sources into rust/research/opentelemetry.md before porting what uses it

**D79** (dependency plotly): Which crate replaces plotly (used by 1 unit)?

> Research it against primary sources into rust/research/plotly.md before porting what uses it

**D80** (dependency polygon): Which crate replaces polygon (used by 1 unit)?

> Research it against primary sources into rust/research/polygon.md before porting what uses it

**D81** (dependency ptc-cli): Which crate replaces ptc-cli (used by 1 unit)?

> Research it against primary sources into rust/research/ptc-cli.md before porting what uses it

**D82** (dependency pyql): Which crate replaces pyql (used by 1 unit)?

> Research it against primary sources into rust/research/pyql.md before porting what uses it

**D83** (dependency pystray): Which crate replaces pystray (used by 1 unit)?

> Research it against primary sources into rust/research/pystray.md before porting what uses it

**D84** (dependency readiness-score): Which crate replaces readiness-score (used by 1 unit)?

> Research it against primary sources into rust/research/readiness-score.md before porting what uses it

**D85** (dependency reportlab): Which crate replaces reportlab (used by 1 unit)?

> Research it against primary sources into rust/research/reportlab.md before porting what uses it

**D86** (dependency risk-module): Which crate replaces risk-module (used by 1 unit)?

> Research it against primary sources into rust/research/risk-module.md before porting what uses it

**D87** (dependency solders): Which crate replaces solders (used by 1 unit)?

> Research it against primary sources into rust/research/solders.md before porting what uses it

**D88** (dependency stockstats): Which crate replaces stockstats (used by 1 unit)?

> Research it against primary sources into rust/research/stockstats.md before porting what uses it

**D89** (dependency tradingagents): Which crate replaces tradingagents (used by 1 unit)?

> Research it against primary sources into rust/research/tradingagents.md before porting what uses it

**D90** (dependency vollib): Which crate replaces vollib (used by 1 unit)?

> Research it against primary sources into rust/research/vollib.md before porting what uses it

**D91** (dependency alembic): Which crate replaces alembic (declared, no unit imports it)?

> Research it against primary sources into rust/research/alembic.md before porting what uses it

**D92** (dependency anthropic): Which crate replaces anthropic (declared, no unit imports it)?

> Research it against primary sources into rust/research/anthropic.md before porting what uses it

**D93** (dependency langchain): Which crate replaces langchain (declared, no unit imports it)?

> Research it against primary sources into rust/research/langchain.md before porting what uses it

**D94** (dependency openai): Which crate replaces openai (declared, no unit imports it)?

> Research it against primary sources into rust/research/openai.md before porting what uses it

**D95** (dependency python-docx): Which crate replaces python-docx (declared, no unit imports it)?

> Research it against primary sources into rust/research/python-docx.md before porting what uses it

**D96** (dependency python-socketio): Which crate replaces python-socketio (declared, no unit imports it)?

> Research it against primary sources into rust/research/python-socketio.md before porting what uses it

**D97** (dependency numpy): numpy maps to ndarray only in part (used by 50 units; Broadcasting and dtype rules differ; check numerics). Use it?

> Use ndarray, and record cases for the behavior it does not cover

**D98** (dependency pandas): pandas maps to polars only in part (used by 49 units; Different API; port by behavior, not by call). Use it?

> Use polars, and record cases for the behavior it does not cover

**D99** (dependency pydantic): pydantic maps to serde, garde only in part (used by 24 units; Validation errors will differ). Use it?

> Use serde, garde, and record cases for the behavior it does not cover

**D100** (dependency scipy): scipy maps to ndarray, statrs only in part (used by 13 units). Use it?

> Use ndarray, statrs, and record cases for the behavior it does not cover

**D101** (dependency scikit-learn): scikit-learn maps to linfa only in part (used by 7 units; estimators have to be retrained or the model loaded). Use it?

> Use linfa, and record cases for the behavior it does not cover

**D102** (dependency yaml): yaml maps to serde_yaml_ng, saphyr only in part (used by 6 units; Round-tripping comments is not covered). Use it?

> Use serde_yaml_ng, saphyr, and record cases for the behavior it does not cover

**D103** (dependency cryptography): cryptography maps to ring, RustCrypto crates only in part (used by 4 units). Use it?

> Use ring, RustCrypto crates, and record cases for the behavior it does not cover

**D104** (dependency sqlalchemy): sqlalchemy maps to sqlx only in part (used by 4 units; ORM layers port by hand). Use it?

> Use sqlx, and record cases for the behavior it does not cover

**D105** (dependency matplotlib): matplotlib maps to plotters only in part (used by 2 units). Use it?

> Use plotters, and record cases for the behavior it does not cover

**D106** (dependency pil): pil maps to image only in part (used by 1 unit). Use it?

> Use image, and record cases for the behavior it does not cover

**D107** (tangled units): quant_nanggroe/, quant_nanggroe/accounts/, quant_nanggroe/agents/, quant_nanggroe/agents/bridges/, quant_nanggroe/agents/council/, quant_nanggroe/agents/debate/, quant_nanggroe/api/, quant_nanggroe/api/routes/, quant_nanggroe/channels/, quant_nanggroe/connectors/, quant_nanggroe/data/, quant_nanggroe/engine/, quant_nanggroe/engine/agentic/, quant_nanggroe/engine/agentic/committee/, quant_nanggroe/engine/analytics/, quant_nanggroe/engine/api/, quant_nanggroe/engine/backtest/, quant_nanggroe/engine/backtest/engines/, quant_nanggroe/engine/causal/, quant_nanggroe/engine/colony/, quant_nanggroe/engine/core/, quant_nanggroe/engine/evolution/, quant_nanggroe/engine/execution/, quant_nanggroe/engine/execution/brokers/, quant_nanggroe/engine/execution/guards/, quant_nanggroe/engine/guardian/, quant_nanggroe/engine/live/, quant_nanggroe/engine/monitoring/, quant_nanggroe/engine/nvidia_nim/, quant_nanggroe/engine/risk/, quant_nanggroe/engine/strategies/, quant_nanggroe/engine/strategies/ml/, quant_nanggroe/engine/strategies/quantmuse/, quant_nanggroe/engine/strategy/, quant_nanggroe/engine/strategy/strategies/, quant_nanggroe/exchange/, quant_nanggroe/exchange/clients/, quant_nanggroe/exchange/solana/, quant_nanggroe/hedge_fund/signals/, quant_nanggroe/hedge_fund/tools/, quant_nanggroe/hedge_fund/utils/, quant_nanggroe/security/, quant_nanggroe/strategies/, quant_nanggroe/utils/ import each other (131170 lines). Port them as one piece?

> Yes: one piece in wave 4, no glue between its parts

