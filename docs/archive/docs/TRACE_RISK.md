# TRACE_RISK — semua veto: block vs warn, live vs mati
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Veto table
| Veto | file:line | Blocks? | Live? |
|---|---|---|---|
| KillSwitch auto + can_trade | `risk/kill_switch.py:563,681` + `execution/manager.py:348-389` | BLOCK | LIVE broker history, file cross-proc, corrupt→ACTIVE |
| RiskManager.check_trade 9-check | `risk/manager.py:415-717` | VETOED | LIVE + STALE/ZERO veto `:495,:634` |
| Drawdown 10% + kill | `risk/manager.py:524` + `drawdown.py:92-138` | BLOCK+activate | LIVE, sentinel anti-phantom |
| Margin <200% | `risk/manager.py:551` | BLOCK | LIVE (0.0=unknown, covered STALE) |
| VaR/CVaR >1% | `risk/manager.py:564` via `var.py:67` | CONDITIONAL | NEEDS FEED ✗ (<30 skip, exc→pass) |
| Vol-regime limits | `risk/manager.py:254-299` | BLOCK | HALF-LIVE, detector default NORMAL ✗ |
| RiskCheckGate 9-check | `risk/checks.py:376` | VETOED | LIVE |
| Cooldown/maxpos/whitelist/governance | `execution/manager.py:589-639` | BLOCK | LIVE (whitelist default allow-all) |
| 1-posisi-per-simbol | `execution/manager.py:283-356` | BLOCK | LIVE broker truth, query-fail→BLOCK |
| Fill-status gate | `execution/manager.py:473` | BLOCK phantom | LIVE |
| RiskLimits file veto | DELETED | — | split-brain, zero feeders |
| Slippage | `fill.py:126` + `manager.py:519` | WARN-only | by design |
| Trailing | `trailing_stop.py:145` | WARN-only | by design (caller must close) |
| Committee RiskOfficer | `agents.py:247` + `vote_chamber.py:186` | hold+conf0 | LIVE, fail-closed ✓, bypassable via direct execute_order ✗ |

## Breaks
- R1 VaR/vol/correlation feeders pasif (`feed_portfolio_returns:213`, `feed_returns:220`, `feed_vol_regime_returns:226`) — pastikan daemon panggil tiap tick.
- R2 committee bypass — `execute_order()` tak panggil committee.
- R3 weekly_override.json mask hingga tanggal — audit keberadaan.
- R4 `get_rates()` [] silent — phantom data risk.

## Verify
Proof: priced allowed=True, daily -5% blocks, kill blocks (commit 91631dd). Feeder trace: belum.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
