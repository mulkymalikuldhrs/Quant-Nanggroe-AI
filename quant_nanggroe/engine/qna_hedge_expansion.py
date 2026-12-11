"""Hedge Fund Expansion Module for QNA."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

@dataclass
class StratAlloc:
    name: str; weight: float = 0.0; risk_budget: float = 0.02
    current_pnl: float = 0.0; sharpe_30d: float = 0.0; active: bool = True

@dataclass
class PortfolioAlloc:
    total_capital: float = 1000000; strategies: list = field(default_factory=list)
    total_risk: float = 0.0; cash_reserve: float = 0.1

class HedgeExpansion:
    """Advanced hedge fund portfolio management."""
    def __init__(self, total_capital=1000000):
        self.total_capital = total_capital
        self.allocations: list[StratAlloc] = []
        self.cash_reserve = 0.1; self.risk_budget_total = 0.06
    def add_strategy(self, name: str, weight=0.1, risk_budget=0.02):
        self.allocations.append(StratAlloc(name=name, weight=weight, risk_budget=risk_budget))
    def kelly_fraction(self, win_rate: float, avg_win: float, avg_loss: float) -> float:
        if avg_loss == 0: return 0.0
        b = avg_win / abs(avg_loss)
        kelly = (win_rate * b - (1 - win_rate)) / b if b > 0 else 0.0
        return min(kelly * 0.25, self.risk_budget_total)
    def risk_parity(self, vols: dict) -> dict:
        inv = {k: 1/v for k, v in vols.items() if v > 0}
        t = sum(inv.values())
        return {k: v/t for k, v in inv.items()}
    def regime_adaptive(self, regime: str) -> dict:
        base = {s.name: s.weight for s in self.allocations}
        mult = {"trending": 1.3, "mean_reverting": 1.2, "volatile": 0.7, "crisis": 0.3}.get(regime, 1.0)
        return {k: v * mult for k, v in base.items()}
    def rebalance(self, perf: dict) -> dict:
        total = 0
        for alloc in self.allocations:
            p = perf.get(alloc.name, {})
            score = p.get("sharpe", 0) * 2 - abs(p.get("drawdown", 0)) * 3 + p.get("pnl", 0) * 0.1
            alloc.weight = max(score, 0.01)
            total += alloc.weight
        return {a.name: a.weight / total for a in self.allocations} if total > 0 else {}
_hf: HedgeExpansion | None = None
def get_hedge(capital=1000000):
    global _hf
    if _hf is None: _hf = HedgeExpansion(capital)
    return _hf
