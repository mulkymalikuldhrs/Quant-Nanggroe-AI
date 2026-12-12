# QNA INDEX — Master Ledger (SSOT turunan CANONICAL.md)
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


> Index project: `D-repositories-Quant-Nanggroe-AI-worktree` — 25.291 nodes / 158.809 edges @HEAD `2fdced0`.
> Duplikat stale `Quant-Nanggroe-AI-worktree` DIHAPUS — jangan pakai.
> Aturan: tiap klaim wajib `file:line`, exit 0, atau endpoint live. Mock = haram.

## 1. BOOT (`qna.py` satu-satunya entry)
| File | Role | Status | Bukti |
|---|---|---|---|
| `qna.py:27-39` | dotenv + PYTHONPATH sanitize | LIVE | load before import |
| `qna.py:1104` | kill-switch file converge | LIVE | single file all modes |
| `qna.py:415-469` | daemon boot: PID→scheduler→retrainer→DaemonRunner | LIVE | 30s monitor loop `:258` |
| `qna.py:191-202` | api mode uvicorn :8000 | LIVE | needs JWT secret |
| `qna.py:567-610` | tui Rich Live 0.5Hz + plain fallback | LIVE | polls /health 2s |
| `launch.bat:17` | PYTHONPATH="" + venv pick + TZ→.env | LIVE | |
| `launch.bat:141-183` | api→dashboard→tray detached | LIVE tapi fire-forget | tanpa supervisor ✗ |
| `qna_tray.py:49-55` | spawn daemon, health=PID alive | LIVE lemah | PID-only ✗ |
| `scripts/launch_dashboard.bat:22` | `npm run dev` | DRIFT | vs prod `npm run start` ✗ |

## 2. SIGNAL (`engine/agentic/`)
| File | Role | Status |
|---|---|---|
| `autonomous.py:792 run` | pipeline orchestration | LIVE fail-closed per-step |
| `autonomous.py:1956-2007 _fetch_data` | MT5 primary, EM-present+fail→None | LIVE |
| `autonomous.py:2038 _validate_ohlcv` / `2089 _reject_stale` | df→cleaned/None | LIVE |
| `autonomous.py:1481-1680 _generate_signal` | ensemble 0.30 + CPCV gate + evaluator gate | LIVE, gate exception→pass (fail-open) ✗ |
| `committee/vote_chamber.py:109 convene` | quorum 3, threshold 0.10 UI-tunable | LIVE |
| `committee/agents.py:247 RiskOfficer` | unknown-equity VETO, crash→veto | LIVE fail-closed ✓ |
| `context_gate.py:55` | blackout ±30m | LIVE, <3 fail fail-open ✗ |
| `autonomous.py:1149` | context veto hop, crash→CALENDAR_UNKNOWN veto | LIVE |
| `autonomous.py:2235 _make_decision` | lot/SLTP/poll/snapshot helpers | LIVE refactored |
| `journal_sync.py:95,116,332` | signal→ticket join tol 0.001 vs 0.002 | FRAGILE ✗ |
| `strategy_evaluator.py:147,164,332` | record per-symbol rows, review_all | LIVE closed ✓ |

## 3. RISK (`engine/risk/`)
| File | Role | Status |
|---|---|---|
| `risk/manager.py:415 check_trade` | 9-checkpoint, broker-synced PnL, STALE+ZERO veto | LIVE blocks |
| `risk/kill_switch.py:563,681` | auto-activate + can_trade | LIVE blocks, file cross-proc |
| `risk/veto_guard.py` | daily/weekly/DD/kill | LIVE (per-trade math deleted, sizing→RiskManager) |
| `risk/drawdown.py:77-112` | rebaseline sentinel | LIVE |
| `risk/var.py:67-109` | VaR/CVaR >1% | NEEDS FEED ✗ (<30 skip, exc→pass) |
| `risk/manager.py:226-299` | vol-regime + correlation | HALF-LIVE, feeders pasif ✗ |
| `risk/limits.py` | RiskLimits file veto | DELETED (split-brain, zero feeders) |

## 4. EXEC (`engine/execution/`)
| File | Role | Status |
|---|---|---|
| `execution/manager.py` | kill→risk→1posisi/simbol→fill-status→submit | LIVE, weekly truth=KillSwitch+RiskManager |
| `execution/builder.py:205-210` | REAL-ONLY raise tanpa MT5 | LIVE blocks boot |
| `connectors/mt5_broker.py` | init/get_rates/history raise-on-fail | LIVE (get_rates [] silent — phantom risk, terpisah) |
| `risk/trailing_stop.py` | breakeven ratchet + ATR | WARNS-only by design |
| `execution/fill.py:126` | slippage_bps tercatat | MEASURE-only by design |

