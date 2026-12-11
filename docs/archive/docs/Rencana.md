# RENCANA — Quant-Nanggroe-AI (QNA) v8.0.22 WIB
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


**Owner:** Mulky Malikul Dhaher (Dhaher Labs) | **Updated:** 2026-08-28 WIB  
**Status:** LIVE REAL-ONLY — ValetaxIntl-Live2 | **TZ:** Asia/Jakarta UTC+7 (WIB)  
**Source Vault:** `D:\Obsidian\DhaherLabs\Quant-Nanggroe-AI\Rencana.md` (v6.1.0 2026-08-01) → mirrored to `docs/vault/Quant-Nanggroe-AI/Rencana.md`  
**qna.txt:** `C:\Users\Hi\Desktop\qna.txt` — 1303 lines (spec said 1194, actual 1303) — full queue dump, deep audit prompt, self-loop & hedge-fund orchestration spec  
**Previous State:** `docs/Rencana.md` NOT FOUND (this file creates it) | **Launcher:** `launch.bat` (single BAT, 244 lines, v8.0.22) replaces `qna.bat` (deleted)  

---

## 1. Cara Kerja Sistem — WIB Autonomous Cycle

```
                  QNA AUTONOMOUS CYCLE (WIB UTC+7)
                              │
        ┌─────────────────────┴─────────────────────┐
        ▼                                           ▼
┌──────────────────┐                       ┌──────────────────┐
│  MARKET DATA     │                       │  STRATEGIES      │
│  MT5 LIVE        │                       │  83 registered   │
│  .vxc suffix     │                       │  6 active:       │
│  auto-detect     │                       │  SMC, Wyckoff,   │
└──────────────────┘                       │  MeanRev, Dhaher │
        │                                  │  Kronos, MSNR    │
        ▼                                  └──────────────────┘
┌──────────────────┐                               │
│  INDICATORS      │                               ▼
│  ATR, RSI, MACD  │                       ┌──────────────────┐
│  BB, VWAP, FVG   │                       │  SIGNAL FUSION   │
└──────────────────┘                       │  weighted vote   │
        │                                  │  conf ≥ 0.65     │
        └──────────────┬───────────────────▶└──────────────────┘
                       │                           │
                       │                           ▼
                       │                   ┌──────────────────┐
                       │                   │  RISK MANAGER    │
                       │                   │  9-gate, Kill    │
                       │                   │  Switch L1/L2/L3 │
                       │                   │  daily 0.8% WIB  │
                       │                   └──────────────────┘
                       │                           │ APPROVED
                       │                           ▼
                       │                   ┌──────────────────┐
                       │                   │  EXECUTION       │
                       │                   │  MT5 REAL-ONLY   │
                       │                   │  one pos/symbol  │
                       │                   │  ATR SL/TP       │
                       │                   └──────────────────┘
                       │                           │
                       └──────────────────────────▶ REAL TICKET
                                                   │
                                          ┌──────────────────┐
                                          │  JOURNAL + EVAL  │
                                          │  closed/running  │
                                          │  Sharpe/RR/WR    │
                                          │  self-evolve     │
                                          └──────────────────┘
```

