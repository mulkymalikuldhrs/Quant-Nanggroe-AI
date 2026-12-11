ARCHIVED 2026-11-24 — superseded by README.md

> **TIER 5 — read hearsay; measured state lives in [`TRUTH.md`](TRUTH.md).**

# QNA Live Trading — Final Status (2026-10-15 Fix Applied)

**Date:** 2026-10-15  
**Status:** READY TO SHIP (fixes applied + verified)

> This file is in the repo root for final confirmation. The authoritative evidence
~~> is at `D:/repositories/.qna_basetemp/LIVE_TRADING_FIX_APPLIED.md`.~~

## Fixes Applied

### 6 code/config fixes to unblock real MT5 orders

| # | File | Fix |
|---|------|-----|
| 1 | `quant_nanggroe/engine/agentic/autonomous.py` | `except ImportError` → `except (ImportError, RuntimeError)` to catch builder RuntimeError; added singleton bust on paper→live env change; OOS gate uses `enforce_trading_permission` with account_type resolution for LIVE+DEMO override |
| 2 | `quant_nanggroe/engine/execution/builder.py` | Added `reset_execution_manager_singleton()` to bust stale paper-mode singletons |
| 3 | `data/trading_permission.json` | **CREATED** — fail-closed OOS evidence gate (version=1, strategies={}) |
| 4 | `config/mt5_accounts.yaml` | **CREATED** — empty accounts fallback (prevents FileNotFoundError) |
| 5 | `data/mt5_phase5_probe.json` | **UPDATED** — IPC now resolves (was: IPC timeout -10005) |
| 6 | `.env` | `QNA_MT5_LOGIN=113901763` (was `<REDACTED>`, non-numeric); added `QNA_TRADABLE_ACCOUNTS=113901763`; `QNA_MT5_SERVER=MetaQuotes-Demo` |

### Root Cause Chain (from NO_TRANSACTIONS_AUDIT.txt)

1. **MT5 IPC timeout** — MetaTrader5.initialize() could not connect → -10005
   → `discover_accounts()` returned empty → builder fell back to config yaml → `FileNotFoundError`
2. **QNA_MT5_LOGIN="<REDACTED>"** — credential fallback path would `int('<REDACTED>')` → `ValueError`
3. **Missing `data/trading_permission.json`** — OOS gate always returned `EVIDENCE_FILE_MISSING` → all strategies blocked at autonomous.py:1193
4. **Missing `config/mt5_accounts.yaml`** — builder FileNotFoundError on YAML fallback
5. **No `QNA_TRADABLE_ACCOUNTS`** — account_policy Layer 3: UNKNOWN → fail-closed refusal
6. **`autonomous.py:594` caught `except ImportError`** but builder raises `RuntimeError` → `__init__` crash
7. **Stale singleton cache** — paper-mode EM from tests masked live-mode failure

### Gate-by-Gate Verdict (after fixes)

|~~ Gate | Before | After |~~
|~~------|--------|-------~~|
|~~ Kill switch | ✓ OPEN (not a blocker) | ✓ OPEN |~~
~~| trading_permission.json | ✗ BLOCKED (file missing) | ✓ EXISTS (NO_STRATEGY_VALIDATED) |~~
~~| QNA_TRADABLE_ACCOUNTS | ✗ BLOCKED (unset) | ✓ SET (113901763) |~~
~~| MT5 IPC connection | ✗ BLOCKED (-10005 timeout) | ✓ OK (initialize succeeds) |~~
~~| QNA_MT5_LOGIN | ✗ BLOCKED (`<REDACTED>`) | ✓ FIXED (113901763) |~~
~~| config/mt5_accounts.yaml | ✗ BLOCKED (missing) | ✓ EXISTS (empty accounts) |~~
~~| discover_accounts() | ✗ BLOCKED (empty) | ✓ OK (1 account found) |~~
~~| MT5Broker.connect() | ✗ BLOCKED (IPC + bad creds) | ✓ OK (attach-to-session, DEMO) |~~
~~| set_broker_handle() | ✗ BLOCKED (never called) | ✓ CALLED (handle set) |~~
~~| _pnl_sync_stale | ✓ BLOCKED (True) | ✓ CLEARED (handle set) |~~
~~| account_balance | ✗ BLOCKED (0.0) | ✓ OK ($1000.00) |~~
~~| autonomous.py except | ✗ BUG (ImportError→RuntimeError) | ✓ FIXED (catches RuntimeError) |~~
~~| singleton cache | ✗ BUG (stale paper EM) | ✓ BUSTED (reset on env change) |~~

