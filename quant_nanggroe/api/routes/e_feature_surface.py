"""E-repo feature surface API route — read-only candidate surface.

This endpoint exposes ONLY the candidate surface discovered from the E-repo
feature matrix (`Obsidian/DhaherLabs/_reports/QNA_E_REPO_FEATURE_MATRIX.md`).
It does NOT place orders, does not touch MT5, and does not admit any strategy.
All candidates remain fail-closed until they pass the OOS evidence gate.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

router = APIRouter()

E_FEATURE_SURFACE = [
    {
        "repo": "Vibe-Trading",
        "priority": "P0",
        "surface": "agent API, backtest, shadow evidence",
        "key_files": ["agent/api_server.py", "agent/backtest/binance_shadow_evidence.py"],
        "live_trade": False,
    },
    {
        "repo": "freqtrade",
        "priority": "P0",
        "surface": "exchange adapter, data feed",
        "key_files": ["freqtrade/exchange/binance.py"],
        "live_trade": False,
    },
    {
        "repo": "freqtrade-mcp",
        "priority": "P0",
        "surface": "MCP bridge candidate",
        "key_files": ["freqtrade_mcp.egg-info"],
        "live_trade": False,
    },
    {
        "repo": "kalshi-ai-trading-bot",
        "priority": "P0",
        "surface": "edge, journal, policy",
        "key_files": ["src/agent/edge.py", "src/agent/journal.py", "src/agent/policy.py"],
        "live_trade": False,
    },
    {
        "repo": "trading",
        "priority": "P0",
        "surface": "MT5 config, dashboard",
        "key_files": ["config/mt5_accounts.yaml", "dashboard/AGENTS.md"],
        "live_trade": False,
    },
    {
        "repo": "trading-terminal-main",
        "priority": "P0",
        "surface": "UI endpoint, backtest API",
        "key_files": ["app/api/account/route.ts", "app/api/backtest/route.ts"],
        "live_trade": False,
    },
    {
        "repo": "tradingagents",
        "priority": "P0",
        "surface": "analyst/execution pipeline",
        "key_files": ["tests/test_analyst_execution.py"],
        "live_trade": False,
    },
    {
        "repo": "QuantDinger",
        "priority": "P1",
        "surface": "live execution release gate",
        "key_files": ["backend_api_python/tests/release_gate/test_live_execution_release_gate.py"],
        "live_trade": False,
    },
    {
        "repo": "QuantMuse",
        "priority": "P1",
        "surface": "C++ risk/strategy core",
        "key_files": ["backend/include/risk_manager.hpp", "backend/include/strategy.hpp"],
        "live_trade": False,
    },
    {
        "repo": "RD-Agent",
        "priority": "P1",
        "surface": "data service, orchestration",
        "key_files": ["backend/CMakeLists.txt", "backend/src/main.cpp"],
        "live_trade": False,
    },
    {
        "repo": "astra-quant-agent",
        "priority": "P1",
        "surface": "UI pair list, backend",
        "key_files": ["frontend/public/_declaredPairs.txt", "astra_backend"],
        "live_trade": False,
    },
    {
        "repo": "page-agent",
        "priority": "P1",
        "surface": "UI panel",
        "key_files": ["packages/ui/src/panel/Panel.tsx"],
        "live_trade": False,
    },
    {
        "repo": "pixel-agents",
        "priority": "P1",
        "surface": "E2E panel",
        "key_files": ["e2e/tests/claude/hooks-on/basic.spec.ts"],
        "live_trade": False,
    },
]

@router.get("/e-feature-surface", tags=["E-Feature-Surface"])
async def list_e_feature_surface() -> dict[str, Any]:
    """Return read-only E-repo feature surface candidates.

    Every entry is `live_trade: False`. Admission to QNA trading requires
    separate OOS evidence gate (PF >= 1.30, >= 200 trades, net basis).
    """
    return {
        "surface": E_FEATURE_SURFACE,
        "count": len(E_FEATURE_SURFACE),
        "live_trading": False,
        "note": "read-only candidate surface from E-repo matrix; no broker orders",
    }