## 5. STRATEGY (81 live / 58 archive)
| File | Role | Status |
|---|---|---|
| `engine/strategies/__init__.py:34` | registry 139 total | LIVE |
| `strategy_allocation.py:189-199` | CPCV admission, fail-open non-proven-bad | LIVE longgar ✗ (cover 3/81) |
| `strategy_evaluator.py:233` | Sharpe<0.5 / win<35% + n≥5 → enabled=0 | LIVE |
| `strategy_lifecycle.py:71` | `__init__` tak panggil `_load` → empty→fallback-all | BROKEN ✗ |
| `strategy_disabler.py:85` | sentinel `__disabled__`, zero readers | DEAD LETTER ✗ |
| `strategies/registry.py:104` | create() cek lifecycle saja | GAP ✗ |

## 6. BACKTEST (`engine/backtest/`)
| File | Role | Status |
|---|---|---|
| `engine.py:147,169` + `walk_forward.py:620` + `cpcv.py:451,495` | shift(1), purge+embargo | LEAK-FREE ✓ |
| `execution.py:52,61` + `engine.py:104` | commission+slippage Valetax | LIVE di engine |
| `scripts/run_wf_validation.py:95-123` | custom loop TANPA costs | INFLATED ✗ |
| loaders | yfinance/CCXT daily, tanpa MT5 intraday | MISMATCH ✗ |
| `psr.py`, `monte_carlo.py` | orphan, tak dipanggil admission | ORPHAN ✗ |
| registries | WF 214 keys (7 all-neg, 53 empty-oos), CPCV 10 (7 archive) | REAL tapi timpang |

## 7. DATA
| Source | File | Status |
|---|---|---|
| MT5 OHLCV | `autonomous.py:1956`, `candle_scheduler.py:404` | LIVE |
| News Finnhub | `data_pipeline.py:120-169` | CACHED-or-None (key missing→None ✓) |
| COT CFTC | `data_pipeline.py:171-245` + `engine/cot/` | LIVE tapi 4 jalur fetch ✗ |
| Sentiment | `data_pipeline.py:247-314` | LIVE, conf 0 tanpa input ✓ |
| Scheduler M15/H1/H4/D1 | `candle_scheduler.py:204-453` | LIVE, is_running flag-only ✗ |
| CandleEvents bus | `candle_events.py:25-70` | LIVE |
| FeedRouter | DELETED | zero callers |
| FallbackChain | `engine/data/fallback_chain.py` | STUB unwired |

## 8. API (`quant_nanggroe/api/` ~130 endpoint)
Auth: JWT fail-closed boot `app.py:199`, wall 401 `middleware.py:62`, roles VIEWER<ANALYST<TRADER<ADMIN, trade TRADER+ 403, WS `?token=` 4001.
Gaps: otto catch-all no-role ✗ · fail-open role checks `brokers.py:141,172,200,230` + cancel zero-check ✗ · WS secret drift `ws.py:446` ✗ · token default ADMIN `auth.py:31` ✗ · 12 router DEPRECATED mounted ✗ · `routes/__init__` stale ✗.

## 9. UI (`dashboard/src` 36 pages, ~100 proxy routes)
`terminal`/`portfolio`/`risk`/`strategies`/`market`/`brokers`/`committee`/`pipeline` LIVE fail-closed. Zero mock JSON di `api/`. Fixed: MSNR mock deleted, risk 0→—, STATIC MAP, FX defaults, WS snake+camel. Sisa: `num()`→0 masking, verdict fabrikasi `getStrategies`, weight-50 fake. tsc ✓ vitest 79/0 ✓.

## 10. OPS
Kill JSON single `data/kill_switch_state.json` atomic+lock, corrupt→ACTIVE ✓. PID 3 truths ✗. Log infinite ✗. backup.sh unwired ✗. Telegram 2-bot failover, silent-fail bila unconfigured ✗. TZ rusak (launch.bat tanpa `set TZ`) ✗.

## 11. TEST
`tests/` + `quant_nanggroe/tests/` (3 file). CI: ruff→mypy→gitleaks→pytest(cov≥60,-x)→tsc→vitest. Sisa: ruff bulk ~1000 (tests lama), G2 MT5-mock ~20, G3 stale ~40.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
