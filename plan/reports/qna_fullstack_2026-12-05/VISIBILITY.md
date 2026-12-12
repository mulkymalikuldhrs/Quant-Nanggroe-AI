# QNA full-surface visibility audit

Generated: 2026-12-04T20:38:34.989756+00:00
Branch: `reconstruct_rust` HEAD `90a4ebdf`

Every file in the worktree is listed in `files.csv` with its git status, syntax-check result, execution status, pipeline membership and orphan code. Only toolchain/build output is excluded, and the excluded totals are printed below so the omission is explicit rather than silent.

## Coverage

| Dimension | Count |
|---|---|
| Files inventoried | 6278 |
| Tracked / untracked / ignored | 2762 / 65 / 3451 |
| OpenAPI operations | 218 |
| GET/HEAD probes | 142 |
| API log categories | 173 |
| Logged probe responses | 142 |

### File scope

| Scope | Files |
|---|---|
| archive | 80 |
| docs | 913 |
| external | 120 |
| log | 280 |
| runtime | 2930 |
| source | 1316 |
| test | 374 |
| tooling | 265 |

### Excluded toolchain / build directories

| Directory | Files | MiB |
|---|---|---|
| `.git` | 906 | 473.2 |
| `.mypy_cache` | 18 | 133.4 |
| `.pytest_cache` | 5 | 0.3 |
| `.ruff_cache` | 25 | 0.2 |
| `.tmp_hermes_pytest` | 13 | 0.0 |
| `.tmp_pytest` | 0 | 0.0 |
| `.tmp_watchdog_llm` | 0 | 0.0 |
| `.venv` | 46013 | 1232.3 |
| `__pycache__` | 3 | 0.1 |
| `dashboard/.next` | 2832 | 1099.7 |
| `dashboard/node_modules` | 40994 | 553.3 |
| `external/mt5x/adapters/python/worker/__pycache__` | 1 | 0.1 |
| `gui/__pycache__` | 10 | 0.1 |
| `gui/screens/__pycache__` | 16 | 0.1 |
| `node_modules` | 2 | 0.0 |
| `plan/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/__pycache__` | 16 | 0.5 |
| `quant_nanggroe/accounts/__pycache__` | 4 | 0.1 |
| `quant_nanggroe/agents/__pycache__` | 17 | 0.2 |
| `quant_nanggroe/agents/bridges/__pycache__` | 3 | 0.0 |
| `quant_nanggroe/agents/council/__pycache__` | 3 | 0.0 |
| `quant_nanggroe/agents/debate/__pycache__` | 7 | 0.1 |
| `quant_nanggroe/agents/execution/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/agents/personas/__pycache__` | 8 | 0.0 |
| `quant_nanggroe/agents/risk/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/agents/tools/__pycache__` | 14 | 0.3 |
| `quant_nanggroe/agents/trader/__pycache__` | 1 | 0.0 |
| `quant_nanggroe/api/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/api/routes/__pycache__` | 87 | 1.2 |
| `quant_nanggroe/backtest/__pycache__` | 8 | 0.2 |
| `quant_nanggroe/config/__pycache__` | 6 | 0.0 |
| `quant_nanggroe/connectors/__pycache__` | 13 | 0.2 |
| `quant_nanggroe/core/__pycache__` | 6 | 0.0 |
| `quant_nanggroe/core/advisory/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/core/config/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/core/regime/__pycache__` | 3 | 0.0 |
| `quant_nanggroe/core/scoring/__pycache__` | 28 | 0.2 |
| `quant_nanggroe/data/__pycache__` | 18 | 0.3 |
| `quant_nanggroe/data/providers/__pycache__` | 38 | 0.6 |
| `quant_nanggroe/database/__pycache__` | 4 | 0.1 |
| `quant_nanggroe/engine/__pycache__` | 62 | 1.1 |
| `quant_nanggroe/engine/agentic/__pycache__` | 36 | 0.9 |
| `quant_nanggroe/engine/agentic/committee/__pycache__` | 6 | 0.1 |
| `quant_nanggroe/engine/agentic/tests/__pycache__` | 10 | 0.1 |
| `quant_nanggroe/engine/analytics/__pycache__` | 15 | 0.2 |
| `quant_nanggroe/engine/api/__pycache__` | 4 | 0.1 |
| `quant_nanggroe/engine/api/ws/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/backtest/__pycache__` | 45 | 0.9 |
| `quant_nanggroe/engine/backtest/engines/__pycache__` | 16 | 0.2 |
| `quant_nanggroe/engine/backtest/loaders/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/engine/backtest/optimizers/__pycache__` | 10 | 0.0 |
| `quant_nanggroe/engine/causal/__pycache__` | 17 | 0.2 |
| `quant_nanggroe/engine/colony/__pycache__` | 10 | 0.1 |
| `quant_nanggroe/engine/core/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/engine/cot/__pycache__` | 3 | 0.0 |
| `quant_nanggroe/engine/data/__pycache__` | 12 | 0.1 |
| `quant_nanggroe/engine/evolution/__pycache__` | 20 | 0.2 |
| `quant_nanggroe/engine/execution/__pycache__` | 38 | 0.6 |
| `quant_nanggroe/engine/execution/brokers/__pycache__` | 10 | 0.2 |
| `quant_nanggroe/engine/execution/guards/__pycache__` | 10 | 0.0 |
| `quant_nanggroe/engine/factors/__pycache__` | 44 | 1.1 |
| `quant_nanggroe/engine/fundamental/__pycache__` | 6 | 0.0 |
| `quant_nanggroe/engine/guardian/__pycache__` | 10 | 0.1 |
| `quant_nanggroe/engine/kelly/__pycache__` | 20 | 0.1 |
| `quant_nanggroe/engine/live/__pycache__` | 4 | 0.1 |
| `quant_nanggroe/engine/macro/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/engine/mlanalytics/__pycache__` | 10 | 0.1 |
| `quant_nanggroe/engine/models/__pycache__` | 10 | 0.1 |
| `quant_nanggroe/engine/monitoring/__pycache__` | 4 | 0.1 |
| `quant_nanggroe/engine/options/__pycache__` | 8 | 0.1 |
| `quant_nanggroe/engine/pattern_recorder/__pycache__` | 1 | 0.0 |
| `quant_nanggroe/engine/regime/__pycache__` | 16 | 0.1 |
| `quant_nanggroe/engine/risk/__pycache__` | 89 | 1.3 |
| `quant_nanggroe/engine/risk/causal_engine_pkg/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/risk/optim/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/engine/risk/orderflow_monitor_pkg/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/risk/profile_mapper_pkg/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/risk/quantlib/__pycache__` | 10 | 0.0 |
| `quant_nanggroe/engine/risk/quick_veto_pkg/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/risk/tests/__pycache__` | 38 | 0.9 |
| `quant_nanggroe/engine/risk/vix_gate_pkg/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/scanner/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/engine/shadow/__pycache__` | 6 | 0.1 |
| `quant_nanggroe/engine/smc/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/engine/strategies/__pycache__` | 231 | 1.8 |
| `quant_nanggroe/engine/strategies/archive/__pycache__` | 118 | 0.5 |
| `quant_nanggroe/engine/strategies/ml/__pycache__` | 10 | 0.0 |
| `quant_nanggroe/engine/strategies/quantmuse/__pycache__` | 14 | 0.1 |
| `quant_nanggroe/engine/strategies/tests/__pycache__` | 18 | 0.2 |
| `quant_nanggroe/engine/strategy/__pycache__` | 6 | 0.0 |
| `quant_nanggroe/engine/strategy/strategies/__pycache__` | 5 | 0.0 |
| `quant_nanggroe/engine/stress_testing/__pycache__` | 9 | 0.0 |
| `quant_nanggroe/engine/visualization/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/engine/volmodels/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/exchange/__pycache__` | 34 | 1.1 |
| `quant_nanggroe/exchange/clients/__pycache__` | 18 | 0.3 |
| `quant_nanggroe/exchange/solana/__pycache__` | 12 | 0.2 |
| `quant_nanggroe/hedge_fund/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/hedge_fund/execution/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/hedge_fund/portfolio/__pycache__` | 6 | 0.1 |
| `quant_nanggroe/hedge_fund/risk/__pycache__` | 4 | 0.0 |
| `quant_nanggroe/hedge_fund/signals/__pycache__` | 14 | 0.1 |
| `quant_nanggroe/hedge_fund/tools/__pycache__` | 6 | 0.1 |
| `quant_nanggroe/hedge_fund/utils/__pycache__` | 10 | 0.0 |
| `quant_nanggroe/llm/__pycache__` | 3 | 0.0 |
| `quant_nanggroe/memory/__pycache__` | 16 | 0.3 |
| `quant_nanggroe/observability/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/research/__pycache__` | 3 | 0.0 |
| `quant_nanggroe/risk/__pycache__` | 2 | 0.0 |
| `quant_nanggroe/security/__pycache__` | 6 | 0.1 |
| `quant_nanggroe/strategies/__pycache__` | 12 | 0.0 |
| `quant_nanggroe/tests/__pycache__` | 17 | 0.3 |
| `quant_nanggroe/types/__pycache__` | 18 | 0.1 |
| `quant_nanggroe/utils/__pycache__` | 26 | 0.2 |
| `rust/qna-risk-core/target` | 158 | 20.3 |
| `scripts/__pycache__` | 62 | 1.3 |
| `tests/.tmp_windows_ops` | 0 | 0.0 |
| `tests/__pycache__` | 504 | 15.3 |
| `tests/test_engine/__pycache__` | 6 | 0.1 |

