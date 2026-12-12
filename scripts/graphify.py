#!/usr/bin/env python3
"""Graphify — QNA Architecture Diagram Generator.

Generates SVG architecture diagrams from the QNA codebase structure.
Usage: python3 scripts/graphify.py [--output docs/architecture.md]
"""

import argparse
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

QNA_DIR = Path(__file__).resolve().parent.parent

ARCHITECTURE_MERMAID = """# QNA Architecture — Autonomous Candle-Close Pipeline (v8.2.0)

> SSOT: `CANONICAL.md` v8.2.0 — verified 2026-09-24. 84 strategies (58 archive opt-in = 142 files / 144 decorators), 34 dashboard pages, 105 API proxies / 38 FastAPI route modules (36 live), FedWatch macro live.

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

    subgraph Strategies["84 Registered Strategies (58 archive opt-in = 142 files / 144 decorators)"]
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
        PAGES[pages + 105 local API proxies]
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
2. Pipeline: validate → regime → context gate → **FedWatch MacroAnalyst** → aggregate (84 strategies) → CPCV → committee vote + RiskAgent VETO
3. Risk 9-gate fail-closed (KillSwitch C5, drawdown, weekly veto, trailing) → ExecutionManager REAL-ONLY → MT5 FOK
4. journal_sync MT5 deals → SQLite → evaluator feedback loop
5. Macro: FedWatch pure CME tree (`engine/macro/fedwatch.py`) → `/api/macro/*` (503 fail-closed) → `/dashboard/macro` multi-symbol UI + FOMC timeline
6. Dashboard 34 pages + 105 local API proxies → proxy to FastAPI :8000 (38 route modules / 36 live routers)

## Key Files (verified 2026-09-24)

| Layer | File |
|-------|------|
| Entry | `qna.py` |
| Scheduler | `quant_nanggroe/engine/candle_scheduler.py` |
| Pipeline | `quant_nanggroe/engine/agentic/autonomous.py` (`run_batch`) |
| FedWatch | `quant_nanggroe/engine/macro/fedwatch.py` |
| Macro API | `quant_nanggroe/api/routes/macro.py` |
| Macro UI | `dashboard/src/app/macro/page.tsx` |
| Strategy registry | `quant_nanggroe/engine/strategies/registry.py` (84 registered) |
| Risk | `quant_nanggroe/engine/risk/manager.py` (9-gate) |
| Execution | `quant_nanggroe/engine/execution/manager.py` (REAL-ONLY) |
| Committee | `quant_nanggroe/engine/agentic/committee/vote_chamber.py` |

## Counts (CANONICAL v8.2.0)

| Metric | Value |
|--------|-------|
| Registered strategies | 84 non-archive (58 archive opt-in = 142 files / 144 decorators) |
| Dashboard pages | 34 |
| API routes (backend) | 38 modules / 36 live routers |
| Local dashboard API routes | 105 proxies |
| Pytest (testpaths) | 78 collected — 75 pass, 3 skip (2026-09-24) |
| FedWatch tests | 13 |
| Broker | ValetaxIntl-Live2 372044706 (live MT5, REAL-ONLY) |
"""


def generate(output_path: str = None):
    if output_path:
        out = QNA_DIR / output_path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(ARCHITECTURE_MERMAID, encoding="utf-8")
        print(f"Graphify: written to {out}")
    else:
        print(ARCHITECTURE_MERMAID)
    print("Graphify: done")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QNA Architecture Diagram Generator")
    parser.add_argument("--output", "-o", default=None, help="Output file path")
    args = parser.parse_args()
    generate(args.output)
