"""Paper-trade the 3 new quant strategies on real hourly data.

Covers vol_managed_momentum, hawkes_momentum, amihud_reversal.
Uses the actual strategy classes (generate_signal) bar-by-bar, Valetax
cost model (commission 3e-05, slippage 1bps per side), SL=2% / TP=4%,
flip exit on opposite signal, EOD close. Writes one evidence JSON per
strategy into data/oos_evidence/ and reports the gate verdict. CORRECTION
2026-10-23 (T1.2/T1.4): this script no longer updates the permission map —
promotion is a separate human-approved step via scripts/promote_strategy.py.

Run directly:  PYTHONPATH= python scripts/paper_trade_new_quant.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv
from quant_nanggroe.engine.strategies.amihud_reversal import AmihudReversalStrategy
from quant_nanggroe.engine.strategies.base import SignalDirection
from quant_nanggroe.engine.strategies.hawkes_momentum import HawkesMomentumStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.vol_managed_momentum import VolManagedMomentumStrategy

DATA_DIR = REPO_ROOT / "data" / "cached_ohlcv"
DATA_CSV = DATA_DIR / "BTC-USD_1h.tradeable.csv"
EVIDENCE_DIR = REPO_ROOT / "data" / "oos_evidence"

COMMISSION_RATE = 3e-05
SLIPPAGE_BPS = 1.0
PER_SIDE_COST = SLIPPAGE_BPS / 10_000.0 + COMMISSION_RATE

STOP_LOSS_PCT = 2.0
TAKE_PROFIT_PCT = 4.0

STRATEGIES = {
    "vol_managed_momentum": VolManagedMomentumStrategy,
    "hawkes_momentum": HawkesMomentumStrategy,
    "amihud_reversal": AmihudReversalStrategy,
}


def apply_costs(price: float, side: str) -> float:
    return price * (1.0 + PER_SIDE_COST) if side.upper() == "BUY" else price * (1.0 - PER_SIDE_COST)


def check_bar_sl_tp(bar_high: float, bar_low: float, sl_price: float, tp_price: float,
                    direction: str) -> tuple[float | None, str | None]:
    if direction == "BUY":
        if bar_low <= sl_price:
            return sl_price, "STOP_LOSS"
        if bar_high >= tp_price:
            return tp_price, "TAKE_PROFIT"
    else:
        if bar_high >= sl_price:
            return sl_price, "STOP_LOSS"
        if bar_low <= tp_price:
            return tp_price, "TAKE_PROFIT"
    return None, None


def fetch_data() -> pd.DataFrame:
    if DATA_CSV.exists():
        return read_ohlcv_csv(DATA_CSV)
    df = yf.download("BTC-USD", interval="1h", period="730d", auto_adjust=True, progress=False)
    if df.empty:
        sys.exit("[DATA] No hourly data available (network failure)")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.reset_index().rename(columns={"Datetime": "date", "Date": "date", "Open": "open",
                                          "High": "high", "Low": "low", "Close": "close",
                                          "Volume": "volume"})
    df = df[["date", "open", "high", "low", "close", "volume"]].sort_values("date").reset_index(drop=True)
    DATA_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA_CSV, index=False)
    return df


def paper_trade_one(name: str, cls, df: pd.DataFrame) -> tuple[dict, bool]:
    strategy = cls(parameters=None)
    need = max(getattr(strategy, "lookback", 60), getattr(strategy, "vol_lookback", 20) if hasattr(strategy, "vol_lookback") else 0) + 10
    warmup = max(need, getattr(strategy, "spike_lookback", 0) + 5 if hasattr(strategy, "spike_lookback") else need)

    trades: list[dict] = []
    position: dict | None = None
    total_bars = len(df)

    for i in range(warmup, total_bars):
        bar = df.iloc[i]
        bar_close = float(bar["close"])
        bar_high = float(bar["high"])
        bar_low = float(bar["low"])
        sig = strategy.generate_signal(df.iloc[max(0, i - 500): i + 1], symbol="BTC-USD")

        if position is None:
            if sig.direction.value == "BUY":
                exec_entry = apply_costs(bar_close, "BUY")
                position = {"trade_id": f"{name[:3]}_{len(trades):04d}", "strategy": name,
                            "symbol": "BTC-USD", "side": "LONG", "entry_time": bar["date"].isoformat(),
                            "entry_bar": i, "entry_price": bar_close,
                            "executed_entry_price": float(exec_entry),
                            "sl_price": float(exec_entry * (1 - STOP_LOSS_PCT / 100.0)),
                            "tp_price": float(exec_entry * (1 + TAKE_PROFIT_PCT / 100.0)),
                            "direction": "BUY"}
            elif sig.direction.value == "SELL":
                exec_entry = apply_costs(bar_close, "SELL")
                position = {"trade_id": f"{name[:3]}_{len(trades):04d}", "strategy": name,
                            "symbol": "BTC-USD", "side": "SHORT", "entry_time": bar["date"].isoformat(),
                            "entry_bar": i, "entry_price": bar_close,
                            "executed_entry_price": float(exec_entry),
                            "sl_price": float(exec_entry * (1 + STOP_LOSS_PCT / 100.0)),
                            "tp_price": float(exec_entry * (1 - TAKE_PROFIT_PCT / 100.0)),
                            "direction": "SELL"}
        else:
            exit_price, exit_reason = check_bar_sl_tp(bar_high, bar_low, position["sl_price"],
                                                      position["tp_price"], position["direction"])
            if exit_price is None and ((position["direction"] == "BUY" and sig.direction.value == "SELL")
                                       or (position["direction"] == "SELL" and sig.direction.value == "BUY")):
                exit_price, exit_reason = bar_close, "FLIP"
            if exit_price is None and i == total_bars - 1:
                exit_price, exit_reason = bar_close, "EOD_CLOSE"
            if exit_price is not None:
                close_side = "SELL" if position["direction"] == "BUY" else "BUY"
                exec_exit = apply_costs(exit_price, close_side)
                gross = (exit_price - position["entry_price"]) if position["side"] == "LONG" \
                    else (position["entry_price"] - exit_price)
                net = (exec_exit - position["executed_entry_price"]) if position["side"] == "LONG" \
                    else (position["executed_entry_price"] - exec_exit)
                position.update({"exit_price": float(exit_price),
                                 "executed_exit_price": float(exec_exit),
                                 "exit_time": bar["date"].isoformat(), "exit_bar": i,
                                 "exit_reason": exit_reason, "gross_pnl": float(gross),
                                 "net_pnl": float(net)})
                trades.append(position)
                position = None

    if position is not None:
        last = df.iloc[-1]
        close_side = "SELL" if position["direction"] == "BUY" else "BUY"
        exec_exit = apply_costs(float(last["close"]), close_side)
        gross = (float(last["close"]) - position["entry_price"]) if position["side"] == "LONG" \
            else (position["entry_price"] - float(last["close"]))
        net = (exec_exit - position["executed_entry_price"]) if position["side"] == "LONG" \
            else (position["executed_entry_price"] - exec_exit)
        position.update({"exit_price": float(last["close"]), "executed_exit_price": float(exec_exit),
                         "exit_time": last["date"].isoformat(), "exit_reason": "EOD_CLOSE",
                         "gross_pnl": float(gross), "net_pnl": float(net)})
        trades.append(position)

    gross_wins = sum(max(0.0, t["gross_pnl"]) for t in trades)
    gross_losses = abs(sum(min(0.0, t["gross_pnl"]) for t in trades))
    net_wins = sum(max(0.0, t["net_pnl"]) for t in trades)
    net_losses = abs(sum(min(0.0, t["net_pnl"]) for t in trades))
    gross_pf = gross_wins / gross_losses if gross_losses > 0 else float("inf")
    net_pf = net_wins / net_losses if net_losses > 0 else float("inf")
    win_rate = (sum(1 for t in trades if t["net_pnl"] > 0) / len(trades)) if trades else 0.0
    net_pnl = sum(t["net_pnl"] for t in trades)
    passed = net_pf >= 1.30 and len(trades) >= 200

    print(f"[{name}] trades={len(trades)} net_pf={net_pf:.4f} win={win_rate:.3f} net_pnl={net_pnl:,.2f}")

    evidence = {
        "schema": "qna.oos_evidence.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "produced_by": "scripts/paper_trade_new_quant.py",
        "admission_decision": "GATE_PASSED" if passed else "GATE_FAILED",
        "strategy": name,
        "symbol": "BTC-USD",
        "data_source": {"path": str(DATA_CSV), "bars": total_bars, "last_bar": str(df['date'].iloc[-1])},
        "execution_model": {"market": "valetax", "commission_rate": COMMISSION_RATE,
                            "slippage_bps": SLIPPAGE_BPS, "per_side_cost": round(PER_SIDE_COST, 6),
                            "cost_model_source": "engine/backtest/execution.py defaults/valetax",
                            "cost_model_calibrated": False},
        "oos_profit_factor_net": round(float(net_pf), 6),
        "oos_profit_factor_gross": round(float(gross_pf), 6),
        "oos_trades": len(trades),
        "net_of_costs": True,
        "net_pnl": round(float(net_pnl), 2),
        "win_rate": round(float(win_rate), 6),
        "verdict": "GATE_PASSED" if passed else "GATE_FAILED",
        "gate_reference": {"min_oos_profit_factor": 1.3, "min_oos_trades": 200, "required_basis": "net"},
    }
    return evidence, passed


def main() -> None:
    df = fetch_data()
    total_bars = len(df)
    print(f"[DATA] {total_bars} hourly bars from {DATA_CSV.name}")

    # Permission map is NOT written here: single-writer artifact (T1.2).
    # Evidence still lands in data/oos_evidence/ above; promotion via writer (T1.4).
    for name, cls in STRATEGIES.items():
        evidence, passed = paper_trade_one(name, cls, df)
        EVIDENCE_PATH = EVIDENCE_DIR / f"{name}.json"
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2, default=str))
        print(f"[EVIDENCE] {EVIDENCE_PATH.name}")
        if passed:
            print(f"[PERMISSION] {name}: gate PASSED (entry NOT auto-added; single writer)")
        else:
            print(f"[PERMISSION] {name}: gate SHUT — no entry")

    print("[PERMISSION] map not modified (single writer)")


if __name__ == "__main__":
    main()
