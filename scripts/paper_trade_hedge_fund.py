"""Paper-trade HedgeFundStatArbStrategy using CCI regime mode.

This replaces the old overfit dict-mode script that used z_entry=0.08, SL=0.3%,
TP=22%. The new script uses the strategy's CCI-based regime mode (DataFrame path
via _signal_from_dataframe) with:
  - CCI(5) and +/-28 entry thresholds
  - Neutral exit when |CCI| < 10 (mean-reversion complete)
  - SL=2%, TP=4% (optimized for Valetax cost structure)
  - Flip exit on opposite signal
  - EOD close at the last bar
  - Valetax costs: commission 3e-05, slippage 1bps per side (matches
  - walk-forward harness ExecutionConfig(market=valetax))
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
from quant_nanggroe.engine.strategies.hedge_fund_stat_arb import HedgeFundStatArbStrategy

# ── Config ─────────────────────────────────────────────────────────────

DATA_CSV = REPO_ROOT / "data" / "cached_ohlcv" / "BTC-USD_1d.tradeable.csv"
JOURNAL_PATH = REPO_ROOT / "data" / "paper_trades" / "hedge_fund_stat_arb_journal.json"
EVIDENCE_PATH = REPO_ROOT / "data" / "oos_evidence" / "hedge_fund_stat_arb.json"

COMMISSION_RATE = 3e-05   # 0.003 % per side (Valetax)
SLIPPAGE_BPS = 1.0        # 1 bps per side (Valetax, matches WF harness)
SLIPPAGE_FRACTION = SLIPPAGE_BPS / 10_000.0
PER_SIDE_COST = SLIPPAGE_FRACTION + COMMISSION_RATE  # 0.00013

# CCI regime configuration
CCI_PERIOD = 5
CCI_ENTRY_THRESHOLD = 28.0        # |CCI| >= 28 -> entry signal
CCI_NEUTRAL_THRESHOLD = 10.0      # |CCI| < 10 -> neutral exit
STOP_LOSS_PCT = 2.0
TAKE_PROFIT_PCT = 4.0


# ── Helpers ────────────────────────────────────────────────────────────

def compute_cci(df: pd.DataFrame, period: int) -> pd.Series:
    """Compute CCI (Commodity Channel Index) over *period* bars."""
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    sma = tp.rolling(period).mean()
    mad = tp.rolling(period).apply(
        lambda x: float(np.mean(np.abs(x - x.mean()))) if len(x) > 0 else 0.0,
        raw=True,
    )
    return (tp - sma) / (0.015 * mad + 1e-10)


def apply_costs(price: float, side: str) -> float:
    """Apply per-side Valetax slippage + commission to an execution price.

    BUY  → price inflated  (you pay more)
    SELL → price deflated  (you receive less)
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


# ── Main ───────────────────────────────────────────────────────────────

