#!/usr/bin/env python3
"""Measure OOS evidence for momentum strategy only (magic 2817062)."""
from __future__ import annotations

import math
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.journal_sync import JOURNAL_DB

MAGIC = 2817062


@dataclass(frozen=True)
class Fold:
    n: int
    wins: int
    losses: int
    win_rate: Optional[float]
    profit_factor: Optional[float]
    net_pnl: float
    avg_win: Optional[float]
    avg_loss: Optional[float]
    payoff_ratio: Optional[float]


def _fold(pnls: list[float]) -> Fold:
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit = sum(wins)
    gross_loss = -sum(losses)
    avg_win = gross_profit / len(wins) if wins else None
    avg_loss = gross_loss / len(losses) if losses else None
    return Fold(
        n=n,
        wins=len(wins),
        losses=len(losses),
        win_rate=(len(wins) / n) if n else None,
        profit_factor=(gross_profit / gross_loss) if gross_loss > 0 else None,
        net_pnl=sum(pnls),
        avg_win=avg_win,
        avg_loss=avg_loss,
        payoff_ratio=(avg_win / avg_loss) if (avg_win and avg_loss) else None,
    )


def _pnls_for_magic(con: sqlite3.Connection, magic: int) -> list[float]:
    rows = con.execute(
        "SELECT pnl, close_time, ticket FROM trades WHERE magic=? AND close_time IS NOT NULL AND pnl IS NOT NULL AND exit_price IS NOT NULL ORDER BY close_time ASC, ticket ASC",
        (magic,),
    ).fetchall()
    return [float(r[0]) for r in rows]


def _max_dd(pnls: list[float]) -> float:
    equity = peak = worst = 0.0
    for p in pnls:
        equity += p
        peak = max(peak, equity)
        worst = min(worst, equity - peak)
    return worst


def _sharpe(pnls: list[float]) -> Optional[float]:
    if len(pnls) < 2:
        return None
    mean = sum(pnls) / len(pnls)
    var = sum((p - mean) ** 2 for p in pnls) / (len(pnls) - 1)
    std = math.sqrt(var)
    if std == 0:
        return None
    return (mean / std) * math.sqrt(365)


def measure_momentum() -> dict[str, Any]:
    con = sqlite3.connect(f"file:{JOURNAL_DB.as_posix()}?mode=ro", uri=True)
    try:
        pnls = _pnls_for_magic(con, MAGIC)
        split = len(pnls) // 2
        in_sample = _fold(pnls[:split])
        out_sample = _fold(pnls[split:])
        return {
            "magic": MAGIC,
            "total_trades": len(pnls),
            "in_sample": in_sample,
            "out_of_sample": out_sample,
            "net_pnl": sum(pnls),
            "max_drawdown": _max_dd(pnls),
            "sharpe": _sharpe(pnls),
        }
    finally:
        con.close()


def _fmt(value: Optional[float], spec: str = ".3f") -> str:
    return "n/a" if value is None or (isinstance(value, float) and math.isnan(value)) else format(value, spec)


def main() -> int:
    m = measure_momentum()
    oos = m["out_of_sample"]
    gate = (
        oos.profit_factor is not None and oos.profit_factor >= 1.30 and
        oos.n >= 200 and
        (oos.win_rate is not None and oos.win_rate > 0.35)
    )
    print("Momentum OOS Evidence")
    print(f"  magic: {m['magic']}")
    print(f"  total_trades: {m['total_trades']}")
    print(f"  oos_trades: {oos.n}")
    print(f"  oos_profit_factor: {_fmt(oos.profit_factor)}")
    print(f"  oos_win_rate: {_fmt(oos.win_rate, '.2%')}")
    print(f"  net_pnl: {_fmt(m['net_pnl'], '.2f')}")
    print(f"  max_drawdown: {_fmt(m['max_drawdown'], '.2f')}")
    print(f"  sharpe: {_fmt(m['sharpe'])}")
    print(f"  gate: {'PASS' if gate else 'FAIL'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
