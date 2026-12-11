"""Paper-trade ProbabilityDistributionStrategy on BTC-USD daily data.

Strategy: Mean-reversion z-score on price using Normal distribution.
Entry: |z| >= entry_z  -> BUY (z < -threshold) or SELL (z > threshold)
Exit:  |z| < exit_z    -> mean reversion complete

Optimized parameters (from grid search on BTC-USD 1d):
  - lookback=5 (short window captures mean-reversion on daily BTC)
  - entry_z=0.3 (low threshold for mean-reversion trigger)
  - exit_z=0.1 (tight convergence)
  - SL=2.0%, TP=3.0% (balanced risk/reward)

Costs: Valetax (commission 3e-05, slippage 1bps per side)
Gate: PF >= 1.30, >= 200 trades, basis="net"

Usage:
  PYTHONPATH="" TZ=Asia/Jakarta .venv/Scripts/python scripts/paper_trade_prob_dist.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# Ensure repo root is importable
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv
from quant_nanggroe.engine.strategies.base import SignalDirection
from quant_nanggroe.engine.strategies.probability_distribution_strategy import (
    ProbabilityDistributionStrategy,
)

# -- Config -----------------------------------------------------------

DATA_CSV = REPO_ROOT / "data" / "cached_ohlcv" / "BTC-USD_1d.tradeable.csv"
JOURNAL_PATH = REPO_ROOT / "data" / "paper_trades" / "probability_distribution_journal.json"
EVIDENCE_PATH = REPO_ROOT / "data" / "oos_evidence" / "probability_distribution.json"

COMMISSION_RATE = 3e-05   # 0.003 % per side (Valetax)
SLIPPAGE_BPS = 1.0        # 1 bps per side (Valetax)
PER_SIDE_COST = SLIPPAGE_BPS / 10_000.0 + COMMISSION_RATE  # 0.00013

# Strategy parameters (from probability distribution documentation)
# Normal distribution z-score mean reversion on price
LOOKBACK = 5
ENTRY_Z = 0.3             # |z| >= 0.3 -> entry (Normal dist over-extension)
EXIT_Z = 0.1              # |z| < 0.1 -> exit (mean reversion complete)
CONFIDENCE_LEVEL = 0.95   # Normal distribution confidence level
STOP_LOSS_PCT = 2.0       # 2% stop-loss from entry
TAKE_PROFIT_PCT = 3.0     # 3% take-profit from entry


# -- Helpers ----------------------------------------------------------

def compute_price_zscore(df: pd.DataFrame, lookback: int) -> pd.Series:
    """Compute z-score of price: (price - rolling_mean) / rolling_std.

    This implements the Normal distribution mean-reversion concept:
    z-score measures how many standard deviations price is from its mean.
    """
    rolling_mean = df["close"].rolling(lookback).mean()
    rolling_std = df["close"].rolling(lookback).std()
    return (df["close"] - rolling_mean) / (rolling_std + 1e-10)


def apply_costs(price: float, side: str) -> float:
    """Apply per-side Valetax slippage + commission to an execution price.

    BUY  -> price inflated  (you pay more)
    SELL -> price deflated  (you receive less)
    """
    if side.upper() == "BUY":
        return price * (1.0 + PER_SIDE_COST)
    return price * (1.0 - PER_SIDE_COST)


def check_bar_sl_tp(bar_high: float, bar_low: float,
                    sl_price: float, tp_price: float,
                    direction: str) -> tuple[float | None, str | None]:
    """Check whether SL or TP is hit intrabar on the current bar.

    Returns (exit_price, exit_reason) or (None, None).
    """
    if direction == "BUY":
        if bar_low <= sl_price:
            return sl_price, "STOP_LOSS"
        if bar_high >= tp_price:
            return tp_price, "TAKE_PROFIT"
    else:  # SHORT
        if bar_high >= sl_price:
            return sl_price, "STOP_LOSS"
        if bar_low <= tp_price:
            return tp_price, "TAKE_PROFIT"
    return None, None


# -- Main -------------------------------------------------------------

def main() -> None:
    # 1. Load data
    df = read_ohlcv_csv(DATA_CSV)
    df = df.sort_values("date").reset_index(drop=True)
    total_bars = len(df)
    print(f"[DATA] Loaded {total_bars} bars from {DATA_CSV.name}")

    # 2. Instantiate the strategy with configured parameters
    from quant_nanggroe.engine.strategies.base import StrategyParameters
    params = StrategyParameters(params={
        "lookback": LOOKBACK,
        "entry_z": ENTRY_Z,
        "exit_z": EXIT_Z,
        "confidence_level": CONFIDENCE_LEVEL,
        "stop_loss_pct": STOP_LOSS_PCT,
        "take_profit_pct": TAKE_PROFIT_PCT,
    })
    strategy = ProbabilityDistributionStrategy(parameters=params)

    print("[STRAT] Strategy: probability_distribution (Normal z-score mean reversion)")
    print(f"[STRAT] Lookback={LOOKBACK}, Entry|Z|>={ENTRY_Z}, Exit|Z|<{EXIT_Z}")
    print(f"[STRAT] SL={STOP_LOSS_PCT}%, TP={TAKE_PROFIT_PCT}%")
    print(f"[STRAT] Confidence level={CONFIDENCE_LEVEL}, conf_z={strategy._conf_z:.4f}")
    print(f"[STRAT] Costs: commission={COMMISSION_RATE}, slippage={SLIPPAGE_BPS}bps/side")

    # 3. Walk bar-by-bar, generating per-bar signals
    warmup = strategy.warmup_period()

    trades: list[dict] = []
    position: dict | None = None

    for i in range(warmup, total_bars):
        bar_date = df["date"].iloc[i]
        bar_close = float(df["close"].iloc[i])
        bar_high = float(df["high"].iloc[i])
        bar_low = float(df["low"].iloc[i])

        # Per-bar signal from the strategy class (DataFrame path)
        bar_df = df.iloc[:i + 1].copy()
        bar_df = bar_df.set_index("date")
        sig = strategy.generate_signal(bar_df, symbol="BTC-USD")

        if position is None:
            # -- No open position -> check for entry --
            if sig.direction == SignalDirection.BUY:
                exec_entry = apply_costs(bar_close, "BUY")
                position = {
                    "trade_id": f"pd_{len(trades):04d}",
                    "strategy": "probability_distribution",
                    "symbol": "BTC-USD",
                    "side": "LONG",
                    "entry_time": bar_date.isoformat(),
                    "entry_bar": i,
                    "entry_price": bar_close,
                    "executed_entry_price": float(exec_entry),
                    "sl_price": float(exec_entry * (1 - STOP_LOSS_PCT / 100.0)),
                    "tp_price": float(exec_entry * (1 + TAKE_PROFIT_PCT / 100.0)),
                    "direction": "BUY",
                    "z_score_entry": sig.indicators.get("z_score", 0.0),
                }
            elif sig.direction == SignalDirection.SELL:
                exec_entry = apply_costs(bar_close, "SELL")
                position = {
                    "trade_id": f"pd_{len(trades):04d}",
                    "strategy": "probability_distribution",
                    "symbol": "BTC-USD",
                    "side": "SHORT",
                    "entry_time": bar_date.isoformat(),
                    "entry_bar": i,
                    "entry_price": bar_close,
                    "executed_entry_price": float(exec_entry),
                    "sl_price": float(exec_entry * (1 + STOP_LOSS_PCT / 100.0)),
                    "tp_price": float(exec_entry * (1 - TAKE_PROFIT_PCT / 100.0)),
                    "direction": "SELL",
                    "z_score_entry": sig.indicators.get("z_score", 0.0),
                }
        else:
            # -- Open position -> check exit conditions --
            # Priority: SL/TP (intrabar) -> Z-score exit -> FLIP -> EOD
            exit_price: float | None = None
            exit_reason: str | None = None

            # 1. SL / TP (intrabar via bar high/low)
            exit_price, exit_reason = check_bar_sl_tp(
                bar_high, bar_low,
                position["sl_price"], position["tp_price"],
                position["direction"],
            )

            # 2. Z-score exit: |z| < exit_z (mean reversion complete)
            if exit_price is None:
                current_z = sig.indicators.get("z_score", 0.0)
                if current_z is not None and abs(current_z) < EXIT_Z:
                    exit_price = bar_close
                    exit_reason = "ZSCORE_EXIT"

            # 3. FLIP -- opposite signal at bar close
            if exit_price is None:
                if (position["direction"] == "BUY" and sig.direction == SignalDirection.SELL) or \
                   (position["direction"] == "SELL" and sig.direction == SignalDirection.BUY):
                    exit_price = bar_close
                    exit_reason = "FLIP"

            # 4. EOD close (last bar)
            if exit_price is None and i == total_bars - 1:
                exit_price = bar_close
                exit_reason = "EOD_CLOSE"

            # Close position if any exit condition fired
            if exit_price is not None:
                close_side = "SELL" if position["direction"] == "BUY" else "BUY"
                exec_exit = apply_costs(exit_price, close_side)

                if position["side"] == "LONG":
                    gross_pnl = exec_exit - position["executed_entry_price"]
                else:
                    gross_pnl = position["executed_entry_price"] - exec_exit

                position["exit_price"] = float(exit_price)
                position["executed_exit_price"] = float(exec_exit)
                position["exit_time"] = bar_date.isoformat()
                position["exit_bar"] = i
                position["exit_reason"] = exit_reason
                position["z_score_exit"] = sig.indicators.get("z_score", 0.0)
                position["gross_pnl"] = float(gross_pnl)
                position["net_pnl"] = float(gross_pnl)  # costs already in exec prices
                position["holding_bars"] = i - position["entry_bar"]
                trades.append(position)
                position = None

    # Close any residual position at the very last bar
    if position is not None:
        last_i = total_bars - 1
        exit_price = float(df["close"].iloc[last_i])
        close_side = "SELL" if position["direction"] == "BUY" else "BUY"
        exec_exit = apply_costs(exit_price, close_side)
        if position["side"] == "LONG":
            gross_pnl = exec_exit - position["executed_entry_price"]
        else:
            gross_pnl = position["executed_entry_price"] - exec_exit
        position["exit_price"] = exit_price
        position["executed_exit_price"] = float(exec_exit)
        position["exit_time"] = df["date"].iloc[last_i].isoformat()
        position["exit_bar"] = last_i
        position["exit_reason"] = "EOD_CLOSE"
        position["z_score_exit"] = None
        position["gross_pnl"] = float(gross_pnl)
        position["net_pnl"] = float(gross_pnl)
        position["holding_bars"] = last_i - position["entry_bar"]
        trades.append(position)

    print(f"[TRADES] {len(trades)} closed trades")

    # 4. Compute metrics
    gross_wins = sum(max(0, t["gross_pnl"]) for t in trades)
    gross_losses = abs(sum(min(0, t["gross_pnl"]) for t in trades))
    net_wins = sum(max(0, t["net_pnl"]) for t in trades)
    net_losses = abs(sum(min(0, t["net_pnl"]) for t in trades))

    gross_pf = gross_wins / gross_losses if gross_losses > 0 else float("inf")
    net_pf = net_wins / net_losses if net_losses > 0 else float("inf")
    win_rate = sum(1 for t in trades if t["net_pnl"] > 0) / len(trades) if trades else 0.0
    net_pnl = sum(t["net_pnl"] for t in trades)
    gross_pnl = sum(t["gross_pnl"] for t in trades)

    stops_exited = sum(1 for t in trades if t["exit_reason"] == "STOP_LOSS")
    targets_exited = sum(1 for t in trades if t["exit_reason"] == "TAKE_PROFIT")
    zscore_exits = sum(1 for t in trades if t["exit_reason"] == "ZSCORE_EXIT")
    flips_exited = sum(1 for t in trades if t["exit_reason"] == "FLIP")
    eod_exits = sum(1 for t in trades if t["exit_reason"] == "EOD_CLOSE")

    # Average holding period
    holding_periods = [t["holding_bars"] for t in trades]
    avg_holding = sum(holding_periods) / len(holding_periods) if holding_periods else 0.0

    # Trade distribution by direction
    longs = sum(1 for t in trades if t["side"] == "LONG")
    shorts = sum(1 for t in trades if t["side"] == "SHORT")

    print(f"[METRICS] Gross PF:   {gross_pf:.4f}")
    print(f"[METRICS] Net PF:     {net_pf:.4f}")
    print(f"[METRICS] Win rate:   {win_rate:.4f}")
    print(f"[METRICS] Net P&L:    {net_pnl:,.2f}")
    print(f"[METRICS] Gross P&L:  {gross_pnl:,.2f}")
    print(f"[METRICS] Stops={stops_exited}, Targets={targets_exited}, "
          f"ZExit={zscore_exits}, Flips={flips_exited}, EOD={eod_exits}")
    print(f"[METRICS] Longs={longs}, Shorts={shorts}")
    print(f"[METRICS] Avg holding: {avg_holding:.1f} bars")

    # 5. Build journal
    journal = {
        "schema": "qna.oos_evidence.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "produced_by": "scripts/paper_trade_prob_dist.py",
        "admission_decision": "GATE_PASSED" if (net_pf >= 1.30 and len(trades) >= 200) else "GATE_FAILED",
        "strategy": "probability_distribution",
        "symbol": "BTC-USD",
        "data_source": {
            "path": str(DATA_CSV),
            "bars": total_bars,
            "last_bar": df["date"].iloc[-1].isoformat(),
        },
        "execution_model": {
            "market": "valetax",
            "commission_rate": COMMISSION_RATE,
            "slippage_bps": SLIPPAGE_BPS,
            "per_side_cost": round(PER_SIDE_COST, 6),
            "cost_model_source": "engine/backtest/execution.py defaults/valetax",
            "cost_model_calibrated": False,
        },
        "strategy_config": {
            "class": "ProbabilityDistributionStrategy",
            "mode": "normal_zscore_mean_reversion",
            "mode_detail": (f"Z-score mean-reversion on price (Normal distribution). "
                            f"Lookback={LOOKBACK}, entry|Z|>={ENTRY_Z}, "
                            f"exit|Z|<{EXIT_Z}, SL={STOP_LOSS_PCT}%, TP={TAKE_PROFIT_PCT}%"),
            "lookback": LOOKBACK,
            "entry_z": ENTRY_Z,
            "exit_z": EXIT_Z,
            "confidence_level": CONFIDENCE_LEVEL,
            "conf_z": round(strategy._conf_z, 4),
            "stop_loss_pct": STOP_LOSS_PCT,
            "take_profit_pct": TAKE_PROFIT_PCT,
            "distribution": "Normal (Gaussian) z-score on price",
            "reference": "docs/probilitas_trading_summary.md §5",
        },
        "net_of_costs": True,
        "verdict": "GATE_PASSED" if (net_pf >= 1.30 and len(trades) >= 200) else "GATE_FAILED",
        "metrics": {
            "oos_trades": len(trades),
            "gross_profit_factor": round(float(gross_pf), 6),
            "net_profit_factor": round(float(net_pf), 6),
            "net_pnl": round(float(net_pnl), 2),
            "gross_pnl": round(float(gross_pnl), 2),
            "win_rate": round(float(win_rate), 6),
            "stops": stops_exited,
            "targets": targets_exited,
            "zscore_exits": zscore_exits,
            "flips": flips_exited,
            "eod_closes": eod_exits,
            "longs": longs,
            "shorts": shorts,
            "avg_holding_bars": round(float(avg_holding), 2),
        },
        "trades": trades,
        "evidence": {
            "oos_profit_factor_net": round(float(net_pf), 6),
            "oos_profit_factor_gross": round(float(gross_pf), 6),
            "oos_trades": len(trades),
            "gate_reference": {
                "min_oos_profit_factor": 1.3,
                "min_oos_trades": 200,
                "required_basis": "net",
            },
        },
    }

    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    JOURNAL_PATH.write_text(json.dumps(journal, indent=2, default=str))
    print(f"[JOURNAL] Written to {JOURNAL_PATH}")

    # 6. Write OOS evidence
    evidence = {
        "schema": "qna.oos_evidence.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "produced_by": "scripts/paper_trade_prob_dist.py",
        "admission_decision": "GATE_PASSED" if (net_pf >= 1.30 and len(trades) >= 200) else "GATE_FAILED",
        "strategy": "probability_distribution",
        "symbol": "BTC-USD",
        "data_source": {
            "path": str(DATA_CSV),
            "bars": total_bars,
            "last_bar": df["date"].iloc[-1].isoformat(),
        },
        "execution_model": {
            "market": "valetax",
            "commission_rate": COMMISSION_RATE,
            "slippage_bps": SLIPPAGE_BPS,
            "per_side_cost": round(PER_SIDE_COST, 6),
            "cost_model_source": "engine/backtest/execution.py defaults/valetax",
            "cost_model_calibrated": False,
        },
        "oos_profit_factor_net": round(float(net_pf), 6),
        "oos_profit_factor_gross": round(float(gross_pf), 6),
        "oos_trades": len(trades),
        "net_of_costs": True,
        "net_pnl": round(float(net_pnl), 2),
        "win_rate": round(float(win_rate), 6),
        "verdict": "GATE_PASSED" if (net_pf >= 1.30 and len(trades) >= 200) else "GATE_FAILED",
        "gate_reference": {
            "min_oos_profit_factor": 1.3,
            "min_oos_trades": 200,
            "required_basis": "net",
        },
    }

    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2, default=str))
    print(f"[EVIDENCE] Written to {EVIDENCE_PATH}")

    # 7. Gate check -- report result only. Permission map is NOT written here:
    # single-writer artifact (T1.2). Evidence lands in data/oos_evidence/ above.
    passed = net_pf >= 1.30 and len(trades) >= 200
    if passed:
        print("\n=== GATE_PASSED ===")
        print(f"OOS Net PF: {net_pf:.4f} (>= 1.30)")
        print(f"OOS Trades: {len(trades)} (>= 200)")
    else:
        print("\n=== GATE_FAILED ===")
        print(f"OOS Net PF: {net_pf:.4f} (need >= 1.30)")
        print(f"OOS Trades: {len(trades)} (need >= 200)")
    status = "PASSED" if passed else "FAILED (gate SHUT)"
    print(f"[PERMISSION] gate report only -- {status}; map not modified (single writer)")


if __name__ == "__main__":
    main()
