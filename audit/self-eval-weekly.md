# Self-Eval Weekly — 2026-12-03

**Status**: `insufficient_data` · **Decision**: NO ADMISSION · **Capital**: NO-GO
**Council**: NOT CONVENED — independent provider unavailable (evidence below)

## Evidence read

| Source | Command / path | Result |
|---|---|---|
| Self-eval payload | `quant_nanggroe.engine.analytics.self_eval.api_payload(data/self_eval_state.json)` | `state=insufficient_data`, `usable=false` |
| Signal outcomes | `data/strategy_eval.db` (`signal_outcomes`) | 71 rows, net **+48.66** |
| Strategy stats | `data/strategy_eval.db` (`strategy_stats`) | **0 rows** |
| Permission ledger | `data/trading_permission.json` | `strategies` empty (0 entries) |
| Readiness | `data/readiness.json` | present; capital gates not passed |

Self-eval reason: *"no closed trades with a measured PnL and a timestamp in the
last 30 days (6 rows received)"*. Window 30 days, minimum 10 samples,
`generated_at=2026-12-01T20:09:11Z`.

## Measured signal outcomes

| Strategy | Rows | Net PnL | Wins | Breakeven | Losses |
|---|---:|---:|---:|---:|---:|
| unknown | 15 | +62.26 | 7 | 0 | 8 |
| momentum_breakout_strategy | 12 | -1.42 | 4 | 2 | 6 |
| QuantmuseMomentumStrategy | 2 | -5.86 | 0 | 0 | 2 |
| exchange_mt5_broker | 42 | -6.32 | 4 | 4 | 34 |
| **Total** | **71** | **+48.66** | **15** | **6** | **50** |

`strategy_stats` is empty, so there is no per-strategy headline metric. The
positive total is carried by 15 `unknown` rows; it is not attributable
performance and cannot support admission.

## Why no council verdict

The six-role council requires an independent agent runtime. On 2026-12-03 the
Nous Portal inference endpoint returned `HTTP 404` on every attempted model
(`stepfun/step-3.7-flash:free`, `deepseek/deepseek-v4.1-flash:US`,
`upstage/solar-mini4:free`, `openai/gpt-6-astra-fast`,
`moonshotai/kimi-k3.1-pro`), including a minimal `Reply with OK` probe.
Local probes: `ollama` absent; `opencode` ping timed out at 180 s; `claude -p`
returned an unrecognized-model gateway error. No independent role verdict was
produced.

Per the fail-closed convention, a missing verdict is a block. OMP does not
substitute its own opinion for the six independent roles.

## Decision

1. **NO ADMISSION.** `data/trading_permission.json` is unchanged.
2. Self-evaluation cannot evaluate this window: fewer than the required 10
   measured samples.
3. Council review stays open until an independent provider is reachable; T10.4
   remains `blocked`.

## Open tickets

- [ ] Re-run the six-role council when the inference provider recovers; record
      verdicts in `audit/council-weekly.md`.
- [ ] Reconcile the self-eval count (6 rows) against `signal_outcomes` (71
      rows): `closed_at` is populated for all 71, so the filter difference is
      unexplained and must not be treated as zero.
- [ ] Populate `strategy_stats` from the evaluator so weekly review has
      per-strategy inputs.
- [ ] Investigate `exchange_mt5_broker` (42 rows, 4 wins) for a broker-path
      defect; unknown is not zero.

## Reproduction

```powershell
env -u QNA_LIVE_TRADING .venv\Scripts\python.exe -c "from pathlib import Path; from datetime import datetime, timezone; from quant_nanggroe.engine.analytics.self_eval import api_payload; print(api_payload(Path('data/self_eval_state.json'), now=datetime.now(timezone.utc)))"
```

## Retry 2026-12-04

`qna.py llm test` reported the configured OpenAI-compatible endpoint reachable
(`GET /models` HTTP 200). `scripts/self_eval_council.py --live` then ran all six
roles against `POST /chat/completions`; every role returned `provider HTTP 404`.
The council therefore produced `overall=INSUFFICIENT_DATA`, average confidence
0.0, and **no role verdict**. Raw output is in
`data/council/2026-12-04/self_eval/` (runtime artifact, not evidence of a
review). The provider's `/models` 200 with `models_count=0` is not a working
completion endpoint.

T10.4 stays **blocked**. The negative-control rule is unchanged: no verdict
means an open ticket, never a pass. `audit/council-weekly.md` records the failed
attempt and the open ticket.

