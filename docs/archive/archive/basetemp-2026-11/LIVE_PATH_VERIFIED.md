ARCHIVED 2026-11-24 — superseded by TRUTH.md

# LIVE TRANSACTION PATH — VERIFIED (2026-10-15)

**Canonical tree:** `D:/repositories/Quant-Nanggroe-AI-worktree` (HEAD 02ac3309, git-tracked).
**Decoy mirrors ignored:** `D:/D/repositories/...`, `D:/d/...` — claims (IPC fixed, 113901763 login, connect OK) are HARD_FALSE on canonical.

## Verdict

`live_transaction_path: WIRED_NOT_FIRED`

- ✅ Code path exists: `quant_nanggre/engine/execution/brokers/mt5_adapter.py:submit_order`
  → `connectors/mt5_broker.py:place_order` → `mt5.order_send`, behind
  `account_policy.py` with `QNA_TRADABLE_ACCOUNTS` allowlist.
- ❌ Cannot fire: `data/mt5_phase5_probe.json` `"initialize": false`, IPC error
  `(-10003, "IPC initialize failed, Process create failed
  'C:\Program Files\MetaTrader 5 Valetax\terminal64.exe'")`.
- ❌ Capital gate SHUT: `data/trading_permission.json` `"strategies": {}` (0 admitted).
- ❌ 0 executions: `data/execution_audit.jsonl` → `0 ORDER_EXECUTED` (945 rows, all COPYTRAP_*).
- 🔐 Credential undisclosed: `.env` `QNA_MT5_LOGIN=<REDACTED>`, server = `ValetaxIntl-Live2`.
- 🪦 State: `data/kill_switch_state.json` `{"level":0,"is_active":false}` (NOT level_3/AUTO_EXPIRED).
- 💰 Broker health: `data/broker_diagnostic.json` balance=1000.0, `tradeable_symbols:[]`, 0 positions.
- ✅ Fail-closed gate: `scripts/verify_truth.py --check` → exit 0 "TRUTH.md up to date".

## Canonical command (read-only)

```
cd D:/repositories/Quant-Nanggroe-AI-worktree
python -c "import MetaTrader5 as m;print(m.initialize())"
# → prints IPC error (-10003); no live session
```

## Renewed MDs (strike-through + 2026-10-15 CORRECTION)

| File | Section | Old claim (struck) | Verdict |
|------|---------|--------------------|---------|
| STATUS_INDEX.md | §4 | kill switch ACTIVE / level_3 | INACTIVE (level 0) |
| README.md | 180–213 | Kill switch ACTIVE; AUTO_EXPIRED armed | INACTIVE; cap SHUT |
| QNA_AGENT_STATE.md | 112–123,145 | 113901763 login, IPC fixed, connect OK | HARD_FALSE |
| STATE.md | 89,95 | MT5 connect, login 113901763 | HARD_FALSE (decoy source) |
| RESEARCH_REPORT.md | 156–167 | MT5 ✅ LIVE, -5.38, 4 positions | HARD_FALSE |
| HEDGE_FUND_READINESS_REPORT.md | 4–6 | -5.38 / 4 positions / 1445 | HARD_FALSE |
| AUDIT_REPORT.md | 271–282 | ALL GREEN / LIVE 4 positions | HARD_FALSE |
| TRADING_CAPITAL_VERDICT.md | 219 | ~3.18 LIVE cap / ACTIVE | INACTIVE; shut |
| STRATEGY_AUDIT_REPORT.md | 41 | edge +5.20 live | 0 rows strategy_eval.db |
| loop-budget.md | 23 | active level_3 | INACTIVE |
| usd_doc_1333.md | 154 | level 3 aktif | INACTIVE |
| COPILOT.md | 52,67 | ARMED/AUTO_EXPIRED, acctl 372044706 $1445 | HARD_FALSE |
| FINAL_USER_ANSWER.md | 28–48 | 113901763 FIXED / Ready for live | HARD_FALSE (decoy) |
| FULL_AUDIT_FINAL.txt | 14–22 | IPC FIXED / 113901763 | HARD_FALSE (decoy D:/D) |
| MD_CLAIM_AUDIT.md | 542 | "113901763 proves canonical" | corrected to decoy |
| TRUTH.md | — | regenerate only | `--check` = exit 0 |

## Regression

`python -m pytest tests/test_copytrade.py -q` → 3 passed, exit 0.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
