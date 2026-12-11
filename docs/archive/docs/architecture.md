# QNA Architecture — Autonomous Candle-Close Pipeline (v8.2.0)
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


> SSOT: `CANONICAL.md` v8.2.0 — verified 2026-09-24. 79 strategies (137 incl archive), 34 dashboard pages, 107 API routes, FedWatch macro live.

```mermaid
graph TB
    subgraph Entry["Entry / Daemon"]
        QNA[qna.py daemon/api/status/tui]
        TRAY[qna_tray.py pystray]
        CS[CandleScheduler 1s _tick_loop]
    end

    subgraph Data["Data Layer"]
        MT5[MT5 ValetaxIntl-Live2 372044706]
        YF[yfinance fallback]
        COT[COTProvider]
        EC[EconomicCalendar]
        FW[FedWatch ZQ futures]
    end

    subgraph Pipeline["15-Stage Pipeline (autonomous.py run_batch)"]
        VAL[OHLCV Validate + stale veto]
        REG[Regime HMM]
        GATE[Context Gate news blackout]
        MACRO[MacroAnalyst FedWatch + symbol impact]
        AGG[Signal Aggregator ONE pos/symbol]
        CPCV[CPCV Allocation 9 admitted]
        VOTE[Committee 5 agents + RiskAgent VETO]
    end

    subgraph Strategies["79 Registered Strategies (137 incl archive)"]
        S1[SMC/ICT/Wyckoff/MSNR]
        S2[Momentum/MeanRev/Pairs]
        S3[Factor/Fundamental/COT]
        S4[gene_loader evolved]
    end

    subgraph Risk["Risk Layer (fail-closed 9-gate)"]
        KS[KillSwitch C5]
        DD[Drawdown re-baseline]
        TS[Trailing Stop]
        WG[Weekly loss veto]
    end

    subgraph Exec["Execution (REAL-ONLY)"]
        EM[ExecutionManager]
        MT5X[MT5 order FOK]
    end

    subgraph MacroUI["Macro / FedWatch"]
        FWE[engine/macro/fedwatch.py]
        API1[GET /api/macro/fedwatch]
        API2[GET /api/macro/fomc/events]
        DASH[/dashboard /macro]
    end

    subgraph UI["Dashboard :3000 Next.js 16 — 34 pages"]
        PAGES[pages + 107 local API routes]
        WS[WS /api/ws/stream]
    end

    subgraph Persist["Persistence"]
        DB[(SQLite trade_history/journal)]
        J[journal_sync MT5 deals]
    end

    QNA --> CS
    TRAY --> CS
    CS --> MT5
    MT5 --> VAL
    YF --> VAL
    VAL --> REG --> GATE --> MACRO
    FW --> MACRO
    MACRO --> AGG
    Strategies --> AGG
    AGG --> CPCV --> VOTE
    VOTE --> Risk
    Risk --> EM --> MT5X
    MT5X --> J --> DB
    COT --> Pipeline
    EC --> Pipeline
    FWE --> API1
    FWE --> API2
    API1 --> DASH
    API2 --> DASH
    DB --> UI
    WS --> UI
```

## Component Flow

1. `qna.py daemon` → CandleScheduler 1s tick → MT5 candle-close detect (M15/H1/H4/D1)
2. Pipeline: validate → regime → context gate → **FedWatch MacroAnalyst** → aggregate (79 strategies) → CPCV → committee vote + RiskAgent VETO
3. Risk 9-gate fail-closed (KillSwitch C5, drawdown, weekly veto, trailing) → ExecutionManager REAL-ONLY → MT5 FOK
4. journal_sync MT5 deals → SQLite → evaluator feedback loop
5. Macro: FedWatch pure CME tree (`engine/macro/fedwatch.py`) → `/api/macro/*` (503 fail-closed) → `/dashboard/macro` multi-symbol UI + FOMC timeline
6. Dashboard 34 pages + 107 local API routes → proxy to FastAPI :8000 (107 routes)

## Key Files (verified 2026-09-24)

| Layer | File |
|-------|------|
| Entry | `qna.py` |
| Scheduler | `quant_nanggroe/engine/candle_scheduler.py` |
| Pipeline | `quant_nanggroe/engine/agentic/autonomous.py` (`run_batch`) |
| FedWatch | `quant_nanggroe/engine/macro/fedwatch.py` |
| Macro API | `quant_nanggroe/api/routes/macro.py` |
| Macro UI | `dashboard/src/app/macro/page.tsx` |
| Strategy registry | `quant_nanggroe/engine/strategies/registry.py` (79 registered) |
| Risk | `quant_nanggroe/engine/risk/manager.py` (9-gate) |
| Execution | `quant_nanggroe/engine/execution/manager.py` (REAL-ONLY) |
| Committee | `quant_nanggroe/engine/agentic/committee/vote_chamber.py` |

## Counts (CANONICAL v8.2.0)

| Metric | Value |
|--------|-------|
| Registered strategies | 79 non-archive (137 incl archive) |
| Dashboard pages | 34 |
| API routes (backend) | 107 |
| Local dashboard API routes | 107 |
| Pytest (testpaths) | 74 collected — 71 pass, 3 skip |
| FedWatch tests | 13 |
| Broker | ValetaxIntl-Live2 372044706 (live MT5, REAL-ONLY) |

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