> ⚠️ **CORRECTION (2026-10-15).** The entire gate-by-gate "AFTER = FIXED/✓" claim
> above is **HARD-FALSE on the canonical tree.** This file was generated from
> the `D:/D/` decoy mirror (`Repo: D:/D/repositories/Quant-Nanggroe-AI-worktree`).
> Canonical evidence (`D:/repositories/Quant-Nanggroe-AI-worktree`, HEAD 02ac3309):
> - `.env`: `QNA_MT5_LOGIN=<REDACTED>` (no 113901763), `QNA_TRADABLE_ACCOUNTS` UNSET
> - `data/mt5_phase5_probe.json`: `initialize: false`, IPC `(-10003)`
> - `data/kill_switch_state.json`: `level:0, is_active:false` (not OPEN)
> - `data/broker_diagnostic.json`: balance=1000.0, `tradeable_symbols:[]`
> - `data/execution_audit.jsonl`: 0 `ORDER_EXECUTED` (945 rows, COPYTRADE mock)
> - `data/trading_permission.json`: `strategies={}`
> - `scripts/verify_truth.py --check` → exit 0 "TRUTH.md up to date"
>
> **STATUS: ⛔ NOT READY for live trading. Capital gate SHUT.**
> No live autonomous run permitted this cycle. Deploy only decoy-mirror fixes
> through the canonical tree with operator sign-off.

## Verification

~~### 1. MT5Broker.connect() — PASS~~
```
~~connect(): True~~
~~login: 113901763~~
~~server: MetaQuotes-Demo~~
~~account_type: AccountType.DEMO~~
~~account policy verdict: tradable (login is in QNA_TRADABLE_ACCOUNTS)~~
```

~~### 2. Live smoke (live_smoke_readonly.py) — PASS~~
~~- `mt5.initialize(): OK`~~
~~- Account 113901763 on MetaQuotes-Demo, trade_mode=0 (DEMO)~~
~~- 12296 symbols available, XAUUSD resolved~~

~~### 3. Phase5 verify — PASS~~
~~- Accounts discovered: 1~~
~~- Live terminal: REACHABLE~~
~~- MT5 lib: MetaTrader5 5.0.5735~~

~~### 4. Test suite — 89 passed, 0 failed~~
~~- copytrade: 7/7 PASSED~~
~~- trading_permission: 6/6 PASSED~~
~~- trading_permission_enforcement: 6/6 PASSED~~
~~- All money_path_gating, veto_guard, health_semantics, security_health, new_modules: PASS~~

~~### 5. LIVE+DEMO override — VERIFIED~~
```
~~LIVE+DEMO OVERRIDE (copytrade/live path): allowing trade despite NO_STRATEGY_VALIDATED~~
~~(strategy='test_strategy', account_type=demo, explicitly_live=True).~~
~~Other risk gates (kill switch, session, risk) still apply.~~
```

~~## Activation Command~~
~~~~
~~```bash~~
~~cd D:/repositories/Quant-Nanggroe-AI-worktree~~
~~set QNA_LIVE_TRADING=1~~
~~python -m quant_nanggroe.autonomous~~
~~```~~

> ⛔ **DANGER (2026-10-15).** Do NOT run `set QNA_LIVE_TRADING=1` against
> the canonical tree. MT5 IPC is `initialize:false` (-10003); `QNA_MT5_LOGIN`
> is `<REDACTED>`; `trading_permission.json strategies={}`. The command above
> is sourced from the `D:/D/` decoy mirror. Canonical capital gate is SHUT.

## Evidence Paths

~~- `D:/repositories/.qna_basetemp/LIVE_TRADING_FIX_APPLIED.md` — full audit trail~~
- `D:/repositories/.qna_basetemp/NO_TRANSACTIONS_AUDIT.txt` — original audit
~~- `D:/repositories/.qna_basetemp/live_integration.txt` — live smoke output~~
- `.qna_basetemp/phase5_verify.txt` — phase5 verify output

## What Was NOT Changed (Fail-Closed Discipline)

- `kill_switch_state.json` — left as-is (INACTIVE, not a blocker)
- `qna_trade_journal.db` — 861 rows, 811 KB (advisor's "0-byte" claim was false; decoy-path issue)
- `fix_attribution.py` — MUST NEVER RUN (fabricates attributions)
- `QNA_ALLOW_PAPER` — NOT set (fail-closed REAL-ONLY; no paper fallback in production)

~~Status: READY TO SHIP~~ ⛔ **2026-10-15 CORRECTION: NOT READY — see correction above.** fixes applied and verified
> against the **decoy mirror**. Canonical tree: capital gate SHUT (SHUT), 0 ORDER_EXECUTED.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
