"""Fail-closed adapter for E-repo feature surface candidates.

Exposes E-repo candidates to QNA strategy/core without admitting any strategy.
Admission is governed by data/trading_permission.json (currently empty/admit 0).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent.parent
PERMISSION_PATH = REPO / "data" / "trading_permission.json"


def admitted_strategies() -> list[str]:
    """Return currently admitted strategy names. Empty/fail-closed by default."""
    try:
        data = json.loads(PERMISSION_PATH.read_text(encoding="utf-8"))
        return list((data.get("strategies") or {}).keys())
    except Exception:
        return []


def e_feature_candidates() -> list[dict[str, Any]]:
    return [
        {"repo": "Vibe-Trading", "priority": "P0", "admitted": False},
        {"repo": "freqtrade", "priority": "P0", "admitted": False},
        {"repo": "freqtrade-mcp", "priority": "P0", "admitted": False},
        {"repo": "kalshi-ai-trading-bot", "priority": "P0", "admitted": False},
        {"repo": "trading", "priority": "P0", "admitted": False},
        {"repo": "trading-terminal-main", "priority": "P0", "admitted": False},
        {"repo": "tradingagents", "priority": "P0", "admitted": False},
        {"repo": "QuantDinger", "priority": "P1", "admitted": False},
        {"repo": "QuantMuse", "priority": "P1", "admitted": False},
        {"repo": "RD-Agent", "priority": "P1", "admitted": False},
        {"repo": "astra-quant-agent", "priority": "P1", "admitted": False},
        {"repo": "page-agent", "priority": "P1", "admitted": False},
        {"repo": "pixel-agents", "priority": "P1", "admitted": False},
    ]


def is_admitted(name: str) -> bool:
    return name in admitted_strategies()