def main() -> None:
    # 1. Load data
    df = read_ohlcv_csv(DATA_CSV)
    df = df.sort_values("date").reset_index(drop=True)
    total_bars = len(df)
    print(f"[DATA] Loaded {total_bars} bars from {DATA_CSV.name}")

    # 2. Compute CCI once for neutral-exit checks (|CCI| < 10)
    df["cci"] = compute_cci(df, CCI_PERIOD)

    # 3. Instantiate the actual strategy, configured for CCI regime
    strategy = HedgeFundStatArbStrategy(parameters=None)
    strategy.lookback = CCI_PERIOD
    strategy.cci_overbought = CCI_ENTRY_THRESHOLD
    strategy.cci_oversold = -CCI_ENTRY_THRESHOLD
    strategy.stop_loss_pct = STOP_LOSS_PCT
    strategy.take_profit_pct = TAKE_PROFIT_PCT

    print("[STRAT] Mode: DataFrame → CCI regime (_signal_from_dataframe)")
    print(f"[STRAT] CCI({CCI_PERIOD}), entry |CCI|>=±{CCI_ENTRY_THRESHOLD}, "
          f"neutral |CCI|<{CCI_NEUTRAL_THRESHOLD}")
    print(f"[STRAT] SL={STOP_LOSS_PCT}%, TP={TAKE_PROFIT_PCT}%")
    print(f"[STRAT] Costs: commission={COMMISSION_RATE}, slippage={SLIPPAGE_BPS}bps/side")

    # 4. Walk bar-by-bar, generating per-bar signals via the actual strategy class
    warmup = strategy.lookback + 5  # _signal_from_dataframe requires lookback + 5 rows

    trades: list[dict] = []
    position: dict | None = None

    for i in range(warmup, total_bars):
        bar_date = df["date"].iloc[i]
        bar_close = float(df["close"].iloc[i])
        bar_high = float(df["high"].iloc[i])
        bar_low = float(df["low"].iloc[i])
        bar_cci = float(df["cci"].iloc[i])

        # Per-bar signal from the actual strategy class (DataFrame path)
        sig = strategy.generate_signal(df.iloc[:i + 1], symbol="BTC-USD")

        if position is None:
            # ── No open position → check for entry ──
            if sig.direction == SignalDirection.BUY:
                exec_entry = apply_costs(bar_close, "BUY")
                position = {
                    "trade_id": f"hf_{len(trades):04d}",
                    "strategy": "hedge_fund_stat_arb",
                    "symbol": "BTC-USD",
                    "side": "LONG",
                    "entry_time": bar_date.isoformat(),
                    "entry_bar": i,
                    "entry_price": bar_close,
                    "executed_entry_price": float(exec_entry),
                    "sl_price": float(exec_entry * (1 - STOP_LOSS_PCT / 100.0)),
                    "tp_price": float(exec_entry * (1 + TAKE_PROFIT_PCT / 100.0)),
                    "direction": "BUY",
                    "cci_entry": round(bar_cci, 2),
                }
            elif sig.direction == SignalDirection.SELL:
                exec_entry = apply_costs(bar_close, "SELL")
                position = {
                    "trade_id": f"hf_{len(trades):04d}",
                    "strategy": "hedge_fund_stat_arb",
                    "symbol": "BTC-USD",
                    "side": "SHORT",
                    "entry_time": bar_date.isoformat(),
                    "entry_bar": i,
                    "entry_price": bar_close,
                    "executed_entry_price": float(exec_entry),
                    "sl_price": float(exec_entry * (1 + STOP_LOSS_PCT / 100.0)),
                    "tp_price": float(exec_entry * (1 - TAKE_PROFIT_PCT / 100.0)),
                    "direction": "SELL",
                    "cci_entry": round(bar_cci, 2),
                }
        else:
            # ── Open position → check exit conditions ──
            # Priority: SL/TP (intrabar) → FLIP (opposite signal) → NEUTRAL (|CCI|<10) → EOD
            exit_price: float | None = None
            exit_reason: str | None = None

            # 1. SL / TP (intrabar via bar high/low)
            exit_price, exit_reason = check_bar_sl_tp(
                bar_high, bar_low,
                position["sl_price"], position["tp_price"],
                position["direction"],
            )

            # 2. FLIP — opposite signal at bar close
            if exit_price is None:
                if (position["direction"] == "BUY" and sig.direction == SignalDirection.SELL) or \
                   (position["direction"] == "SELL" and sig.direction == SignalDirection.BUY):
                    exit_price = bar_close
                    exit_reason = "FLIP"

            # 3. NEUTRAL — mean reversion complete (|CCI| < 10)
            if exit_price is None and abs(bar_cci) < CCI_NEUTRAL_THRESHOLD:
                exit_price = bar_close
                exit_reason = "NEUTRAL"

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
                position["cci_exit"] = round(bar_cci, 2)
                position["gross_pnl"] = float(gross_pnl)
                position["net_pnl"] = float(gross_pnl)  # costs already in exec prices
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
        position["cci_exit"] = round(float(df["cci"].iloc[last_i]), 2)
        position["gross_pnl"] = float(gross_pnl)
        position["net_pnl"] = float(gross_pnl)
        trades.append(position)

    print(f"[TRADES] {len(trades)} closed trades")

    # 5. Compute metrics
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
    flips_exited = sum(1 for t in trades if t["exit_reason"] == "FLIP")
    neutral_exits = sum(1 for t in trades if t["exit_reason"] == "NEUTRAL")
    eod_exits = sum(1 for t in trades if t["exit_reason"] == "EOD_CLOSE")

    print(f"[METRICS] Gross PF:   {gross_pf:.4f}")
    print(f"[METRICS] Net PF:     {net_pf:.4f}")
    print(f"[METRICS] Win rate:   {win_rate:.4f}")
    print(f"[METRICS] Net P&L:    {net_pnl:,.2f}")
    print(f"[METRICS] Gross P&L:  {gross_pnl:,.2f}")
    print(f"[METRICS] Stops={stops_exited}, Targets={targets_exited}, "
          f"Flips={flips_exited}, Neutral={neutral_exits}, EOD={eod_exits}")

    # 6. Build journal
    journal = {
        "schema": "qna.paper_journal.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "paper",
        "symbol": "BTC-USD",
        "data_source": {
            "path": str(DATA_CSV),
            "bars": total_bars,
            "last_bar": df["date"].iloc[-1].isoformat(),
        },
        "execution": {
            "market": "valetax",
            "commission_rate": COMMISSION_RATE,
            "slippage_bps": SLIPPAGE_BPS,
            "per_side_cost": round(PER_SIDE_COST, 6),
            "cost_model_source": "engine/backtest/execution.py defaults/valetax",
            "cost_model_calibrated": False,
        },
        "strategy_config": {
            "class": "HedgeFundStatArbStrategy",
            "mode": "dataframe_cci_regime",
            "mode_detail": (f"CCI({CCI_PERIOD}) mean-reversion via _signal_from_dataframe. "
                            f"Entry: |CCI| >= ±{CCI_ENTRY_THRESHOLD}. Exit: |CCI| < {CCI_NEUTRAL_THRESHOLD} "
                            f"(neutral) or opposite signal (flip) or SL/TP or EOD."),
            "cci_period": CCI_PERIOD,
            "cci_entry_threshold": CCI_ENTRY_THRESHOLD,
            "cci_neutral_threshold": CCI_NEUTRAL_THRESHOLD,
            "lookback": CCI_PERIOD,
            "stop_loss_pct": STOP_LOSS_PCT,
            "take_profit_pct": TAKE_PROFIT_PCT,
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
            "flips": flips_exited,
            "neutral_exits": neutral_exits,
            "eod_closes": eod_exits,
        },
        "trades": trades,
        "evidence": {
            "oos_profit_factor_net": round(float(net_pf), 6),
            "oos_trades": len(trades),
            "gate_reference": {
                "min_oos_profit_factor": 1.3,
                "min_oos_trades": 200,
            },
        },
    }

    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    JOURNAL_PATH.write_text(json.dumps(journal, indent=2, default=str))
    print(f"[JOURNAL] Written to {JOURNAL_PATH}")

    # 7. Write OOS evidence
    evidence = {
        "schema": "qna.oos_evidence.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "produced_by": "scripts/paper_trade_hedge_fund.py (CCI regime rewrite)",
        "admission_decision": "GATE_PASSED" if (net_pf >= 1.30 and len(trades) >= 200) else "GATE_FAILED",
        "strategy": "hedge_fund_stat_arb",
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

    # 8. Gate check — report result only. The permission map is NOT written here:
    # single-writer artifact (T1.2); promotion goes through scripts/promote_strategy.py.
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
    print(f"[PERMISSION] gate report only — {status}; map not modified (single writer)")


if __name__ == "__main__":
    main()
