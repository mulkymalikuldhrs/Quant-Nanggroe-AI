# QNA Full-Stack QA — 2026-12-05

Scope: backend API, same-origin dashboard, real-browser route crawl, live logs,
and the ChatGPT independent-audit P1 findings. Capital remains **NO-GO**.

Environment: branch `reconstruct_rust`, HEAD `5a87f51c`, Windows, `.venv/Scripts/python.exe`.
QA services: API `127.0.0.1:8000` (`QNA_AUTH_MODE=local`, loopback ADMIN),
dashboard `127.0.0.1:3000` (`npm run dev`, `QNA_API_URL=http://127.0.0.1:8000`).

## 1. Browser crawl

Every routed page was loaded in the real persistent Chromium tab through the
Next.js same-origin proxy. **42/42 pages returned HTTP 200 and none contained
`ERROR_PAGE`, `Application error`, `Unhandled Runtime Error`, or a Next 404
page.**

Routes verified: `/`, `/portfolio`, `/risk`, `/orderflow`, `/market`,
`/signals`, `/screener`, `/candle-monitor`, `/accounts`, `/pipeline`,
`/agents`, `/strategies`, `/backtest`, `/walkforward`, `/factors`,
`/evolution`, `/macro`, `/committee`, `/evaluator`, `/vector`, `/memory`,
`/colony`, `/data-pipeline`, `/autonomous`, `/trading`, `/trading/history`,
`/brokers`, `/architecture`, `/terminal`, `/monitor`, `/qna-status`,
`/scheduler`, `/events`, `/projection`, `/security`, `/notifications`,
`/channels`, `/tools`, `/config`, `/settings`, `/control`, `/export`.

Observed refusals are honest and rendered:

- `/market`: `Candles unavailable for EURUSD: raw MT5 fallback disabled`
  and `Signals unavailable: REAL-ONLY mode: no MT5 account connected. PaperBroker removed — cannot trade on simulation.`
- `/notifications`: page 200, body says `notifications state file is missing`.
- API 503s remain for `portfolio/summary`, `portfolio/risk`,
  `market/candles/*`, `market/signals`, `market/orderbook/*`, `vector/status`
  because no MT5 account is connected. These are displayed as refusals, not
  zeros.

WebSocket handshake verified over CDP: both dashboard streams opened with
`101 Switching Protocols` against `/api/ws/stream?token=…`; no `403`
handshake and no reconnect storm. Server warnings are once-per-cause
(`_warn_once`).

## 2. LLM provider probe (W26)

`POST /api/llm-providers/test` ignores request bodies. Verified against the
freshly restarted process:

| Request | Status | Response |
|---|---|---|
| `{}` | 200 | `{"reachable":true,"status_code":200,"models_count":0,"base_url":"https://api.numes.ai/api/v1/"}` |
| `{"base_url":"https://attacker.example/v1","api_key":"sk-attacker"}` | 200 | same stored `base_url`; `attacker.example` never appears |

Dashboard `/settings` provider test sends `postData: null` and renders
`REACHABLE · HTTP 200 · 0 models`. `models_count: 0` means the upstream
`/models` list is empty; the probe itself succeeded.

## 3. Journal integrity

Audit tool: `scripts/audit_journal_reconciliation.py` (read-only `mode=ro`).
Evidence: `plan/reports/journal_reconciliation_2026-12-05.json`.

Before repair (145 rows):

| Metric | Before | After |
|---|---:|---:|
| `open_rows` | 138 | 136 |
| `null_pnl_rows` | 138 | 136 |
| `missing_exit_price` | 138 | 136 |
| `missing_close_reason` | 142 | 142 |
| `missing_account_login` | 145 | 143 |
| `non_epoch_seconds_open_time` | 136 | 136 |
| `null_ticket_rows` | 136 | 136 |
| `matched_broker_close` | 7 | 9 |
| `journal_open_despite_broker_close` | 2 | 0 |
| `broker_close_not_in_journal` | 27 | 27 |

Writer fixes:

- `journal_sync.record_open` / `record_close` now write epoch **seconds**
  (previously microseconds). New `tests/test_journal_time_units.py`.
- `record_open` carries `account_login` from the execution manager and
  multipair runtime.
- `_journal_close_fill` selects the open row by `(symbol, account_login)` and
  passes `account_login` to `record_close`; when the order omits an account it
  falls back to the selected row's identity. New
  `tests/test_pnl_fields.py::test_close_is_scoped_to_the_orders_account`
  proves account B's open row is not closed by account A's fill.