**Scorers recovered (qna.txt queue #1):** `volatility_scorer.py`, `geopolitical_scorer.py`, `positioning_scorer.py`, `economic_scorer.py`, `technical_scorer.py`, `sentiment_scorer.py`, `_verify_scoring.py`, `macro_scorer.py` — all under `quant_nanggroe/engine/` (were reported missing, verify via `glob quant_nanggroe/engine/*scorer*`). If absent → hard FAIL, not mock.

---

## 2. Single BAT Launcher — `launch.bat` (ONE BAT TO RULE THEM ALL)

**Why single BAT:** User explicitly: *"entry point adalah launcher, dan itu menjadi all in one launcher, jadi untuk windows akan ada .bat yang langsung ada icon, dan membuka halaman dashboard browser ketika di klik dan langsung menjalankan back-end, so Linux too."*  
**qna.bat:** NOT FOUND / deleted — consolidated into `launch.bat` v8.0.22 (244 lines). All paths sanitize `PYTHONPATH=""` (Hermes venv leak guard).

### Usage (from `launch.bat:9-18`)

```bat
launch.bat              → All-in-One (backend+dashboard+tray+browser)
launch.bat all          → All-in-One
launch.bat api          → FastAPI :8000 only
launch.bat daemon       → CandleScheduler daemon only
launch.bat dashboard    → Next.js :3000 only
launch.bat test [args]  → pytest
launch.bat status       → Health check WIB
launch.bat weekly-reset → Manual weekly PnL reset WIB (owner override)
launch.bat logs         → Tail logs realtime color
launch.bat monitor      → Verbose monitor WIB
launch.bat verbose      → Daemon DEBUG foreground
launch.bat daemon --verbose → Daemon DEBUG
```

### All-in-One flow (`launch.bat:all`, 4 steps)

1. **Backend :8000** — `qna.py api` → `logs/backend.log` (minimized window)
2. **Dashboard :3000** — `npm run dev` → `logs/dashboard.log` (auto `npm install` if missing)
3. **Tray** — `scripts/qna_tray.py` via `pythonw.exe` (Online/Offline/Error, Open Dashboard, Logs, Exit)
4. **Browser** — `start http://localhost:3000`

Title: `QNA v8.0.22 — Autonomous Hedge Fund (WIB)` | Color 0A | Logs: `logs/daemon*.log` + `logs/backend.log` + `logs/dashboard.log`

### Env bootstrap (launch.bat:30-41)

- Creates `logs/`, `data/`, `data/persistence/` if missing
- Resolves `.venv\Scripts\python.exe` → `C:\Python314\python.exe` → `python` fallback
- Auto-generates `.env` WIB if missing (secrets `QNAI_JWT_SECRET`, `QNAI_API_KEY`, `QNA_ADMIN_API_KEY`, `QNA_LIVE_TRADING=1`, `TZ=Asia/Jakarta`)

### QNA.py parity (from `qna.py:27` — `load_dotenv(".env")` before imports)

- `qna.py daemon` — CandleScheduler M15/H1/H4/D1, 1s tick, executor-safe MT5
- `qna.py api` — FastAPI :8000 (fail-closed if `QNAI_JWT_SECRET` missing)
- `qna.py status` — health check (called by `launch.bat status`)

---

## 3. WIB Weekly Reset — The Critical Fix

### Problem (from daemon logs & `launch.bat:weekly_reset`)

- Weekly PnL was stuck (never reset Monday 00:00 WIB), blocking risk gate: `RiskManager` vetoed trades after weekly loss hit, never recovered.
- Root: `data/persistence/risk_COLON_weekly_pnl.json` persisted stale `value` across weeks; no cron auto-reset; no WIB awareness.

### Solution — Two-layer reset

#### A. Manual owner override (immediate, via `launch.bat weekly-reset`, lines 118-127)

```bat
launch.bat weekly-reset
```

Does:
1. Writes `data/weekly_override.json`:
```json
{"weekly_pnl": 0.0, "until": "2026-09-01T00:00:00+07:00", "reason": "owner override weekly reset via launch.bat weekly-reset", "created_at": "2026-08-28T10:30:00+07:00"}
```
2. Poweshell overwrites:
   - `data/persistence/risk_COLON_weekly_pnl.json` → `{"value": 0.0, "updated_at": "2026-08-28T10:30:00+07:00"}`
   - `data/persistence/risk_COLON_daily_pnl.json` → same

Owner then: `launch.bat daemon` (restart daemon to pick up reset).

**Verification:**
```bat
launch.bat status
# → shows Weekly override: data\weekly_override.json
# → cat data/persistence/risk_COLON_weekly_pnl.json
```

#### B. Autonomous WIB cron (planned, from `qna.txt` queue: auto-reset on crash + schedule)

- **Daemon auto-restart on crash:** CandleScheduler wraps `daemon` loop with `try/except` + `launch.bat daemon` watchdog (tray monitors process, restarts if exit != 0)
- **Weekly reset schedule:** Every **Monday 00:00 WIB** (UTC+7), daemon checks `now.astimezone(Asia/Jakarta).weekday()==0 and hour==0` → auto-zero weekly_pnl + write `weekly_override.json` with `reason: "auto weekly reset WIB"`
- **Daily reset:** Every 00:00 WIB → zero `daily_pnl`

**Why WIB not UTC:** Broker server is ValetaxIntl-Live2 (Jakarta time), user is WIB, dashboard shows WIB. Using UTC would drift 7h and cause false vetoes.

### Files involved

| File | Role |
|------|------|
| `data/weekly_override.json` | Owner override, consumed by `engine/risk/manager.py` (if exists, overrides computed PnL until `until`) |
| `data/persistence/risk_COLON_weekly_pnl.json` | Persistent weekly PnL (RiskManager reads via `history_deals_get`) |
| `data/persistence/risk_COLON_daily_pnl.json` | Persistent daily PnL |
| `launch.bat:weekly_reset` | Manual reset command |
| `quant_nanggroe/engine/risk/trailing_stop.py` + `trading_profile.py` | Breakeven ratchet + ATR trail (scalp/day/swing SL-TP) |
| `engine/candle_scheduler.py` | Should host auto Monday 00:00 WIB reset (TODO if missing) |

---

## 4. qna.txt Deep Dive — 1303 Lines, 40+ Queues

**Actual count:** 1303 lines (spec said 1194 — drift, verified via `find /c /v ""` and `Get-Content | Measure`).

Top queues (non-exhaustive):

| # | Queue | Status & Plan |
|---|-------|---------------|
| 1 | Lost scorers (`volatility_*`, `geopolitical_*`, …) in `quant_nanggroe/engine/` | Audit: `glob quant_nanggroe/engine/*scorer*` — if missing, restore from vault history or rewrite (real, not mock) |
| 2 | Strategy → history/log wiring (Sharpe/RR/WR/closed trade attribution) → self-evaluate/evolve | `engine/trade_history.py` (SQLite unlimited), `engine/strategy_evaluator.py` (rolling Sharpe/win rate), `engine/auto_retrain.py` (Bayesian re-tune + decay guard) → wire to dashboard `/api/trades` + export Excel/PDF |
| 3 | Graphify re-scan + memory | `scripts/graphify.py --output docs/architecture.md` (DONE, utf-8 fix) + `docs/auto/graphs/` fallback |
| 4 | Tray Online/Offline/Error + Dashboard + Logs + Exit | `scripts/qna_tray.py` (wrapped by `launch.bat` step 3) — verify tooltip states |
| 5 | Multi-account MT5 auto-detect (not env-only) | `quant_nanggroe/connectors/mt5.py` — read `mt5.account_info()` + `terminal_info()` for all logged-in accounts; dashboard shows per-account portfolio (not single env `MT5_LOGIN`) |
| 6 | Real dashboard data (current MT5 account + all historic accounts) | `dashboard/src/app/` 36 pages — wire `api/routes/portfolio.py` to live `account_info().balance/equity + positions_get + history_deals_get` |
| 7 | Chart/orderflow/indicator/terminal full ecosystem | Dashboard embeds TradingView + MT5 chart + orderflow (CVD, Delta) — not placeholder image |
| 8 | Autonomous loop + daemon auto-restart + schedule + market→execution pipeline | `engine/candle_scheduler.py` (M15/H1/H4/D1, 1s tick) + `engine/agentic/autonomous.py` (context_gate → aggregation → 9-gate risk) + `engine/execution/manager.py` (one pos/symbol, fixed 0.5% risk) |
| 9 | One position vs many (user asks: bukankah lebih baik satu posisi entry daripada banyak?) | Enforced at `engine/execution/manager.py:execute_order()` broker-truth level — ONE position per symbol, fixed 0.5% risk |
| 10 | LLM vs pure quant brain | Current: pure quant (SMC/Wyckoff/MSNR/MeanRev) + optional `JeumpaLLM`/`SeulangaRAG` memory layer — decision is math-first, LLM is narrative overlay, not executor |
| 11 | Eliminate mock/hardcoded/simulation, fail-closed | `engine/execution/brokers/paper.py:10` raises `ImportError` if `QNA_ALLOW_PAPER != "1"` (REAL-ONLY default); `C5 KillSwitch` via `QNA_KILL_SWITCH_STATE_FILE` |
| 12 | Repo tidiness (tong sampah consolidation) | `archive/` 167 MB dead code → keep gitignored, `docs/vault/` curated 18 md (not 32k sprawl), `results/` gitignored |

---

## 5. Vault Sync — Obsidian ↔ docs/vault

- **Source:** `D:\Obsidian` (32481 md after recount, vault has NO .git)
- **Dest:** `docs/vault/` (18 md curated mirror) — see `docs/vault/README.md` for robocopy commands
- **Verification:** `robocopy` exit 0-7 success, `Get-ChildItem docs/vault -Recurse -File | Measure` → 18
- **Do NOT edit** mirrored files expecting reverse sync (one-way: Obsidian → repo)

---

## 6. Graphify

- **Primary:** `python scripts/graphify.py --output docs/architecture.md` — DONE (utf-8 fix `write_text(encoding="utf-8")`, size 4203 bytes, Mermaid graph TB 15 strategies + Risk + Execution + Storage + API/UI/Live Engine)
- **Fallback:** `bash scripts/auto-graphify.sh` — FAILS on Windows bash (`set: pipefail invalid option`, Git Bash lacks pipefail) → manual fallback created `docs/auto/graphs/architecture.mmd` + `strategy_flow.mmd` + `import_map.mmd` stub; placeholder notes re-run needed on Linux/WSL with `bash --init-file`
- **Cache:** `graphify-out/` gitignored (39% bloat AST) — `docs/architecture.md` + `docs/auto/graphs/` are the committed artifacts

---

## 7. Roadmap — From Vault Rencana v6.1.0 (2026-08-01) + qna.txt

### FASE 1: FOUNDATION FIX (Done/In-Progress)

- [x] Vault sync `D:\Obsidian` → `docs/vault` via robocopy (2026-08-28)
- [x] Graphify `docs/architecture.md` (utf-8 fix)
- [x] `launch.bat` single BAT (v8.0.22) + WIB weekly-reset command
- [x] `docs/Rencana.md` created (this file) — WIB + weekly reset + launch.bat plan
- [x] `docs/vault/README.md` explaining sync
- [ ] Verify scorers exist (`quant_nanggroe/engine/*scorer*`)
- [ ] Wire `engine/trade_history.py` → dashboard export Excel/PDF

### FASE 2: QUANT-GRADE (Hari 4-10)

- [ ] Alphalens adapter (IC/quantile/turnover)
- [ ] Polars migration (10× speedup)
- [ ] HRP allocator + KMeans clustering
- [ ] Strategy walk-forward tuning (CPCV per-symbol admission via `engine/strategy_allocation.py`)

### FASE 3: INSTITUTIONAL (Hari 11-20)

- [ ] Data Quality Framework (staleness/gap/SLA)
- [ ] Telegram Alert Bot (critical/warning/info)
- [ ] Test coverage 80%+ (`pytest --cov --cov-fail-under=60`)

### FASE 4: ADVANCED QUANT (Hari 21-30)

- [ ] Autoencoder factor embeddings (PyTorch)
- [ ] DCC-GARCH + Copula
- [ ] Multi-Account MT5 rotation (auto-detect all `terminal_info()` accounts)

---

## 8. Verification (bash timeout 15000)

```bash
# Vault
robocopy "D:\Obsidian\DhaherLabs\Quant-Nanggroe-AI" "docs/vault/Quant-Nanggroe-AI" /E /R:1 /W:1
# → exit 1 (copied), 18 files

# Graphify
set PYTHONPATH= && python scripts/graphify.py --output docs/architecture.md
# → Graphify: written to .../docs/architecture.md (4203 bytes) EXIT 0

bash scripts/auto-graphify.sh
# → set: pipefail invalid option (Windows bash) — fallback mmds created

# Rencana + qna.txt
find /c /v "" "C:\Users\Hi\Desktop\qna.txt"
# → 1303 lines (not 1194)

# Weekly reset
launch.bat weekly-reset
# → data/weekly_override.json + data/persistence/risk_COLON_weekly_pnl.json → 0.0 WIB

launch.bat status
# → Weekly override: data\weekly_override.json + MT5 372044706 BAL ...
```

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

## 9. Links

- Vault mirror: `docs/vault/Quant-Nanggroe-AI/Rencana.md` (original 2026-08-01)
- Audit: `docs/vault/_root/QNA_MASTER_AUDIT_2026-07-23.md` (45/100, trade journal broken — now fixed via `engine/trade_history.py`)
- Architecture: `docs/architecture.md` (graphify) + `docs/auto/graphs/`
- Launcher: `launch.bat` (single BAT, no `qna.bat`)
- Dashboard: `dashboard/src/app/` (36 pages, Next.js 16.2.9 + React 19 :3000)
- Engine: `qna.py` (962 lines, only supported entry point) + `quant_nanggroe/engine/candle_scheduler.py` + `engine/agentic/autonomous.py`

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB | ValetaxIntl-Live2 372044706 | probe 0/32 | CPCV 207

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