### Per-file verdict

| Verdict | Files | Meaning |
|---|---|---|
| ERROR_PARSE | 18 | syntax/format check failed |
| IGNORED | 3451 | git-ignored runtime/state file |
| NOT_IN_PIPELINE | 115 | source not reachable from any runtime path |
| OK | 2005 | inventoried, no defect found by this audit |
| STATIC_ORPHAN | 302 | no first-party importer |
| STATIC_UNREACHABLE | 335 | has importers, no path from an entry point |
| UI_ORPHAN | 1 | dashboard component with no importer |
| UNMOUNTED_ROUTE_FILE | 2 | api route module with no mounted operation |
| UNTRACKED | 49 | present on disk, not in git |

### Execution status (.py and dashboard .ts/.tsx)

| Status | Files |
|---|---|
| PARSE_ERROR | 16 |
| REACHABLE | 400 |
| STANDALONE | 566 |
| UI_ORPHAN | 1 |
| UI_WIRED | 132 |
| UNREACHABLE | 642 |
| n/a | 4521 |

### Pipeline membership

| Membership | Files |
|---|---|
| n/a | 3412 |
| none | 784 |
| runtime | 532 |
| support | 1550 |

### Parse / syntax errors

Checked formats: `.py` (ast), `.json`, `.toml`, `.yaml`/`.yml`. Errors: **18**; skipped (large/unreadable): **5**. TypeScript/JS is covered by the dashboard compiler and test run, not by this audit.