Two rows were reconciled only from exact MT5 deal evidence (DB backed up to
`scratchpad/journal_pre_repair_2026-12-05.db` first):

| Position | Open deal | Close deal | Entry / exit | PnL | account |
|---|---|---|---|---|---|
| 11180948744 | 10929670385 | 11111766981 | 1.11613 / 1.10918 | 6.85 (profit 6.95 + swap −0.1) | 113901763 |
| 11180961492 | 10929683897 | 11111767178 | 1.11603 / 1.10918 | 6.75 (profit 6.85 + swap −0.1) | 113901763 |

Journal sum moved from `-3.64` to `+9.96` — exactly `+13.60` from the two
reconciled closes. `tests/test_journal_single_source.py` was updated to the
measured sum and records why. The 136 null-ticket rows with microsecond
timestamps are historical output of the old writer; the current writer cannot
produce them. They are left unresolved rather than assigned invented tickets.

## 4. Other P1 dispositions

| Finding | Evidence |
|---|---|
| Kill-switch escalation monotonic; Level-3 reset uses cooldown/approval path | `tests/test_kill_switch_monotonic_escalation.py`; 14 kill-switch tests |
| Backtest accounting: one commission per side, forced-close costs, baseline cost override refused | `tests/test_backtest_trade_accounting.py`, `test_backtest_baseline.py`; 9 tests |
| NaN drawdown fail-closed in Python and Rust, never persisted | `tests/test_drawdown_rust_parity.py` 27; `cargo test --release` 9 |
| Market refusal `detail` rendered instead of generic 5xx | `market-surface-honesty.test.tsx` 2; live banner above |
| WS auth loop fixed; token refreshed, stream warnings deduplicated | `websocket.test.ts` 34; live `101` handshake |
| 503 no longer retried as transient | `api-client.test.ts` 19 (new 503 case) |
| `/settings` market probe used `/api/market/price?symbol=` which 307-redirected to the backend and triggered CORS | corrected to `/api/market/price/EURUSD`; browser observed only same-origin requests and `OK` |

## 5. Verification run

```
pytest [backtest, pnl, journal, llm, drawdown, kill-switch, api-boots, cme, mt5]
  135 passed, 1 skipped, 1 failed  # failure was the stale -3.64 pin
pytest tests/test_journal_single_source.py
  12 passed
npx vitest run src/lib/__tests__/api-client.test.ts
  19 passed
```

Gates:

```
plan/plan_lint.py                 PASS  (218 tasks, 196 done, 0 errors)
scripts/quality_gate.py           PASS  (1500 files, 0 compile failures; order-send gate PASS)
scripts/phantom_gate.py           PASS  (0 new phantom imports)
scripts/check_imports.py          clean
scripts/verify_truth.py           wrote TRUTH.md
scripts/verify_truth.py --check   TRUTH.md up to date
```

`TRUTH.md` was regenerated, not hand-edited; it now reports journal net PnL
`+9.96` and PF `3.574`.

## 6. Residual findings (not repaired in this pass)

- 136 historical journal rows have no order ticket and microsecond open times.
  A backfill must match MT5 deals on `deal.order == journal_ticket`; it must
  not invent positions. No such backfill was run.
- 27 broker closes remain absent from the journal; they need a deal-import
  pass with account identity.
- `/health` remains HTTP 503 (`NO_STRATEGY_VALIDATED`, execution backend
  unavailable). Guardian therefore reports `api_health` failing; it is
  truthful, not a false green.
- `paper_state/state.json` absent → guardian `heartbeat` failing;
  strategy registry empty in API process → guardian `strategy_registry`
  failing.
- `/api/autonomous/start|stop` returns 501 in API mode; scheduler reports
  `{"running": false}`. Documented, not wired.
- Static inventory remains: 672 `STATIC_UNREACHABLE`, 337 `STATIC_ORPHAN`,
  7 `UNMOUNTED_ROUTE_FILE`, 9 `UI_ORPHAN` test files plus
  `dashboard/src/components/terminal/panels/QuantMusePanel.tsx`.
  `pipeline_status.py` is intentionally left unmounted in `app.py`.

## 7. Capital

Unchanged: **NO-GO**. No strategy was promoted, no risk limit changed, no
permission or kill-switch state was altered, no broker/account binding was
created, and no order was sent.
