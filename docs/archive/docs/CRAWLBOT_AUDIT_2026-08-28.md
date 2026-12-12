# QNA Clawbot Audit — 2026-08-28 — v8.0.22 CANONICAL SSOT
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

**Repo:** `D:/repositories/Quant-Nanggroe-AI-worktree` · git HEAD `a4824e37` (2026-08-28 01:34)
**Method:** Real evidence only. Live import + sqlite3 + grep. No mock.
**Verdict: 🔴 CLAWBOT — NON-FUNCTIONAL AS LIVE TRADING SYSTEM.**

## 1. Kill switch ACTIVE → trading dead

`data/kill_switch_state.json`:
```json
{"status":"active","current_level":"level_1","reason":"AUTO_WEEKLY_LIMIT","activated_at":"2026-08-27T18:29:39Z"}
```
Live journal (`data/qna_live.db`):
- `trades = 0` · `positions = 0` · `signals = 0`
- `portfolio = balance 10000, peak 10000, total_trades 0, winning_trades 0`

System reports `healthy` while executing **zero** trades. This is the documented "worst failure class" (looks healthy, silently does nothing). The skill warned: check `/api/agents/kill-switch/status` (NOT `/api/security/...`). File state is authoritative → veto is on.

## 2. No real fills ever executed

`data/trade_history.db` → `trade_events`:
- `total = 1024`, signals `hold/buy/sell` (230 buy+1024 total)
- `max(entry_price) = 0.0` · `max(pnl) = 0.0`
- `nonzero rows (price>0 | pnl!=0) = 0` → **NOT A SINGLE executed fill in the event log**

These are *decision/signal* logs (`signal=hold/buy/sell`, `entry_price=0`, `pnl=0`), not executed trades. 230 "buy" signals with zero entries → signal→capital bridge is open but never produces fills. Per §Strategy-signal→capital bridge root-cause: verify weight computation + execution path, not just signal emission.

## 3. Journal amnesia + dead DB

- `data/qna_trade_journal.db` → **0 tables** (no schema — dead file, the name the skill points at).
- `data/qna_live.db` → schema present, **0 rows** in trades/positions/signals.
- `data/evolution_journal.db` → `evolution_runs=0`, `closed_trades=0`, `strategy_snapshots=0` → **self-evolution engine NEVER recorded a run**.
- 5+ DBs total (`audit.db`, `data_pipeline.db`, `strategy_eval.db`, `trade_history.db`, `qna_live.db`) with no single source of truth. Feedback loop is blind.

## 4. Version lies (3 conflicting, none authoritative)

| Source | Version |
|---|---|
| `pyproject.toml` | `8.0.18` |
| `git describe --tags` | `v8.0.1-71-ga4824e37` (71 commits past tag, never re-tagged) |
| Memory/session claim | `v8.0.22` |

No tag since v8.0.1 despite 71 commits. Version reporting unreliable — violates `version-sync-discipline` (drift invalidates gates).

## 5. Repository bloat — 2448 dead gene files

`quant_nanggroe/external/mue_x/genes/qna_strategies/` → **2448** `*.py` mutation files + 58 archived strategies in `engine/strategies/archive/`. These are auto-generated and **not imported by any `__init__.py`** → dead weight in the tree. Live decorator-registered strategies = **133** (not the stale "106"/"7" claims from July). Capability is real; bloat is real; lineage is untracked.

## 6. torch MISSING → Kronos strategy silently degraded

```
>>> import torch
ModuleNotFoundError: No module named 'torch'   (both system py3.14 AND hermes venv)
```
Log: `Kronos not available (No module named 'torch') — using fallback mode`. A registered, gated strategy runs fallback-only 100% of the time — its ML model never loads. Violates `quant-finance-audit` fail-closed spirit (graceful degradation here hides a real capability gap).

## 7. Strategy count inflation audit

| Source | Claim | Reality |
|---|---|---|
| `quant_nanggroe/engine/strategies` grep (decorator, excl archive/genes) | — | 80 files / 80 decorator lines |
| Live `StrategyRegistry.list_strategies()` (import) | 7 (Jul) / 106 (Jul) | **133** |
| Gene mutations (unused) | — | 2448 files |
| Archived | — | 58 files |

Prior "106 OK=106" / "7 OK=7" claims are 19×–0.5× stale. Do not cite old counts.

## Risk ranking (clawbot)

```
🔴 CRITICAL  Kill switch vetoing → 0 live trades (amnesiac + dead)
🔴 CRITICAL  No real fills in 1024 decision events (bridge open, no execution)
🟠 MAJOR    Version 3-way conflict; no tag in 71 commits
🟠 MAJOR    2448 dead gene files + 5 DBs, no source-of-truth
🟡 MINOR    torch absent → Kronos fallback-only (registered but hollow)
```

## Priority (ONE fix per cycle, verify per gate)

1. **RELEASE kill switch** — `/api/agents/kill-switch/reset`; re-verify `status=inactive` + `qna_live.db trades>0` over next cycle. (Without this, everything below is moot.)
2. **Prove a real fill** — trace one signal→order→fill; if `entry_price` stays 0, the execution layer is a no-op, not a bridge.
3. **Collapse journals** — pick `qna_live.db` (has schema) as SoT, DROP the empty `qna_trade_journal.db` + orphaned `trade_history.db`/`evolution_journal.db`, point all writers to one DB.
4. **Fix version** — bump pyproject or tag git; enforce single source.
5. **Kill 2448 genes** — git rm them, keep only registered genes referenced by registry; or wire them into `StrategyRegistry` explicitly.
6. **torch** — install or remove Kronos from live gate until model loadable.

## Evidence map
- `data/kill_switch_state.json` (status active, level_1)
- `data/qna_live.db` (trades/positions/signals = 0; portfolio total_trades = 0)
- `data/trade_history.db` → `PRAGMA table_info(trade_events)` + `MAX(entry_price)=0.0, MAX(pnl)=0.0, nonzero=0`
- `pyproject.toml:3` version 8.0.18; `git describe` v8.0.1-71-ga4824e37
- `quant_nanggroe/engine/strategies/registry.py` live import → 133 registered
- `quant_nanggroe/external/mue_x/genes/` → 2448 files (find count)
- `quant_nanggroe/engine/strategies/archive/` → 58 files; not in `__init__.py`
 - `import torch` → ModuleNotFoundError in both interpreters

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB
```

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
