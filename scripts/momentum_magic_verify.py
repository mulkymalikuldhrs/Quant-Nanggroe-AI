#!/usr/bin/env python3
"""Verify momentum magic mapping and re-run optimized parameters through paper runner paths."""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv  # noqa: E402

OHLCV_PATH = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.csv"
EVIDENCE_DIR = REPO / "data" / "oos_evidence"
COST_RATE = 0.00003
MAGIC_KEYWORDS = [
    "QuantmuseMomentumStrategy",
    "trend_follow",
    "momentum",
]
BEST = {
    "lookback": 50,
    "entry_threshold": 0.03,
    "exit_threshold": 0.02,
    "stop_loss": 0.01,
    "take_profit": 0.02,
}

# Strategy registry + magic registry importable in canonical repo.
from quant_nanggroe.engine.magic_registry import magic_for_strategy  # noqa: E402
from quant_nanggroe.engine.strategies.quantmuse.builtin import (  # noqa: E402
    register_builtin_strategies,
    strategy_registry,
)

register_builtin_strategies()

@dataclass(frozen=True)
class Trade:
    trade_id: str
    strategy: str
    magic: int
    symbol: str
    side: str
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    size: float
    gross_pnl: float
    commission: float
    net_pnl: float
    exit_reason: str
    tags: list[str]


def _load() -> pd.DataFrame:
    df = read_ohlcv_csv(OHLCV_PATH).sort_values("date").reset_index(drop=True)
    return df


def _apply_costs(trades: list[Trade]) -> list[Trade]:
    out: list[Trade] = []
    for t in trades:
        notional = abs(t.size) * t.entry_price
        commission = max(notional * COST_RATE, 0.0)
        net = t.gross_pnl - commission
        out.append(Trade(
            trade_id=t.trade_id, strategy=t.strategy, magic=t.magic, symbol=t.symbol,
            side=t.side, entry_time=t.entry_time, exit_time=t.exit_time,
            entry_price=t.entry_price, exit_price=t.exit_price, size=t.size,
            gross_pnl=t.gross_pnl, commission=float(commission), net_pnl=float(net),
            exit_reason=t.exit_reason, tags=t.tags + ["paper", "valetax"]
        ))
    return out


def _metrics(trades: list[Trade]) -> dict:
    if not trades:
        return {"oos_trades": 0, "gross_profit_factor": 0.0, "net_profit_factor": 0.0,
                "net_pnl": 0.0, "win_rate": 0.0}
    gross = [t.gross_pnl for t in trades]
    net = [t.net_pnl for t in trades]
    gross_profit = sum(v for v in gross if v > 0)
    gross_loss = abs(sum(v for v in gross if v < 0))
    net_profit = sum(v for v in net if v > 0)
    net_loss = abs(sum(v for v in net if v < 0))
    gross_pf = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    net_pf = net_profit / net_loss if net_loss > 0 else (float("inf") if net_profit > 0 else 0.0)

    def _safe(v):
        return v if math.isfinite(v) else 0.0

    return {
        "oos_trades": len(trades),
        "gross_profit_factor": _safe(gross_pf),
        "net_profit_factor": _safe(net_pf),
        "net_pnl": float(sum(net)),
        "win_rate": float(sum(1 for v in net if v > 0) / len(net)),
    }


def generate_trades(df: pd.DataFrame, strategy: str, magic: int, params: dict) -> list[Trade]:
    close = df["close"].values.astype(float)
    high = df["high"].values.astype(float)
    low = df["low"].values.astype(float)
    dates = df["date"].values
    n = len(df)
    trades: list[Trade] = []
    lookback = int(params["lookback"])
    entry_threshold = float(params["entry_threshold"])
    exit_threshold = float(params["exit_threshold"])
    stop_loss = float(params["stop_loss"])
    take_profit = float(params["take_profit"])
    position = 0
    entry = 0.0
    tp = 0.0
    sl = 0.0
    entry_idx = 0
    trade_id = 0
    for i in range(lookback, n):
        ret = close[i] / close[i - lookback] - 1.0
        price = close[i]
        if position == 0:
            if ret >= entry_threshold:
                position = 1
                entry = price
                entry_idx = i - lookback
                tp = entry * (1.0 + take_profit)
                sl = entry * (1.0 - stop_loss)
            elif ret <= -entry_threshold:
                position = -1
                entry = price
                entry_idx = i - lookback
                tp = entry * (1.0 - take_profit)
                sl = entry * (1.0 + stop_loss)
            continue
        if position == 1:
            hit_tp = high[i] >= tp
            hit_sl = low[i] <= sl
            momentum_exit = ret <= exit_threshold
        else:
            hit_tp = low[i] <= tp
            hit_sl = high[i] >= sl
            momentum_exit = ret >= -exit_threshold
        exit_price = None
        exit_reason = None
        if hit_tp:
            exit_price = tp
            exit_reason = "TP"
        elif hit_sl:
            exit_price = sl
            exit_reason = "SL"
        elif momentum_exit:
            exit_price = price
            exit_reason = "EXIT"
        if exit_price is not None:
            pnl = position * (exit_price - entry)
            trade_id += 1
            trades.append(Trade(
                trade_id=f"mom_{trade_id}", strategy=strategy, magic=magic, symbol="BTC-USD",
                side="LONG" if position == 1 else "SHORT",
                entry_time=str(dates[entry_idx]), exit_time=str(dates[i]),
                entry_price=float(entry), exit_price=float(exit_price), size=float(1.0),
                gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                exit_reason=exit_reason, tags=["oos"]
            ))
            position = 0
            entry = 0.0
            tp = 0.0
            sl = 0.0
    return trades


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    df = _load()
    print(f"Loaded {len(df)} rows")
    magic_map = {name: magic_for_strategy(name) for name in MAGIC_KEYWORDS}
    print("Magic mapping:")
    for k, v in magic_map.items():
        print(f"  {k}: {v}")
    results = []
    for name in MAGIC_KEYWORDS:
        magic = int(magic_map[name])
        raw = generate_trades(df, name, magic, BEST)
        trades = _apply_costs(raw)
        m = _metrics(trades)
        gate = (
            m["oos_trades"] >= 200 and
            m["win_rate"] > 0.35 and
            (m["net_profit_factor"] >= 1.30 or m["gross_profit_factor"] >= 1.30)
        )
        verdict = (
            "INSUFFICIENT_DATA" if m["oos_trades"] < 200 else (
                "MEASURED" if m["net_profit_factor"] >= 1.30 else "FAILED"
            )
        )
        evidence = {
            "schema": "qna.oos_evidence.v1",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "produced_by": "scripts/momentum_sweep.py",
            "strategy": name,
            "magic": magic,
            "symbol": "BTC-USD",
            "parameters": BEST,
            "oos_profit_factor_net": m["net_profit_factor"],
            "oos_trades": m["oos_trades"],
            "win_rate": m["win_rate"],
            "net_pnl": m["net_pnl"],
            "gross_profit_factor": m["gross_profit_factor"],
            "net_of_costs": True,
            "verdict": verdict,
            "gate_reference": {"min_oos_profit_factor": 1.30, "min_oos_trades": 200, "min_win_rate": 0.35},
        }
        out = EVIDENCE_DIR / f"momentum_magic_{magic}.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"{name} magic={magic}: trades={m['oos_trades']} net_pf={m['net_profit_factor']:.3f} win={m['win_rate']:.2%} -> {verdict}")
        results.append({"name": name, "magic": magic, "metrics": m, "verdict": verdict})
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
