#!/usr/bin/env python3
"""
Backtest Animus strategy on real EURUSD data.

Metrics:
- Win rate
- Profit factor
- Sharpe ratio
- Max drawdown
- Total return
- Walk-forward validation
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.strategies.animus import Animus


def load_data() -> pd.DataFrame:
    """Load real EURUSD M15 data from MT5 cache."""
    cache_path = REPO / "data" / "eurusd_m15_mt5.csv"
    if not cache_path.exists():
        raise FileNotFoundError(f"Data not found: {cache_path}")

    df = pd.read_csv(cache_path)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")
    df = df.sort_index()

    # Rename MT5 columns to standard names
    df = df.rename(columns={
        "tick_volume": "volume",
        "real_volume": "real_volume",
    })

    # Ensure required columns exist
    required = ["open", "high", "low", "close"]
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing column: {col}")

    return df


def run_backtest(
    df: pd.DataFrame,
    strategy: Animus,
    initial_capital: float = 10000.0,
    risk_per_trade: float = 0.0025,
) -> dict:
    """Run backtest and return performance metrics."""

    signals = strategy.generate_signals(df)

    capital = initial_capital
    position = 0  # 0 = flat, 1 = long, -1 = short
    entry_price = 0.0
    sl_price = 0.0
    tp_price = 0.0
    risk_amount = 0.0
    cooldown = 0  # bars to wait after exit
    breakeven_set = False  # trailing stop flag

    trades = []
    equity_curve = []

    for i in range(1, len(df)):
        current_price = df["close"].iloc[i]
        current_date = df.index[i]
        current_atr = signals["risk"].iloc[max(0, i-1)] if "risk" in signals else 25

        # Trailing stop: move SL to breakeven when 1x ATR in profit
        if position == 1 and not breakeven_set:
            atr_val = (tp_price - entry_price) / 3.0  # reverse calc from 1:3 RR
            breakeven_level = entry_price + atr_val
            if current_price >= breakeven_level:
                sl_price = entry_price  # move to breakeven
                breakeven_set = True

        elif position == -1 and not breakeven_set:
            atr_val = (entry_price - tp_price) / 3.0
            breakeven_level = entry_price - atr_val
            if current_price <= breakeven_level:
                sl_price = entry_price
                breakeven_set = True

        # Check for open position exit
        if position == 1:  # Long
            hit_sl = df["low"].iloc[i] <= sl_price
            hit_tp = df["high"].iloc[i] >= tp_price

            if hit_sl:
                loss = risk_amount
                capital -= loss
                trades.append({
                    "date": current_date,
                    "type": "LONG",
                    "entry": entry_price,
                    "exit": sl_price,
                    "pnl": loss,
                    "result": "LOSS",
                })
                position = 0
                cooldown = 10
                breakeven_set = False
                strategy.record_trade_result(False)
            elif hit_tp:
                sl_dist = entry_price - sl_price
                if sl_dist > 0:
                    profit = risk_amount * (tp_price - entry_price) / sl_dist
                else:
                    profit = 0
                capital += profit
                trades.append({
                    "date": current_date,
                    "type": "LONG",
                    "entry": entry_price,
                    "exit": tp_price,
                    "pnl": profit,
                    "result": "WIN",
                })
                position = 0
                cooldown = 10
                breakeven_set = False
                strategy.record_trade_result(True)

        elif position == -1:  # Short
            hit_sl = df["high"].iloc[i] >= sl_price
            hit_tp = df["low"].iloc[i] <= tp_price

            if hit_sl:
                loss = risk_amount
                capital -= loss
                trades.append({
                    "date": current_date,
                    "type": "SHORT",
                    "entry": entry_price,
                    "exit": sl_price,
                    "pnl": loss,
                    "result": "LOSS",
                })
                position = 0
                cooldown = 10
                breakeven_set = False
                strategy.record_trade_result(False)
            elif hit_tp:
                sl_dist = sl_price - entry_price
                if sl_dist > 0:
                    profit = risk_amount * (entry_price - tp_price) / sl_dist
                else:
                    profit = 0
                capital += profit
                trades.append({
                    "date": current_date,
                    "type": "SHORT",
                    "entry": entry_price,
                    "exit": tp_price,
                    "pnl": profit,
                    "result": "WIN",
                })
                position = 0
                cooldown = 10
                breakeven_set = False
                strategy.record_trade_result(True)
        if position == 0 and cooldown <= 0:
            entry_signal = signals["entry"].iloc[i]
            if entry_signal == 1:  # Buy
                entry_price = current_price
                sl_price = signals["sl"].iloc[i]
                tp_price = signals["tp"].iloc[i]
                risk_amount = capital * risk_per_trade
                position = 1
            elif entry_signal == -1:  # Sell
                entry_price = current_price
                sl_price = signals["sl"].iloc[i]
                tp_price = signals["tp"].iloc[i]
                risk_amount = capital * risk_per_trade
                position = -1

        equity_curve.append({
            "date": current_date,
            "equity": capital,
            "position": position,
        })

        if cooldown > 0:
            cooldown -= 1

    # Calculate metrics
    trades_df = pd.DataFrame(trades)
    equity_df = pd.DataFrame(equity_curve)

    if len(trades_df) == 0:
        return {
            "total_trades": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "sharpe": 0.0,
            "max_drawdown": 0.0,
            "total_return": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
        }

    wins = trades_df[trades_df["result"] == "WIN"]
    losses = trades_df[trades_df["result"] == "LOSS"]

    win_rate = len(wins) / len(trades_df) if len(trades_df) > 0 else 0
    gross_profit = wins["pnl"].sum() if len(wins) > 0 else 0
    gross_loss = abs(losses["pnl"].sum()) if len(losses) > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf') if gross_profit > 0 else 0

    # Sharpe ratio (daily returns)
    if len(equity_df) > 1:
        daily_returns = equity_df["equity"].pct_change().dropna()
        sharpe = np.sqrt(252) * daily_returns.mean() / daily_returns.std() if daily_returns.std() > 0 else 0
    else:
        sharpe = 0

    # Max drawdown
    if len(equity_df) > 0:
        cummax = equity_df["equity"].cummax()
        drawdown = (equity_df["equity"] - cummax) / cummax
        max_drawdown = drawdown.min()
    else:
        max_drawdown = 0

    total_return = (capital - initial_capital) / initial_capital

    return {
        "total_trades": len(trades_df),
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "sharpe": sharpe,
        "max_drawdown": max_drawdown,
        "total_return": total_return,
        "avg_win": wins["pnl"].mean() if len(wins) > 0 else 0,
        "avg_loss": losses["pnl"].mean() if len(losses) > 0 else 0,
        "final_capital": capital,
    }


def walk_forward_validation(
    df: pd.DataFrame,
    train_size: int = 252,
    test_size: int = 63,
) -> list[dict]:
    """Walk-forward validation: train on past, test on future."""
    results = []

    for start in range(0, len(df) - train_size - test_size, test_size):
        train_df = df.iloc[start:start + train_size]
        test_df = df.iloc[start + train_size:start + train_size + test_size]

        # Train: find best parameters
        best_sharpe = -np.inf
        best_params = {}

        for sl_mult in [0.8, 1.0, 1.2]:
            for tp_mult in [2.0, 3.0, 4.0]:
                strategy = Animus(sl_atr_mult=sl_mult, tp_atr_mult=tp_mult)
                metrics = run_backtest(train_df, strategy)
                if metrics["sharpe"] > best_sharpe:
                    best_sharpe = metrics["sharpe"]
                    best_params = {"sl_atr_mult": sl_mult, "tp_atr_mult": tp_mult}

        # Test: apply best params to test set
        test_strategy = Animus(**best_params)
        test_metrics = run_backtest(test_df, test_strategy)

        results.append({
            "train_start": train_df.index[0],
            "train_end": train_df.index[-1],
            "test_start": test_df.index[0],
            "test_end": test_df.index[-1],
            "best_params": best_params,
            "test_sharpe": test_metrics["sharpe"],
            "test_return": test_metrics["total_return"],
            "test_win_rate": test_metrics["win_rate"],
        })

    return results


def main():
    print("=" * 60)
    print("ANIMUS STRATEGY BACKTEST")
    print("=" * 60)

    # Load data
    print("\n[1] Loading BTC-USD daily data...")
    df = load_data()
    print(f"    Loaded {len(df)} bars from {df.index[0]} to {df.index[-1]}")

    # Run backtest
    print("\n[2] Running backtest...")
    strategy = Animus()
    metrics = run_backtest(df, strategy)

    print(f"\n    Total trades: {metrics['total_trades']}")
    print(f"    Win rate: {metrics['win_rate']:.2%}")
    print(f"    Profit factor: {metrics['profit_factor']:.2f}")
    print(f"    Sharpe ratio: {metrics['sharpe']:.2f}")
    print(f"    Max drawdown: {metrics['max_drawdown']:.2%}")
    print(f"    Total return: {metrics['total_return']:.2%}")
    print(f"    Avg win: ${metrics['avg_win']:.2f}")
    print(f"    Avg loss: ${metrics['avg_loss']:.2f}")
    print(f"    Final capital: ${metrics['final_capital']:.2f}")

    # Walk-forward validation (disabled for speed — enable when needed)
    RUN_WF = False
    if RUN_WF:
        # Walk-forward validation
        print("\n[3] Walk-forward validation...")
        wf_results = walk_forward_validation(df)

        if wf_results:
            avg_sharpe = np.mean([r["test_sharpe"] for r in wf_results])
            avg_return = np.mean([r["test_return"] for r in wf_results])
            avg_win_rate = np.mean([r["test_win_rate"] for r in wf_results])

            print(f"    Walk-forward periods: {len(wf_results)}")
            print(f"    Avg test Sharpe: {avg_sharpe:.2f}")
            print(f"    Avg test return: {avg_return:.2%}")
            print(f"    Avg test win rate: {avg_win_rate:.2%}")

            # Show per-period results
            print("\n    Per-period results:")
            for i, r in enumerate(wf_results):
                print(f"      Period {i+1}: {r['test_start'].date()} to {r['test_end'].date()}")
                print(f"        Params: {r['best_params']}")
                print(f"        Sharpe: {r['test_sharpe']:.2f}, Return: {r['test_return']:.2%}, WR: {r['test_win_rate']:.2%}")

    # Verdict
    print("\n" + "=" * 60)
    print("VERDICT")
    print("=" * 60)

    if metrics["total_trades"] < 10:
        print("INSUFFICIENT TRADES — strategy too restrictive")
        print("ACTION: Relax confluence requirements or reduce pattern thresholds")
    elif metrics["profit_factor"] < 1.0:
        print("UNPROFITABLE — profit factor < 1.0")
        print("ACTION: Reject strategy or significantly modify entry logic")
    elif metrics["sharpe"] < 0.5:
        print("WEAK — Sharpe < 0.5")
        print("ACTION: Consider modifications or reject")
    elif metrics["max_drawdown"] < -0.20:
        print("HIGH DRAWDOWN — > 20% max drawdown")
        print("ACTION: Add drawdown control or reduce position sizing")
    else:
        print("PROMISING — strategy shows positive edge")
        print("ACTION: Proceed to paper trading validation")

    print("=" * 60)


if __name__ == "__main__":
    main()
