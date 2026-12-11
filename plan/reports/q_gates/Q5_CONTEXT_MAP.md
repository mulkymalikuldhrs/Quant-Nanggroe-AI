# Q5_CONTEXT_MAP.md — Context Map and System-of-Record Ownership

Generated: 2026-11-25

## Bounded contexts

| Context | Code | Owns (system of record) | Consumers |
|---------|------|-------------------------|-----------|
| Execution | `engine/execution/manager.py`, `order_gateway.py`, `connectors/mt5_broker.py` | broker order state; `data/execution_audit.jsonl` as append-only audit | API, journal, risk |
| Risk | `engine/risk/kill_switch.py`, `trading_permission.py`, `manager.py` | `data/kill_switch_state.json`; `data/trading_permission.json`; `config/risk_config.json.sample` is a sample only | execution, API `/health` |
| Account identity | `engine/execution/account_policy.py` | deny lists + `QNA_TRADABLE_ACCOUNTS` env; no database | connector bootstrap, `place_order` |
| Strategy registry | `engine/strategies/registry.py` | Python decorators (96 registered) | scheduler, API `/strategies`, WF runner |
| Research/WF | `scripts/run_wf_validation.py`, `data/strategy_stats_prefix_fix/` | per-strategy JSON, unversioned under `data/` | strategy allocation, dashboard |
| Journal | `quant_nanggroe/data/qna_trade_journal.db` | `trades`, `trades_quarantined`, `signal_context` | API trade history, metrics |
| Evaluation | `data/strategy_eval.db` | `signal_outcomes`, `strategy_stats` | agentic evaluator |
| Market data | `agents/tools/market_data.py`, `data/cached_ohlcv/` | **no single SOR** — yfinance, CoinGecko cache, MT5 live bars | research, scheduler |
| Agent memory | `data/agentic.db` | agents/knowledge entries only; 9 agents, 5 entries | agent API/UI |
| API surface | `quant_nanggroe/api/app.py`, 41 route modules | OpenAPI schema (193 paths, 65 schemas) | dashboard, external clients |
| Scheduler | `engine/candle_scheduler.py`, `engine/scheduler.py`, PID file | one scheduler per host via file lock | API lifespan, daemon |
| Dashboard | `dashboard/` Next.js | presentation only; no trading authority | operator |

## Ownership rules

1. **Broker is the system of record for fills.** The journal and eval DB are
   derived and currently disagree; neither may override the broker.
2. **`data/trading_permission.json` is the only admission ledger.** Zero
   strategies are admitted. An agent may not edit it.
3. **`data/kill_switch_state.json` is the only cross-process halt state.**
   A private in-memory `KillSwitch()` is not authoritative.
4. **Strategy code registration is not admission.** 96 registered, 20 measured,
   0 permitted.
5. **No context owns “market data” end to end.** This is the largest ownership
   gap.
6. **`config/risk_config.json.sample` is not live config.** The real
   `risk_config.json` is absent (`risk_config.deleted.bak` exists, intentionally
   not restored in this audit).

## Cross-context flows

```
scheduler → strategy registry → risk/kill switch → order gateway
        → MT5 broker → execution audit
        → journal (72 rows) / eval DB (70 rows)   [not reconciled]

API /health → kill switch + permission + readiness
dashboard  → read-only projections of API
```

## Known split-brain risks

- Journal vs eval DB: 70 vs 72 rows, only 7 ticket overlaps.
- `signal_context` is empty, so the signal that produced a trade is unrecorded.
- Two dashboard lockfiles (`package-lock.json`, `pnpm-lock.yaml`).
- `TRUTH.md` is stale (`verify_truth.py --check` exits 1); it is generated, so
  do not hand-edit it.

## Gate evidence
- Gate: Q5
- Generated: 2026-11-25
- Commands: `rg -n "system of record|owner|context" plan/reports/q_gates/Q1_RUNTIME_MAP.md`; ownership traced through `engine/`, `api/`, `data/`
- Result: PASS