| File | Detail |
|---|---|
| `.github/workflows/cto-watch.yml` | ScannerError: while scanning a simple key
  in "<unicode string>", line 108, column 1:
    Auto-fixed by CTO Watchdog on $( ... 
    ^
could not find expected ':'
  in "<unicode string>", line 109, column 1:
    Risk level: LOW
    ^ |
| `deploy/platform/netlify.toml` | TOMLDecodeError: Cannot overwrite a value (at line 20, column 12) |
| `scratchpad/append_wm.py` | SyntaxError: invalid non-printable character U+FEFF (append_wm.py, line 1) |
| `scratchpad/patch.py` | SyntaxError: invalid non-printable character U+FEFF (patch.py, line 1) |
| `scratchpad/q1.py` | SyntaxError: invalid non-printable character U+FEFF (q1.py, line 1) |
| `scratchpad/wiremap_scan.py` | SyntaxError: invalid non-printable character U+FEFF (wiremap_scan.py, line 1) |
| `scratchpad/wm_extract.py` | SyntaxError: invalid non-printable character U+FEFF (wm_extract.py, line 1) |
| `scratchpad/wm_extract2.py` | SyntaxError: invalid non-printable character U+FEFF (wm_extract2.py, line 1) |
| `scratchpad/wm_extract3.py` | SyntaxError: invalid non-printable character U+FEFF (wm_extract3.py, line 1) |
| `scratchpad/wm_find.py` | SyntaxError: invalid non-printable character U+FEFF (wm_find.py, line 1) |
| `scratchpad/wm_inspect.py` | SyntaxError: invalid non-printable character U+FEFF (wm_inspect.py, line 1) |
| `scratchpad/wm_inspect2.py` | SyntaxError: invalid non-printable character U+FEFF (wm_inspect2.py, line 1) |
| `scratchpad/wm_inspect3.py` | SyntaxError: invalid non-printable character U+FEFF (wm_inspect3.py, line 1) |
| `scratchpad/wm_more.py` | SyntaxError: invalid non-printable character U+FEFF (wm_more.py, line 1) |
| `scratchpad/wm_show2.py` | SyntaxError: invalid non-printable character U+FEFF (wm_show2.py, line 1) |
| `scratchpad/wm_showkeys.py` | SyntaxError: invalid non-printable character U+FEFF (wm_showkeys.py, line 1) |
| `scratchpad/wm_topimp.py` | SyntaxError: invalid non-printable character U+FEFF (wm_topimp.py, line 1) |
| `scratchpad/write_wm.py` | SyntaxError: invalid non-printable character U+FEFF (write_wm.py, line 1) |

### Pipeline stage

| Stage | Files |
|---|---|
| agents | 113 |
| api | 50 |
| backtest | 40 |
| broker_adapter | 45 |
| data | 78 |
| docs | 1314 |
| execution | 29 |
| observability | 27 |
| other | 3569 |
| risk | 68 |
| rust | 4 |
| strategy | 200 |
| test | 298 |
| tooling | 230 |
| ui | 213 |

### File kinds

| Kind | Files |
|---|---|
| backup_20261130_053358 | 1 |
| backup_20261130_053704 | 1 |
| bak | 23 |
| bak-owner-20261201 | 1 |
| bak_phase5 | 1 |
| bat | 3 |
| cjs | 1 |
| conf | 1 |
| css | 5 |
| csv | 33 |
| db | 18 |
| disabled | 1 |
| err | 1 |
| ex5 | 1 |
| example | 2 |
| exe | 1 |
| gz | 3 |
| head | 4 |
| html | 5 |
| ico | 1 |
| ini | 2 |
| js | 4 |
| json | 2723 |
| jsonl | 18 |
| jsx | 12 |
| lck | 1 |
| local | 1 |
| lock | 3 |
| log | 280 |
| mako | 1 |
| md | 961 |
| meta | 1 |
| mjs | 3 |
| mmd | 6 |
| mq5 | 1 |
| nm | 1 |
| no_ext | 26 |
| out | 1 |
| parquet | 1 |
| patch | 2 |
| pid | 1 |
| pine | 1 |
| png | 26 |
| pre-regen | 1 |
| ps1 | 8 |
| py | 1624 |
| qss | 1 |
| rs | 53 |
| sample | 1 |
| sh | 26 |
| sha256 | 1 |
| sig | 1 |
| svg | 6 |
| template | 1 |
| toml | 17 |
| ts | 53 |
| tsbuildinfo | 1 |
| tsx | 139 |
| txt | 118 |
| yaml | 12 |
| yml | 31 |
| zip | 1 |

## Runtime verdict

- Defects: **1**
- Probe responses without a matching API log line: **0**
- Orphan log categories: **1**
- Static orphans/unreachable modules: **656**
- Unmounted API route modules: **2**
- Dashboard pages absent from sidebar: **0**
- Dashboard components with no importer: **1**
- Syntax/format errors: **18**
- Untracked files: **65**

### Defect probes

| Method | Path | Status | ms | Error/Body |
|---|---|---|---|---|
| GET | /config | - | 4089.1 | URLError: <urlopen error [WinError 10061] No connection could be made because the target machine actively refused it> |

### Slow probes (>= 3000 ms): **1**

A correct status does not make a multi-second handler acceptable when it runs on the event loop. These are listed as anomalies even when `OK`.

| Method | Path | Status | ms |
|---|---|---|---|
| GET | `/config` | - | 4089.1 |

### Unlogged probe responses

| Method | Path | Status | Started UTC |
|---|---|---|---|
| - | - | - | - |

### Orphan log categories

| Category | Statuses | Total |
|---|---|---|
| `backend/api/market/price` | {"307": 8, "200": 8} | 16 |

### Static orphan / unreachable modules

| File | Reachability | Stage |
|---|---|---|
| `config/__init__.py` | unreachable | other |
| `conftest.py` | unreachable | other |
| `fedwatch/__init__.py` | unreachable | other |
| `fedwatch/fedwatch_simple.py` | unreachable | other |
| `gui/__init__.py` | unreachable | other |
| `gui/client.py` | unreachable | other |
| `gui/honesty.py` | unreachable | other |
| `gui/main.py` | unreachable | other |
| `gui/screens/__init__.py` | unreachable | other |
| `gui/screens/activity.py` | unreachable | other |
| `gui/screens/base.py` | unreachable | other |
| `gui/screens/intelligence.py` | unreachable | other |
| `gui/screens/operations.py` | unreachable | other |
| `gui/screens/portfolio.py` | unreachable | other |
| `gui/screens/risk.py` | unreachable | other |
| `gui/screens/today.py` | unreachable | other |
| `gui/widgets.py` | unreachable | other |
| `qna_journal_analysis.py` | unreachable | data |
| `qna_tray.py` | unreachable | other |
| `quant_nanggroe/agents/bridges/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/browser.py` | unreachable | agents |
| `quant_nanggroe/agents/coder.py` | unreachable | agents |
| `quant_nanggroe/agents/colony.py` | unreachable | agents |
| `quant_nanggroe/agents/council/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/crypto/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/crypto/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/crypto/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/crypto/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/debate/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/debate/reflection.py` | unreachable | agents |
| `quant_nanggroe/agents/debate_engine.py` | unreachable | agents |
| `quant_nanggroe/agents/execution/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/execution/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/execution/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/execution/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/executor.py` | unreachable | agents |
| `quant_nanggroe/agents/forex/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/forex/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/forex/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/forex/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/gold_trader.py` | unreachable | agents |
| `quant_nanggroe/agents/macro/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/macro/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/macro/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/macro/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/manus.py` | unreachable | agents |
| `quant_nanggroe/agents/marketplace.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/base_investor.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/cathie_wood.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/michael_burry.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/peter_lynch.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/ray_dalio.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/stanley_druckenmiller.py` | unreachable | agents |
| `quant_nanggroe/agents/personas/warren_buffett.py` | unreachable | agents |
| `quant_nanggroe/agents/planner.py` | unreachable | agents |
| `quant_nanggroe/agents/portfolio/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/portfolio/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/portfolio/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/portfolio/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/protocols.py` | unreachable | agents |
| `quant_nanggroe/agents/researcher.py` | unreachable | agents |
| `quant_nanggroe/agents/researcher/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/researcher/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/researcher/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/researcher/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/risk/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/risk/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/risk/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/risk/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/security.py` | unreachable | agents |
| `quant_nanggroe/agents/sentiment_normalizer.py` | unreachable | agents |
| `quant_nanggroe/agents/strategist/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/strategist/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/strategist/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/strategist/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/telegram_bot.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/backtest.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/competition_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/emotional_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/execution.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/flow_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/forecast_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/geopolitical_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/intermarket_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/market_data.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/screener_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/sentiment.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/skill_tool.py` | unreachable | agents |
| `quant_nanggroe/agents/tools/technical.py` | unreachable | agents |
| `quant_nanggroe/agents/trader/__init__.py` | unreachable | agents |
| `quant_nanggroe/agents/trader/agent.py` | unreachable | agents |
| `quant_nanggroe/agents/trader/prompts.py` | unreachable | agents |
| `quant_nanggroe/agents/trader/tools.py` | unreachable | agents |
| `quant_nanggroe/agents/voice.py` | unreachable | agents |
| `quant_nanggroe/api/__init__.py` | unreachable | api |
| `quant_nanggroe/backtest/__init__.py` | unreachable | other |
| `quant_nanggroe/bridge/__init__.py` | unreachable | other |
| `quant_nanggroe/channels/__init__.py` | unreachable | other |
| `quant_nanggroe/connectors/__init__.py` | unreachable | broker_adapter |
| `quant_nanggroe/connectors/binance_public.py` | unreachable | broker_adapter |
| `quant_nanggroe/connectors/coingecko.py` | unreachable | broker_adapter |
| `quant_nanggroe/connectors/data_base.py` | unreachable | broker_adapter |
| `quant_nanggroe/connectors/stooq.py` | unreachable | broker_adapter |
| `quant_nanggroe/connectors/yahoo_finance.py` | unreachable | broker_adapter |
| `quant_nanggroe/core/__init__.py` | unreachable | other |
| `quant_nanggroe/core/config/__init__.py` | unreachable | other |
| `quant_nanggroe/daemons/__init__.py` | unreachable | other |
| `quant_nanggroe/data/__init__.py` | unreachable | data |
| `quant_nanggroe/data/correlation_provider.py` | unreachable | data |
| `quant_nanggroe/data/failover_provider.py` | unreachable | data |
| `quant_nanggroe/data/models/__init__.py` | unreachable | data |
| `quant_nanggroe/data/models/fixed_income.py` | unreachable | data |
| `quant_nanggroe/data/models/metrics.py` | unreachable | data |
| `quant_nanggroe/data/models/options.py` | unreachable | data |
| `quant_nanggroe/data/provider_registry.py` | unreachable | data |
| `quant_nanggroe/data/providers/__init__.py` | unreachable | data |
| `quant_nanggroe/data/providers/alpaca.py` | unreachable | data |
| `quant_nanggroe/data/providers/alpha_vantage.py` | unreachable | data |
| `quant_nanggroe/data/providers/binance.py` | unreachable | data |
| `quant_nanggroe/data/providers/coingecko.py` | unreachable | data |
| `quant_nanggroe/data/providers/coingecko_provider.py` | unreachable | data |
| `quant_nanggroe/data/providers/fred.py` | unreachable | data |
| `quant_nanggroe/data/providers/lse_provider.py` | unreachable | data |
| `quant_nanggroe/data/providers/openbb_mcp.py` | unreachable | data |
| `quant_nanggroe/data/providers/polygon.py` | unreachable | data |
| `quant_nanggroe/data/providers/sec_edgar.py` | unreachable | data |
| `quant_nanggroe/data/providers/twelvedata.py` | unreachable | data |
| `quant_nanggroe/data/survivorship.py` | unreachable | data |
| `quant_nanggroe/data/warehouse.py` | unreachable | data |
| `quant_nanggroe/database/alembic/__init__.py` | unreachable | other |
| `quant_nanggroe/database/alembic/env.py` | unreachable | other |
| `quant_nanggroe/database/alembic/versions/001_initial_schema.py` | unreachable | other |
| `quant_nanggroe/database/alembic/versions/__init__.py` | unreachable | other |
| `quant_nanggroe/database/signal_repository.py` | unreachable | other |
| `quant_nanggroe/db/__init__.py` | unreachable | other |
| `quant_nanggroe/db/models.py` | unreachable | other |
| `quant_nanggroe/engine/agentic/dashboard.py` | unreachable | other |
| `quant_nanggroe/engine/agentic/loop_base.py` | unreachable | other |
| `quant_nanggroe/engine/agentic/rdagent_conf.py` | unreachable | other |
| `quant_nanggroe/engine/agentic/rdagent_loop.py` | unreachable | other |
| `quant_nanggroe/engine/analysis/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/api/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/api/ws/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/api/ws/market_stream.py` | unreachable | other |
| `quant_nanggroe/engine/backtest/__init__.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/baseline.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/__init__.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/base_engine.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/composite_engine.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/crypto_engine.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/equity_engine.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/forex_engine.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/futures_engine.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/engines/market_detection.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/fama_french.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/loaders/__init__.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/loaders/ccxt_loader.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/monte_carlo.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/nautilus_adapter.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/optimizers/__init__.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/optimizers/base_optimizer.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/optimizers/equal_volatility_optimizer.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/optimizers/mean_variance_optimizer.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/optimizers/risk_parity_optimizer.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/psr.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/qlib_backtest_adapter.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/quantmuse_backtest.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/report.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/risk_models.py` | unreachable | backtest |
| `quant_nanggroe/engine/backtest/visualization.py` | unreachable | backtest |
| `quant_nanggroe/engine/bond_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/browser_tester.py` | unreachable | other |
| `quant_nanggroe/engine/causal/lead_lag.py` | unreachable | other |
| `quant_nanggroe/engine/causal/master_engine.py` | unreachable | other |
| `quant_nanggroe/engine/causal/smt_alert_system.py` | unreachable | other |
| `quant_nanggroe/engine/causal/thesis_guard.py` | unreachable | other |
| `quant_nanggroe/engine/colony/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/colony/hands.py` | unreachable | other |
| `quant_nanggroe/engine/core/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/core/circuit_breaker.py` | unreachable | other |
| `quant_nanggroe/engine/core/edge_case_handler.py` | unreachable | other |
| `quant_nanggroe/engine/core/edge_cases.py` | unreachable | other |
| `quant_nanggroe/engine/correction.py` | unreachable | other |
| `quant_nanggroe/engine/council_integration.py` | unreachable | other |
| `quant_nanggroe/engine/cross_matrix.py` | unreachable | other |
| `quant_nanggroe/engine/data/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/data/authenticity.py` | unreachable | other |
| `quant_nanggroe/engine/data/fallback_chain.py` | unreachable | other |
| `quant_nanggroe/engine/data/financepy_fetchers.py` | unreachable | other |
| `quant_nanggroe/engine/data/processors/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/data/processors/base.py` | unreachable | other |
| `quant_nanggroe/engine/data/processors/features.py` | unreachable | other |
| `quant_nanggroe/engine/data/processors/indicators.py` | unreachable | other |
| `quant_nanggroe/engine/data/provider_interface.py` | unreachable | other |
| `quant_nanggroe/engine/data/provider_registry.py` | unreachable | other |
| `quant_nanggroe/engine/data/qlib_dataset_adapter.py` | unreachable | other |
| `quant_nanggroe/engine/data/quantmuse_fetchers.py` | unreachable | other |
| `quant_nanggroe/engine/deflated_sharpe.py` | unreachable | other |
| `quant_nanggroe/engine/economic_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/edge_automation.py` | unreachable | other |
| `quant_nanggroe/engine/evolution/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/execution/__init__.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/algo_execution.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/almgren_chriss.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/brokers/__init__.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/brokers/paper.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/confirmation.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/guards/__init__.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/pre_send_gates.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/rl_execution.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/symbol_profile.py` | unreachable | execution |
| `quant_nanggroe/engine/execution/universe.py` | unreachable | execution |
| `quant_nanggroe/engine/execution_hooks.py` | unreachable | other |
| `quant_nanggroe/engine/expert_suite.py` | unreachable | other |
| `quant_nanggroe/engine/factors/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/factors/academic.py` | unreachable | other |
| `quant_nanggroe/engine/factors/alpha101.py` | unreachable | other |
| `quant_nanggroe/engine/factors/alpha101_part1.py` | unreachable | other |
| `quant_nanggroe/engine/factors/alpha101_part2.py` | unreachable | other |
| `quant_nanggroe/engine/factors/alpha101_part3.py` | unreachable | other |
| `quant_nanggroe/engine/factors/base.py` | unreachable | other |
| `quant_nanggroe/engine/factors/fundamental.py` | unreachable | other |
| `quant_nanggroe/engine/factors/gtja191.py` | unreachable | other |
| `quant_nanggroe/engine/factors/gtja191_part1.py` | unreachable | other |
| `quant_nanggroe/engine/factors/gtja191_part2.py` | unreachable | other |
| `quant_nanggroe/engine/factors/gtja191_part3.py` | unreachable | other |
| `quant_nanggroe/engine/factors/gtja191_part4.py` | unreachable | other |
| `quant_nanggroe/engine/factors/gtja191_part5.py` | unreachable | other |
| `quant_nanggroe/engine/factors/pipeline.py` | unreachable | other |
| `quant_nanggroe/engine/factors/qlib158.py` | unreachable | other |
| `quant_nanggroe/engine/factors/qlib158_part1.py` | unreachable | other |
| `quant_nanggroe/engine/factors/qlib158_part2.py` | unreachable | other |
| `quant_nanggroe/engine/factors/qlib158_part3.py` | unreachable | other |
| `quant_nanggroe/engine/factors/rdagent_factor_adapter.py` | unreachable | other |
| `quant_nanggroe/engine/factors/registry.py` | unreachable | other |
| `quant_nanggroe/engine/factors/technical.py` | unreachable | other |
| `quant_nanggroe/engine/file_scanner.py` | unreachable | other |
| `quant_nanggroe/engine/forensic_analyzer.py` | unreachable | other |
| `quant_nanggroe/engine/fundamental/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/geo_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/grid_executor.py` | unreachable | other |
| `quant_nanggroe/engine/grid_executor_pkg/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/grounding.py` | unreachable | other |
| `quant_nanggroe/engine/integration/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/intermarket/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/intermarket/cointegration_smt.py` | unreachable | other |
| `quant_nanggroe/engine/live/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/macro/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/macro/macro_surprise_index.py` | unreachable | other |
| `quant_nanggroe/engine/macro_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/market_dissector.py` | unreachable | other |
| `quant_nanggroe/engine/market_psychology.py` | unreachable | other |
| `quant_nanggroe/engine/math_expert.py` | unreachable | other |
| `quant_nanggroe/engine/mcp_bridge.py` | unreachable | other |
| `quant_nanggroe/engine/microstructure.py` | unreachable | other |
| `quant_nanggroe/engine/ml/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/ml/feature_engineer.py` | unreachable | other |
| `quant_nanggroe/engine/ml/model_manager.py` | unreachable | other |
| `quant_nanggroe/engine/mlanalytics/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/mlanalytics/cross_sectional.py` | unreachable | other |
| `quant_nanggroe/engine/mlanalytics/labeling.py` | unreachable | other |
| `quant_nanggroe/engine/mlanalytics/meta_labeling.py` | unreachable | other |
| `quant_nanggroe/engine/mlanalytics/sparse_alpha.py` | unreachable | other |
| `quant_nanggroe/engine/model_abc.py` | unreachable | other |
| `quant_nanggroe/engine/model_registry.py` | unreachable | other |
| `quant_nanggroe/engine/models/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/models/base.py` | unreachable | other |
| `quant_nanggroe/engine/models/ensemble.py` | unreachable | other |
| `quant_nanggroe/engine/models/feature_store.py` | unreachable | other |
| `quant_nanggroe/engine/models/signal_generator.py` | unreachable | other |
| `quant_nanggroe/engine/monitor_hub.py` | unreachable | observability |
| `quant_nanggroe/engine/nvidia_nim/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/nvidia_nim/prompts.py` | unreachable | other |
| `quant_nanggroe/engine/nvidia_nim/router.py` | unreachable | other |
| `quant_nanggroe/engine/online/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/online/qlib_online_adapter.py` | unreachable | other |
| `quant_nanggroe/engine/options/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/options/black_scholes.py` | unreachable | other |
| `quant_nanggroe/engine/options/implied_vol.py` | unreachable | other |
| `quant_nanggroe/engine/options/ssvi.py` | unreachable | other |
| `quant_nanggroe/engine/orchestrator/__init__.py` | unreachable | agents |
| `quant_nanggroe/engine/orchestrator/macro_graph.py` | unreachable | agents |
| `quant_nanggroe/engine/pattern_recorder/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/pit.py` | unreachable | other |
| `quant_nanggroe/engine/portfolio/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/portfolio/covariance_risk.py` | unreachable | other |
| `quant_nanggroe/engine/portfolio/optimizer.py` | unreachable | other |
| `quant_nanggroe/engine/portfolio/risk_budget.py` | unreachable | other |
| `quant_nanggroe/engine/portfolio/risk_parity_native.py` | unreachable | other |
| `quant_nanggroe/engine/positioning_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/pressure.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/curves/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/curves/base.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/curves/interpolator.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/financepy_curves.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/financepy_pricer.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/greeks.py` | unreachable | other |
| `quant_nanggroe/engine/pricing/schedule_utils.py` | unreachable | other |
| `quant_nanggroe/engine/purged_kfold.py` | unreachable | other |
| `quant_nanggroe/engine/qa_server.py` | unreachable | other |
| `quant_nanggroe/engine/qna_autonomous_loop.py` | unreachable | other |
| `quant_nanggroe/engine/qna_final_integration.py` | unreachable | other |
| `quant_nanggroe/engine/qna_hedge_expansion.py` | unreachable | other |
| `quant_nanggroe/engine/qna_walkforward.py` | unreachable | other |
| `quant_nanggroe/engine/regime/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/regime/correlation_regime.py` | unreachable | other |
| `quant_nanggroe/engine/regime/regime_store.py` | unreachable | other |
| `quant_nanggroe/engine/regime/strategy_selector.py` | unreachable | other |
| `quant_nanggroe/engine/regime/volatility_clustering.py` | unreachable | other |
| `quant_nanggroe/engine/regime_detector.py` | unreachable | other |
| `quant_nanggroe/engine/risk/atr_sl.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/causal_engine_pkg/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/correlation.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/enhanced_analytics.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/financepy_greeks.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/financepy_pricing.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/optim/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/optim/pyportfolioopt_adapter.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/orderflow_monitor_pkg/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/profile_mapper_pkg/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quantlib/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quantlib/drawdown.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quantlib/evt.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quantlib/simulation.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quantlib/var.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quantmuse_risk.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/quick_veto_pkg/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/risk_parity.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/sizing.py` | unreachable | risk |
| `quant_nanggroe/engine/risk/vix_gate_pkg/__init__.py` | unreachable | risk |
| `quant_nanggroe/engine/scan_scope.py` | unreachable | other |
| `quant_nanggroe/engine/scanner/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/scanner/multi_pair.py` | unreachable | other |
| `quant_nanggroe/engine/screener/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/sentiment_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/shadow/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/shadow/account.py` | unreachable | other |
| `quant_nanggroe/engine/shadow/codegen.py` | unreachable | other |
| `quant_nanggroe/engine/shadow/extractor.py` | unreachable | other |
| `quant_nanggroe/engine/shadow/scanner.py` | unreachable | other |
| `quant_nanggroe/engine/smc/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/smc/native_smc.py` | unreachable | other |
| `quant_nanggroe/engine/state/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/state/live_state.py` | unreachable | other |
| `quant_nanggroe/engine/state/order_tracker.py` | unreachable | other |
| `quant_nanggroe/engine/state/position_tracker.py` | unreachable | other |
| `quant_nanggroe/engine/state/state_manager.py` | unreachable | other |
| `quant_nanggroe/engine/strategies/_df_signal_adapter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/adaptive_moving_average.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/adx_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/algebra.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/alternative_data_signals.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/amdx.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/amihud_reversal.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/animus.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/__init__.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_macro_rates.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_market_making.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_mean_reversion_stat.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_mfi_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_momentum_crash_filter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_momentum_factor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_monte_carlo_barrier.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_morning_star.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_multi_indicator_voting.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_new_proposals.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_obv_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_on_chain_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_options_put_call.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_options_straddle.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_pairs_cointegration.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_pairs_trading.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_parabolic_sar.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_particle_filter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_pca_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_piercing_line.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_pivot_points.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_polynomial_regression.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_quality_factor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_regime_based.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_regime_hmm.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_relative_vigor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_risk_parity.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_rsi_divergence_macd.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_shooting_star.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_size_factor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_social_sentiment.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_stat_arb_zscore.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_stochastic_oscillator.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_supply_demand_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_support_resistance_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_t3_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_tema_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_three_black_crows.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_three_white_soldiers.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_trend_follow.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_trend_following_cta.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_trix_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_value_factor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_vix_term_structure.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_vol_surface_arb.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_volatility_arbitrage.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_volatility_regime.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_volatility_selling.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_vortex_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_williams_r.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_woodie_pivot.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_wrappers.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_wyckoff_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/archive_yield_curve.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/msnr_fixed.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/quarterly_fixed.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/archive/smc_fixed.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/aroon_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/atr_breakout.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/attention_factors_stat_arb.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/bayesian_ridge.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/bollinger_mr.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/bollinger_squeeze.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/calendar_month_effect.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/camarilla_pivot.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/carry_trade.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/cci_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/choppiness_index.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/commodity_trend.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/cot_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/cross_sectional_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/crypto_funding.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/crypto_specific.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/dark_cloud.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/dark_pool_flow.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/deep_unified_mom.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/dema_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/dhaher_system.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/dmi_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/doji_pattern.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/donchian_trend.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/dxy_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/e_feature_adapter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/elder_ray.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/elder_triple_screen.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/em_carry.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ema_adx.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/engulfing_pattern.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/entropy_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/evening_star.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ewma_vol.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/factor_model_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fibo_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fibonacci.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fibonacci_arc.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fibonacci_extension.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fibonacci_family.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fibonacci_time.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/freqtrade_adapter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/fundamental_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/gap_trading.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/garch_vol.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/gold_inflation.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/half_life_mean_reversion.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/hammer_pattern.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/harami_pattern.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/hawkes_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/hedge_fund_stat_arb.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/hull_ma.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/hurst_exponent.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ichimoku_cloud.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ict.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ict_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/inverted_hammer.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/kalman_filter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/kaufman_ama.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/kelly_optimal.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/keltner_squeeze.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/kmeans_regime.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/kronos_wrapper.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/linear_regression_channel.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/liquidity_filter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/low_vol_anomaly.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/macd_trend.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/macro_fx.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/market_anomalies.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/market_maker.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/market_profile.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/mean_reversion.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/microstructure_alpha.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ml/__init__.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ml/model_interface.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ml/models.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ml/strategies.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/ml/strategy_runner.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/momentum_breakout.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/momentum_crash_protected.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/msnr.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/msnr_alchemist_pro.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/native_smc_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/opening_range_breakout.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/overnight_effect.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/pairs_trade_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/partial_moment_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/probability_distribution_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/qlib_strategy_adapter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quality_factor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantdinger_adapter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/__init__.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/base.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/loader.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/ml_runner.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/registry.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse/runner.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quantmuse_adapter.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/quarterly_theory.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/residual_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/rsi_reversal.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/scalping.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/smc_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/stat_arb.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/stat_arb_residual.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/statistical_arbitrage.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/tradebobby_smc_scanner.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/trend_follow_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/tsmom_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/unified_retail.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/value_factor.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/vol_managed_momentum.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/vol_risk_premium.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/volatility_breakout.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/x_trend_few_shot.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategies/xgboost_alpha_strategy.py` | unreachable | strategy |
| `quant_nanggroe/engine/strategy/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/strategy/strategies/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/strategy/strategies/base_strategy.py` | unreachable | other |
| `quant_nanggroe/engine/strategy/strategies/crypto_specific.py` | unreachable | other |
| `quant_nanggroe/engine/strategy/strategies/mean_reversion.py` | unreachable | other |
| `quant_nanggroe/engine/strategy/strategies/pairs_trading.py` | unreachable | other |
| `quant_nanggroe/engine/strategy_audit_runner.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/ewhs.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/historical.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/historical_scenarios.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/monte_carlo.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/scenario_generator.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/sensitivity.py` | unreachable | other |
| `quant_nanggroe/engine/stress_testing/stress_reporter.py` | unreachable | other |
| `quant_nanggroe/engine/tautology_gate.py` | unreachable | other |
| `quant_nanggroe/engine/technical_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/transaction_costs.py` | unreachable | other |
| `quant_nanggroe/engine/uacc_automation.py` | unreachable | other |
| `quant_nanggroe/engine/vectorized_backtest.py` | unreachable | other |
| `quant_nanggroe/engine/visualization/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/visualization/chart_factory.py` | unreachable | other |
| `quant_nanggroe/engine/visualization/charts.py` | unreachable | other |
| `quant_nanggroe/engine/volatility_scorer.py` | unreachable | other |
| `quant_nanggroe/engine/volmodels/__init__.py` | unreachable | other |
| `quant_nanggroe/engine/volmodels/levy.py` | unreachable | other |
| `quant_nanggroe/exceptions.py` | unreachable | other |
| `quant_nanggroe/exchange/__init__.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/broker_pack.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/binance_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/bitfinex_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/bitget_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/bybit_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/coinbase_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/gate_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/kraken_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/kucoin_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/longbridge_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/clients/okx_client.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/decimal_compare.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/exness_broker.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/guards.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/mt5_accounts.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/normalization.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/order_types.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/paper_broker.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/polymarket_broker.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/quantdinger_factory.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/solana/__init__.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/solana/broker.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/solana/jupiter.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/solana/mempool.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/solana/rugcheck.py` | unreachable | broker_adapter |
| `quant_nanggroe/exchange/solana/wallet.py` | unreachable | broker_adapter |
| `quant_nanggroe/execution.py` | unreachable | other |
| `quant_nanggroe/guardian_cli.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/evolve_eval.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/multipair.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/runner.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/tools/__init__.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/tools/key_pool.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/tools/multi_pair_scanner.py` | unreachable | other |
| `quant_nanggroe/hedge_fund/utils/data_cache.py` | unreachable | other |
| `quant_nanggroe/mcp/__init__.py` | unreachable | other |
| `quant_nanggroe/mcp/protocol.py` | unreachable | other |
| `quant_nanggroe/mcp/server.py` | unreachable | other |
| `quant_nanggroe/memory/__init__.py` | unreachable | other |
| `quant_nanggroe/memory/journal.py` | unreachable | data |
| `quant_nanggroe/memory/paging.py` | unreachable | other |
| `quant_nanggroe/memory/session.py` | unreachable | other |
| `quant_nanggroe/memory/seulanga_bridge.py` | unreachable | other |
| `quant_nanggroe/providers/__init__.py` | unreachable | other |
| `quant_nanggroe/providers/crypto_provider.py` | unreachable | other |
| `quant_nanggroe/providers/finnhub_provider.py` | unreachable | other |
| `quant_nanggroe/providers/macro_provider.py` | unreachable | other |
| `quant_nanggroe/research/__init__.py` | unreachable | other |
| `quant_nanggroe/research/evolutionary_search.py` | unreachable | other |
| `quant_nanggroe/research/expansion_data.py` | unreachable | other |
| `quant_nanggroe/research/lers_research.py` | unreachable | other |
| `quant_nanggroe/risk/__init__.py` | unreachable | other |
| `quant_nanggroe/risk/portfolio_constraints.py` | unreachable | other |
| `quant_nanggroe/security/__init__.py` | unreachable | other |
| `quant_nanggroe/security/audit.py` | unreachable | other |
| `quant_nanggroe/security/credential_inference.py` | unreachable | other |
| `quant_nanggroe/security/credential_manager.py` | unreachable | other |
| `quant_nanggroe/security/encryption.py` | unreachable | other |
| `quant_nanggroe/skill_autogen.py` | unreachable | other |
| `quant_nanggroe/skills/__init__.py` | unreachable | other |
| `quant_nanggroe/skills/registry.py` | unreachable | other |
| `quant_nanggroe/skills/swarm_presets.py` | unreachable | other |
| `quant_nanggroe/skills/technical_skills.py` | unreachable | other |
| `quant_nanggroe/strategies/__init__.py` | unreachable | other |
| `quant_nanggroe/strategies/_pairs_trade_impl.py` | unreachable | other |
| `quant_nanggroe/strategies/_xgboost_alpha_impl.py` | unreachable | other |
| `quant_nanggroe/strategies/pairs_trade.py` | unreachable | other |
| `quant_nanggroe/strategies/xgboost_alpha.py` | unreachable | other |
| `quant_nanggroe/types/__init__.py` | unreachable | other |
| `quant_nanggroe/types/decisions.py` | unreachable | other |
| `quant_nanggroe/types/risk.py` | unreachable | other |
| `quant_nanggroe/utils/atomic_json.py` | unreachable | other |
| `quant_nanggroe/utils/case_dict.py` | unreachable | other |
| `quant_nanggroe/utils/entity_store.py` | unreachable | other |
| `quant_nanggroe/utils/tolerant_json.py` | unreachable | other |
| `scratchpad/append_wm.py` | unreachable | other |
| `scratchpad/check_validation.py` | unreachable | other |
| `scratchpad/patch.py` | unreachable | other |
| `scratchpad/q1.py` | unreachable | other |
| `scratchpad/read_snips.py` | unreachable | other |
| `scratchpad/wiremap_scan.py` | unreachable | other |
| `scratchpad/wm_extract.py` | unreachable | other |
| `scratchpad/wm_extract2.py` | unreachable | other |
| `scratchpad/wm_extract3.py` | unreachable | other |
| `scratchpad/wm_find.py` | unreachable | other |
| `scratchpad/wm_inspect.py` | unreachable | other |
| `scratchpad/wm_inspect2.py` | unreachable | other |
| `scratchpad/wm_inspect3.py` | unreachable | other |
| `scratchpad/wm_more.py` | unreachable | other |
| `scratchpad/wm_show2.py` | unreachable | other |
| `scratchpad/wm_showkeys.py` | unreachable | other |
| `scratchpad/wm_topimp.py` | unreachable | other |
| `scratchpad/write_wm.py` | unreachable | other |
| `temp_audit/traverse_qna.py` | unreachable | other |

### Unmounted API route modules

| File |
|---|
| `quant_nanggroe/api/routes/e_feature_surface.py` |
| `quant_nanggroe/api/routes/whatsapp.py` |

### Dashboard pages absent from sidebar

| Page |
|---|
| - |

### Dashboard components with no importer

| File |
|---|
| `dashboard/src/components/terminal/panels/QuantMusePanel.tsx` |

### Untracked files

| File | Scope | Verdict |
|---|---|---|
| `20261203_201552_1ae781` | source | UNTRACKED |
| `20261203_204101_c21204` | source | UNTRACKED |
| `QNA_ARCHITECTURE_FLOW.mmd` | source | UNTRACKED |
| `audit_trail.json` | source | UNTRACKED |
| `dashboard/AGENTS.md` | docs | UNTRACKED |
| `dashboard/CLAUDE.md` | docs | UNTRACKED |
| `openapi_tmp.json` | source | UNTRACKED |
| `plan/reports/HERMES_INDEPENDENT_REVIEW_2026-12-03.md` | docs | UNTRACKED |
| `plan/reports/P1_REMEDIATION_HANDOFF_2026-12-04.md` | docs | UNTRACKED |
| `plan/reports/QNA_SEVERITY_AUDIT_2026-12-04.md` | docs | UNTRACKED |
| `plan/reports/qna_fullstack_2026-12-05/orphans.md` | docs | UNTRACKED |
| `plan/reports/qna_fullstack_2026-12-05/run.json` | docs | UNTRACKED |
| `scratchpad/append_wm.py` | runtime | ERROR_PARSE |
| `scratchpad/audit_pipeline_visibility.py.bak` | runtime | UNTRACKED |
| `scratchpad/b.json` | runtime | UNTRACKED |
| `scratchpad/check_validation.py` | runtime | UNTRACKED |
| `scratchpad/env.local.bak` | runtime | UNTRACKED |
| `scratchpad/get_errors.txt` | runtime | UNTRACKED |
| `scratchpad/get_errors4.txt` | runtime | UNTRACKED |
| `scratchpad/get_paths.txt` | runtime | UNTRACKED |
| `scratchpad/get_results.txt` | runtime | UNTRACKED |
| `scratchpad/get_results4.txt` | runtime | UNTRACKED |
| `scratchpad/guardian.json` | runtime | UNTRACKED |
| `scratchpad/h.txt` | runtime | UNTRACKED |
| `scratchpad/journal_audit_after.txt` | runtime | UNTRACKED |
| `scratchpad/openapi.json` | runtime | UNTRACKED |
| `scratchpad/patch.py` | runtime | ERROR_PARSE |
| `scratchpad/price_test.json` | runtime | UNTRACKED |
| `scratchpad/price_test.meta` | runtime | UNTRACKED |
| `scratchpad/provider_test_attacker.json` | runtime | UNTRACKED |
| `scratchpad/provider_test_empty.json` | runtime | UNTRACKED |
| `scratchpad/q1.py` | runtime | ERROR_PARSE |
| `scratchpad/qna_endpoint_sweep_20261204.json` | runtime | UNTRACKED |
| `scratchpad/r.json` | runtime | UNTRACKED |
| `scratchpad/read_snips.py` | runtime | UNTRACKED |
| `scratchpad/route_files.txt` | runtime | UNTRACKED |
| `scratchpad/route_mounts.txt` | runtime | UNTRACKED |
| `scratchpad/visibility_dry/VISIBILITY.md` | runtime | UNTRACKED |
| `scratchpad/visibility_dry/endpoints.csv` | runtime | UNTRACKED |
| `scratchpad/visibility_dry/files.csv` | runtime | UNTRACKED |
| `scratchpad/visibility_dry/logs.csv` | runtime | UNTRACKED |
| `scratchpad/visibility_inventory_dry/VISIBILITY.md` | runtime | UNTRACKED |
| `scratchpad/visibility_inventory_dry/endpoints.csv` | runtime | UNTRACKED |
| `scratchpad/visibility_inventory_dry/files.csv` | runtime | UNTRACKED |
| `scratchpad/visibility_inventory_dry/logs.csv` | runtime | UNTRACKED |
| `scratchpad/visibility_inventory_dry/orphans.md` | runtime | UNTRACKED |
| `scratchpad/visibility_inventory_dry/run.json` | runtime | UNTRACKED |
| `scratchpad/wiremap_scan.json` | runtime | UNTRACKED |
| `scratchpad/wiremap_scan.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_extract.json` | runtime | UNTRACKED |
| `scratchpad/wm_extract.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_extract2.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_extract3.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_find.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_inspect.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_inspect2.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_inspect3.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_more.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_show2.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_showkeys.py` | runtime | ERROR_PARSE |
| `scratchpad/wm_topimp.py` | runtime | ERROR_PARSE |
| `scratchpad/write_wm.py` | runtime | ERROR_PARSE |
| `temp_audit/inventory_report.md` | runtime | UNTRACKED |
| `temp_audit/traverse_qna.py` | runtime | UNTRACKED |
| `tests/test_audit_pipeline_visibility.py` | test | UNTRACKED |

## Full probe table

| Method | Path | Status | ms | Logged | Classification |
|---|---|---|---|---|---|
| GET | `/api/accounts/connections` | 200 | 20.0 | yes | OK |
| GET | `/api/accounts/connections/{conn_id}/monitor` | 404 | 28.5 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/accounts/ledger` | 200 | 7.0 | yes | OK |
| GET | `/api/agents/kill-switch/status` | 200 | 18.8 | yes | OK |
| GET | `/api/agents/status` | 200 | 6.9 | yes | OK |
| GET | `/api/autonomous/self-awareness` | 200 | 42.5 | yes | OK |
| GET | `/api/autonomous/self-improvement` | 200 | 33.2 | yes | OK |
| GET | `/api/autonomous/status` | 200 | 54.9 | yes | OK |
| GET | `/api/backtest/engines` | 200 | 9.2 | yes | OK |
| GET | `/api/backtest/evolution/status` | 200 | 7.3 | yes | OK |
| GET | `/api/backtest/factors` | 200 | 582.6 | yes | OK |
| GET | `/api/backtest/list` | 200 | 30.0 | yes | OK |
| GET | `/api/backtest/result/{backtest_id}` | 200 | 17.0 | yes | OK |
| GET | `/api/backtest/strategies` | 200 | 118.7 | yes | OK |
| GET | `/api/backtest/walk-forward/status` | 200 | 31.9 | yes | OK |
| GET | `/api/brokers` | 200 | 30.2 | yes | OK |
| GET | `/api/brokers/` | 200 | 26.4 | yes | OK |
| GET | `/api/brokers/{name}/account` | 200 | 28.8 | yes | OK |
| GET | `/api/brokers/{name}/portfolio` | 200 | 8.6 | yes | OK |
| GET | `/api/brokers/{name}/positions` | 200 | 33.9 | yes | OK |
| GET | `/api/causal/biases` | 200 | 8.5 | yes | OK |
| GET | `/api/causal/cme/prices` | 200 | 2714.5 | yes | OK |
| GET | `/api/causal/cme/returns` | 200 | 20.2 | yes | OK |
| GET | `/api/causal/cot` | 200 | 29.8 | yes | OK |
| GET | `/api/causal/dcc/correlation` | 200 | 28.5 | yes | OK |
| GET | `/api/causal/dcc/pair` | 422 | 29.0 | yes | EXPECTED_REFUSAL |
| GET | `/api/causal/dcc/status` | 200 | 29.7 | yes | OK |
| GET | `/api/causal/msi` | 200 | 28.6 | yes | OK |
| GET | `/api/causal/pipeline` | 200 | 29.6 | yes | OK |
| GET | `/api/causal/smt` | 200 | 1279.9 | yes | OK |
| GET | `/api/causal/smt/pairs` | 200 | 20.9 | yes | OK |
| GET | `/api/causal/status` | 200 | 28.8 | yes | OK |
| GET | `/api/causal/thesis` | 200 | 27.5 | yes | OK |
| GET | `/api/causal/weather` | 200 | 29.5 | yes | OK |
| GET | `/api/channels/list` | 200 | 8.0 | yes | OK |
| GET | `/api/colony/list` | 200 | 6.9 | yes | OK |
| GET | `/api/colony/status` | 200 | 20.6 | yes | OK |
| GET | `/api/colony/{colony_id}` | 404 | 29.9 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/config` | 200 | 29.8 | yes | OK |
| GET | `/api/config/files` | 200 | 29.7 | yes | OK |
| GET | `/api/config/files/{name}` | 404 | 30.2 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/config/schema` | 200 | 29.3 | yes | OK |
| GET | `/api/config/validate` | 200 | 27.5 | yes | OK |
| GET | `/api/council/list` | 200 | 10.5 | yes | OK |
| GET | `/api/council/members` | 200 | 9.2 | yes | OK |
| GET | `/api/council/query` | 200 | 22.1 | yes | OK |
| GET | `/api/council/stats` | 200 | 27.8 | yes | OK |
| GET | `/api/council/vote-history` | 200 | 28.5 | yes | OK |
| GET | `/api/credentials` | 200 | 25.6 | yes | OK |
| GET | `/api/debate/list` | 200 | 6.5 | yes | OK |
| GET | `/api/debate/{debate_id}` | 404 | 26.5 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/e-feature-surface` | 200 | 24.0 | yes | OK |
| GET | `/api/evolution/config` | 200 | 30.0 | yes | OK |
| GET | `/api/evolution/status` | 200 | 39.9 | yes | OK |
| GET | `/api/evolution/strategies` | 200 | 27.9 | yes | OK |
| GET | `/api/evolution/trades` | 200 | 20.4 | yes | OK |
| GET | `/api/export/allocation` | 200 | 28.2 | yes | OK |
| GET | `/api/export/awareness` | 200 | 29.4 | yes | OK |
| GET | `/api/export/scorecard` | 200 | 30.2 | yes | OK |
| GET | `/api/export/summary` | 200 | 29.7 | yes | OK |
| GET | `/api/export/trades` | 200 | 30.5 | yes | OK |
| GET | `/api/journal` | 200 | 54.4 | yes | OK |
| GET | `/api/llm-providers` | 200 | 28.4 | yes | OK |
| GET | `/api/macro/fedwatch` | 200 | 39.5 | yes | OK |
| GET | `/api/macro/fomc/events` | 200 | 7.3 | yes | OK |
| GET | `/api/market/candles/{symbol}` | 503 | 27.2 | yes | EXPECTED_REFUSAL |
| GET | `/api/market/correlation` | 422 | 27.1 | yes | EXPECTED_REFUSAL |
| GET | `/api/market/mt5/{symbol}` | 200 | 11.7 | yes | OK |
| GET | `/api/market/orderbook/{symbol}` | 503 | 1853.7 | yes | EXPECTED_REFUSAL |
| GET | `/api/market/pressure/{symbol}` | 503 | 24.8 | yes | EXPECTED_REFUSAL |
| GET | `/api/market/price/{symbol}` | 200 | 25.3 | yes | OK |
| GET | `/api/market/sentiment` | 200 | 847.1 | yes | OK |
| GET | `/api/market/signals` | 503 | 60.5 | yes | EXPECTED_REFUSAL |
| GET | `/api/market/ticks/{symbol}` | 422 | 29.7 | yes | EXPECTED_REFUSAL |
| GET | `/api/memory/entry/{entry_id}` | 404 | 8.9 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/memory/graph` | 200 | 17.8 | yes | OK |
| GET | `/api/memory/knowledge/categories` | 200 | 6.9 | yes | OK |
| GET | `/api/memory/list` | 200 | 7.0 | yes | OK |
| GET | `/api/memory/search` | 200 | 6.4 | yes | OK |
| GET | `/api/memory/vector/{collection}/search` | 200 | 34.1 | yes | OK |
| GET | `/api/monitor/audit` | 200 | 6.5 | yes | OK |
| GET | `/api/monitor/health` | 200 | 10.9 | yes | OK |
| GET | `/api/monitor/metrics` | 200 | 31.6 | yes | OK |
| GET | `/api/monitor/pnl` | 200 | 28.4 | yes | OK |
| GET | `/api/monitor/pnl/attribution` | 200 | 27.5 | yes | OK |
| GET | `/api/monitor/regime` | 200 | 29.3 | yes | OK |
| GET | `/api/monitor/risk` | 200 | 31.6 | yes | OK |
| GET | `/api/monitor/summary` | 200 | 27.2 | yes | OK |
| GET | `/api/monitor/trade-monitor` | 200 | 38.5 | yes | OK |
| GET | `/api/options/chain/{symbol}` | 200 | 17.8 | yes | OK |
| GET | `/api/options/positions` | 200 | 29.0 | yes | OK |
| GET | `/api/orders` | 200 | 11.3 | yes | OK |
| GET | `/api/portfolio/broker-account` | 200 | 37.4 | yes | OK |
| GET | `/api/portfolio/equity-curve` | 200 | 37.0 | yes | OK |
| GET | `/api/portfolio/performance` | 200 | 27.3 | yes | OK |
| GET | `/api/portfolio/risk` | 503 | 11.6 | yes | EXPECTED_REFUSAL |
| GET | `/api/portfolio/stress-test` | 503 | 33.0 | yes | EXPECTED_REFUSAL |
| GET | `/api/portfolio/summary` | 503 | 31.7 | yes | EXPECTED_REFUSAL |
| GET | `/api/qna-status` | 200 | 26.8 | yes | OK |
| GET | `/api/readiness` | 200 | 36.1 | yes | OK |
| GET | `/api/risk` | 200 | 30.1 | yes | OK |
| GET | `/api/risk-config` | 200 | 10.1 | yes | OK |
| GET | `/api/risk-config/effective` | 200 | 22.1 | yes | OK |
| GET | `/api/rl/agents` | 200 | 28.9 | yes | OK |
| GET | `/api/scheduler/session-flatten` | 200 | 8.8 | yes | OK |
| GET | `/api/scheduler/status` | 200 | 32.5 | yes | OK |
| GET | `/api/security/events` | 200 | 27.0 | yes | OK |
| GET | `/api/security/status` | 200 | 8.5 | yes | OK |
| GET | `/api/self-eval` | 200 | 18.0 | yes | OK |
| GET | `/api/signals/active` | 200 | 2563.4 | yes | OK |
| GET | `/api/signals/list` | 200 | 2532.7 | yes | OK |
| GET | `/api/strategies` | 200 | 31.5 | yes | OK |
| GET | `/api/strategies/backtest-results` | 200 | 32.5 | yes | OK |
| GET | `/api/strategies/list` | 200 | 12.7 | yes | OK |
| GET | `/api/strategies/performance` | 200 | 38.7 | yes | OK |
| GET | `/api/strategies/selector/strategies` | 200 | 11.7 | yes | OK |
| GET | `/api/strategies/toggles` | 200 | 25.0 | yes | OK |
| GET | `/api/strategies/{name}` | 404 | 9.2 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/strategies/{name}/performance` | 404 | 28.4 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/strategy/registry` | 200 | 8.7 | yes | OK |
| GET | `/api/strategy/registry/{name}` | 404 | 16.7 | yes | EXPECTED_ABSENT_ID |
| GET | `/api/system/doctor` | 200 | 18.3 | yes | OK |
| GET | `/api/system/guardian` | 200 | 2334.6 | yes | OK |
| GET | `/api/system/health` | 200 | 15.0 | yes | OK |
| GET | `/api/system/live` | 200 | 31.3 | yes | OK |
| GET | `/api/system/metrics` | 200 | 52.3 | yes | OK |
| GET | `/api/system/ready` | 200 | 35.5 | yes | OK |
| GET | `/api/system/symbols` | 200 | 234.7 | yes | OK |
| GET | `/api/tools/list` | 200 | 8.3 | yes | OK |
| GET | `/api/trading/accounts` | 200 | 2330.8 | yes | OK |
| GET | `/api/trading/exchanges` | 200 | 10.3 | yes | OK |
| GET | `/api/trading/history` | 200 | 41.7 | yes | OK |
| GET | `/api/trading/history/{trade_id}` | 200 | 19.3 | yes | OK |
| GET | `/api/trading/orders` | 503 | 29.1 | yes | EXPECTED_REFUSAL |
| GET | `/api/trading/positions` | 200 | 26.2 | yes | OK |
| GET | `/api/trading/trades` | 503 | 30.3 | yes | EXPECTED_REFUSAL |
| GET | `/api/vector/status` | 503 | 36.0 | yes | EXPECTED_REFUSAL |
| GET | `/api/version` | 200 | 21.6 | yes | OK |
| GET | `/config` | - | 4089.1 | yes | DEFECT_TRANSPORT |
| GET | `/health` | 503 | 13.8 | yes | EXPECTED_REFUSAL |
| HEAD | `/health` | 200 | 17.9 | yes | OK |
| GET | `/metrics` | 200 | 62.0 | yes | OK |

## Mutating operations (inventoried, not exercised)

- `POST /api/accounts/connections` — NOT_EXERCISED (mutation safety)
- `PATCH,DELETE /api/accounts/connections/{conn_id}` — NOT_EXERCISED (mutation safety)
- `POST /api/accounts/connections/{conn_id}/activate` — NOT_EXERCISED (mutation safety)
- `POST /api/accounts/connections/{conn_id}/test` — NOT_EXERCISED (mutation safety)
- `POST /api/accounts/discover` — NOT_EXERCISED (mutation safety)
- `POST /api/accounts/{login}/toggle` — NOT_EXERCISED (mutation safety)
- `POST /api/agents/kill-switch/activate` — NOT_EXERCISED (mutation safety)
- `POST /api/agents/kill-switch/reset` — NOT_EXERCISED (mutation safety)
- `POST /api/agents/run` — NOT_EXERCISED (mutation safety)
- `POST /api/assistant/chat` — NOT_EXERCISED (mutation safety)
- `POST /api/assistant/chat_llm` — NOT_EXERCISED (mutation safety)
- `POST /api/assistant/chat_stream` — NOT_EXERCISED (mutation safety)
- `POST /api/auth/token` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/evaluate` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/evolve` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/reallocate` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/self-improvement/review` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/start` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/stop` — NOT_EXERCISED (mutation safety)
- `POST /api/autonomous/validate` — NOT_EXERCISED (mutation safety)
- `POST /api/backtest/run` — NOT_EXERCISED (mutation safety)
- `POST /api/backtest/tune` — NOT_EXERCISED (mutation safety)
- `POST /api/backtest/walk-forward` — NOT_EXERCISED (mutation safety)
- `POST /api/backtest/walk-forward/batch` — NOT_EXERCISED (mutation safety)
- `POST /api/brokers/register` — NOT_EXERCISED (mutation safety)
- `POST /api/brokers/{name}/close/{ticket}` — NOT_EXERCISED (mutation safety)
- `POST /api/brokers/{name}/modify` — NOT_EXERCISED (mutation safety)
- `POST /api/brokers/{name}/order` — NOT_EXERCISED (mutation safety)
- `POST /api/causal/dcc/refresh` — NOT_EXERCISED (mutation safety)
- `PUT /api/channels/{channel_id}/config` — NOT_EXERCISED (mutation safety)
- `POST /api/channels/{channel_id}/send` — NOT_EXERCISED (mutation safety)
- `POST /api/colony/create` — NOT_EXERCISED (mutation safety)
- `POST /api/colony/{colony_id}/run` — NOT_EXERCISED (mutation safety)
- `PATCH /api/config` — NOT_EXERCISED (mutation safety)
- `PUT /api/config/files/{name}` — NOT_EXERCISED (mutation safety)
- `PUT /api/credentials` — NOT_EXERCISED (mutation safety)
- `POST /api/credentials/apply` — NOT_EXERCISED (mutation safety)
- `POST /api/credentials/test/{kind}/{cred_id}` — NOT_EXERCISED (mutation safety)
- `POST /api/debate/new` — NOT_EXERCISED (mutation safety)
- `POST /api/debate/weighted` — NOT_EXERCISED (mutation safety)
- `POST /api/evolution/config` — NOT_EXERCISED (mutation safety)
- `PUT /api/llm-providers` — NOT_EXERCISED (mutation safety)
- `POST /api/llm-providers/test` — NOT_EXERCISED (mutation safety)
- `POST /api/market/ohlcv` — NOT_EXERCISED (mutation safety)
- `POST /api/market/regime` — NOT_EXERCISED (mutation safety)
- `DELETE /api/memory/entry/{entry_id}` — NOT_EXERCISED (mutation safety)
- `POST /api/memory/graph/entity` — NOT_EXERCISED (mutation safety)
- `POST /api/memory/graph/relationship` — NOT_EXERCISED (mutation safety)
- `POST /api/memory/store` — NOT_EXERCISED (mutation safety)
- `POST /api/options/analyze` — NOT_EXERCISED (mutation safety)
- `POST /api/options/strategy` — NOT_EXERCISED (mutation safety)
- `POST /api/options/strategy/named` — NOT_EXERCISED (mutation safety)
- `POST /api/options/vol-surface` — NOT_EXERCISED (mutation safety)
- `POST /api/orders` — NOT_EXERCISED (mutation safety)
- `PUT /api/risk-config` — NOT_EXERCISED (mutation safety)
- `POST /api/risk-config/reset` — NOT_EXERCISED (mutation safety)
- `POST /api/rl/inference` — NOT_EXERCISED (mutation safety)
- `POST /api/rl/train` — NOT_EXERCISED (mutation safety)
- `POST /api/scheduler/cycle` — NOT_EXERCISED (mutation safety)
- `POST /api/scheduler/retry-flatten` — NOT_EXERCISED (mutation safety)
- `POST /api/scheduler/start` — NOT_EXERCISED (mutation safety)
- `POST /api/scheduler/stop` — NOT_EXERCISED (mutation safety)
- `POST /api/signals/batch-generate` — NOT_EXERCISED (mutation safety)
- `POST /api/signals/generate` — NOT_EXERCISED (mutation safety)
- `POST /api/strategies/compare` — NOT_EXERCISED (mutation safety)
- `PUT /api/strategies/{name}/params` — NOT_EXERCISED (mutation safety)
- `POST /api/strategies/{name}/toggle` — NOT_EXERCISED (mutation safety)
- `POST /api/system/doctor/fix` — NOT_EXERCISED (mutation safety)
- `POST /api/system/guardian/dispatch` — NOT_EXERCISED (mutation safety)
- `POST /api/tools/{tool_id}/execute` — NOT_EXERCISED (mutation safety)
- `POST /api/trading/cycle` — NOT_EXERCISED (mutation safety)
- `POST /api/trading/order` — NOT_EXERCISED (mutation safety)
- `DELETE /api/trading/order/{order_id}` — NOT_EXERCISED (mutation safety)
- `POST /api/trading/risk-check` — NOT_EXERCISED (mutation safety)
- `POST /api/trading/slice-order` — NOT_EXERCISED (mutation safety)
