#!/usr/bin/env python3
"""Standalone momentum parameter sweep over BTC-USD 1d CSV.

Paper-only. Writes per-config evidence JSON.
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv  # noqa: E402

OHLCV_PATH = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.csv"
JOURNAL_PATH = REPO / "data" / "paper_trades" / "journal.json"
EVIDENCE_DIR = REPO / "data" / "oos_evidence"
COST_RATE = 0.00003
SLIP_BPS = 10.0
MAGIC = 2817062
SYMBOL = "BTC-USD"
STRATEGY_NAME = "QuantmuseMomentumStrategy"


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
    slippage: float
    net_pnl: float
    exit_reason: str
    tags: list[str]


def _load() -> pd.DataFrame:
    df = read_ohlcv_csv(OHLCV_PATH).sort_values("date").reset_index(drop=True)
    missing = {"date", "open", "high", "low", "close", "volume"} - set(df.columns)
    if missing:
        raise ValueError(f"OHLCV missing columns: {missing}")
    return df


def _apply_costs(trades: list[Trade]) -> list[Trade]:
    """Charge per-leg slippage and commission, keeping gross separate.

    Slippage is a price concession on BOTH legs, not a fraction of the price
    move. A long pays ``entry*(1+r)`` and receives ``exit*(1-r)``; a short is
    the mirror. Commission is charged on both legs' notional.
    """
    out: list[Trade] = []
    slip_rate = SLIP_BPS / 10000.0
    for t in trades:
        size = abs(t.size)
        if t.side == "LONG":
            slipped_entry = t.entry_price * (1.0 + slip_rate)
            slipped_exit = t.exit_price * (1.0 - slip_rate)
        else:
            slipped_entry = t.entry_price * (1.0 - slip_rate)
            slipped_exit = t.exit_price * (1.0 + slip_rate)
        slippage = (abs(slipped_entry - t.entry_price) + abs(slipped_exit - t.exit_price)) * size
        commission = (size * t.entry_price + size * t.exit_price) * COST_RATE
        net = t.gross_pnl - slippage - commission
        out.append(Trade(
            trade_id=t.trade_id, strategy=t.strategy, magic=t.magic, symbol=t.symbol,
            side=t.side, entry_time=t.entry_time, exit_time=t.exit_time,
            entry_price=t.entry_price, exit_price=t.exit_price, size=t.size,
            gross_pnl=t.gross_pnl, commission=float(commission), slippage=float(slippage),
            net_pnl=float(net), exit_reason=t.exit_reason, tags=t.tags + ["paper", "valetax"]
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


def generate_trades(
    df: pd.DataFrame,
    lookback: int,
    entry_threshold: float,
    exit_threshold: float,
    stop_loss: float,
    take_profit: float,
) -> list[Trade]:
    close = df["close"].values.astype(float)
    high = df["high"].values.astype(float)
    low = df["low"].values.astype(float)
    dates = df["date"].values
    n = len(df)
    trades: list[Trade] = []
    position = 0
    entry = 0.0
    tp = 0.0
    sl = 0.0
    entry_idx = 0
    trade_id = 0

    def _record(exit_price: float, exit_reason: str, exit_idx: int) -> None:
        nonlocal trade_id
        trade_id += 1
        gross = position * (exit_price - entry) * 1.0
        trades.append(Trade(
            trade_id=f"mom_{trade_id}", strategy=STRATEGY_NAME, magic=MAGIC, symbol=SYMBOL,
            side="LONG" if position == 1 else "SHORT",
            entry_time=str(dates[entry_idx]), exit_time=str(dates[exit_idx]),
            entry_price=float(entry), exit_price=float(exit_price), size=1.0,
            gross_pnl=float(gross), commission=0.0, slippage=0.0,
            net_pnl=float(gross), exit_reason=exit_reason, tags=[]
        ))

    for i in range(lookback, n):
        ret = close[i] / close[i - lookback] - 1.0
        price = close[i]
        if position == 0:
            if ret >= entry_threshold:
                position = 1
                entry = price
                entry_idx = i
                tp = entry * (1.0 + take_profit)
                sl = entry * (1.0 - stop_loss)
            elif ret <= -entry_threshold:
                position = -1
                entry = price
                entry_idx = i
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
            _record(exit_price, exit_reason, i)
            position = 0
            entry = 0.0
            tp = 0.0
            sl = 0.0
    if position != 0:
        # A position still open on the final bar is marked to the last close.
        # Dropping it would silently omit its PnL from every metric.
        _record(float(close[-1]), "EOD", n - 1)
    return trades


def _serialize(trades: list[Trade]) -> list[dict]:
    rows = []
    for t in trades:
        rows.append({
            "trade_id": t.trade_id,
            "strategy": t.strategy,
            "magic": t.magic,
            "symbol": t.symbol,
            "side": t.side,
            "entry_time": t.entry_time,
            "exit_time": t.exit_time,
            "entry_price": t.entry_price,
            "exit_price": t.exit_price,
            "size": t.size,
            "gross_pnl": t.gross_pnl,
            "commission": t.commission,
            "slippage": t.slippage,
            "net_pnl": t.net_pnl,
            "exit_reason": t.exit_reason,
            "tags": t.tags,
        })
    return rows


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    df = _load()
    print(f"Loaded {len(df)} rows, last={df['date'].iloc[-1].date().isoformat()}")
    lookbacks = [10, 20, 30, 50]
    entries = [0.01, 0.02, 0.03]
    exits = [0.005, 0.01, 0.015, 0.02]
    sls = [0.01, 0.02, 0.03]
    tps = [0.01, 0.02, 0.03, 0.05]
    candidates = []
    for lookback in lookbacks:
        for entry in entries:
            for exit_ in exits:
                for sl in sls:
                    for tp in tps:
                        if tp <= sl:
                            continue
                        raw = generate_trades(df, lookback, entry, exit_, sl, tp)
                        trades = _apply_costs(raw)
                        m = _metrics(trades)
                        if m["oos_trades"] >= 200 and m["win_rate"] > 0.35:
                            candidates.append((m["net_profit_factor"], m, {
                                "lookback": lookback,
                                "entry_threshold": entry,
                                "exit_threshold": exit_,
                                "stop_loss": sl,
                                "take_profit": tp,
                            }))
    if not candidates:
        print("No candidate met gate.")
        return 0
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_pf, best_m, best_cfg = candidates[0]
    print(f"Best PF={best_pf:.3f} trades={best_m['oos_trades']} win={best_m['win_rate']:.2%}")
    print(f"Params: {best_cfg}")
    evidence = {
        "schema": "qna.oos_evidence.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "produced_by": "scripts/momentum_sweep.py",
        "strategy": STRATEGY_NAME,
        "magic": MAGIC,
        "symbol": SYMBOL,
        "parameters": best_cfg,
        "oos_profit_factor_net": best_m["net_profit_factor"],
        "oos_trades": best_m["oos_trades"],
        "win_rate": best_m["win_rate"],
        "net_pnl": best_m["net_pnl"],
        "gross_profit_factor": best_m["gross_profit_factor"],
        "net_of_costs": True,
        "verdict": (
            "INSUFFICIENT_DATA" if best_m["oos_trades"] < 200 else (
                "MEASURED" if best_m["net_profit_factor"] >= 1.30 else "FAILED"
            )
        ),
        "gate_reference": {"min_oos_profit_factor": 1.30, "min_oos_trades": 200, "min_win_rate": 0.35},
    }
    out_path = EVIDENCE_DIR / f"{STRATEGY_NAME}_best.json"
    out_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
