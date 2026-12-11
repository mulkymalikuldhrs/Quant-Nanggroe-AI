> **ARCHIVED** — historical document; not current state.

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# GEMINI.md — Quant Nanggroe AI v8.2.0 — CANONICAL SSOT
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


> **SSOT:** `CANONICAL.md` v8.2.0 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

Canonical instructions in **AGENTS.md**. This is a quick reference.

**Single entry:** `python qna.py [daemon|api|status]` (hedge/unified/live legacy modes exist)

**Critical:**
- `PYTHONPATH=""` always — Hermes venv leak breaks `pydantic_core`
- **MT5 C-API not thread-safe** — `copy_rates_from_pos` must run in thread that called `mt5.initialize()`. Executor threads fail silently.
- **get_rates returns numpy** — do NOT call `list()` on MT5 rates; destroys dtype names. Use `np.asarray()` directly.
- Fail-closed: C5 KillSwitch cross-process shared state (`QNA_KILL_SWITCH_STATE_FILE`)
- ✅ **Candle Scheduler** — real-time M15/H1/H4/D1 candle-close analysis
- ✅ **Signal Aggregation** — one position per symbol, fixed 0.5% risk
- ✅ **Auto-Retrain** — hourly Bayesian re-tune + decay guard
- ✅ **Context Gate** — high-impact news blackout veto (±30 min, circuit breaker)
- **Weekly loss veto** hard-gated on Path-B
- Test counts: pytest 75 passed, 3 skipped as of v8.2.0 (78 collected under testpaths — CANONICAL SSOT 2026-09-24)

**Commands:**
```bash
python qna.py daemon         # autonomous trading loop
python qna_tray.py           # system tray control
python qna.py api            # FastAPI on :8000
cd dashboard && npm run dev  # dashboard :3000
```

**Architecture:**
- Candle-close pipeline: scheduler (probe 0/32, 1s tick, M15/H1/H4/D1) → context gate → FedWatch/MacroAnalyst (CME tree, symbol bias) → signal aggregation (CPCV 207) → 9-gate risk (manager.py WIB weekly 0) → execution gates → MT5 (BAL $1,445 — ⛔ **2026-10-16 CORRECTION:** BAL $1,445 is from the `D:/D/` decoy mirror; canonical `data/broker_diagnostic.json` balance is 1000.0, `tradeable_symbols:[]`. MT5 IPC `initialize:false` (-10003), not connected.)
- FusionEngine wiring disputed between audits — verify core/scoring imports before relying
- **Live:** `launch.bat` single WIB launcher — ⛔ **2026-10-16 CORRECTION:** ValetaxIntl-Live2 372044706 claim is from the decoy mirror; canonical `.env` has `QNA_MT5_LOGIN=<REDACTED>` (no 372044706). MT5 not reachable. | **Skills:** see `docs/SKILLS.md` + `AGENTS.md` (41+41+29+7 MCP)

---

> **SSOT:** `CANONICAL.md` v8.2.0 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

---

> **SSOT:** `CANONICAL.md` v8.2.0 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
