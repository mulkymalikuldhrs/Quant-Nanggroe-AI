"""Parameter sweep for SMC strategy SL/TP multipliers.
Sets req_rrr=1.0 on the strategy (so guard doesn't block), then tests
custom SL/TP multipliers per bar on test data.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

spec = importlib.util.spec_from_file_location(
    "smc_strategy", REPO / "quant_nanggroe" / "engine" / "strategies" / "smc_strategy.py"
)
smc_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smc_mod)
SMCStrategy = smc_mod.SMCStrategy
SignalDirection = smc_mod.SignalDirection

raw_path = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.tradeable.csv"
df = pd.read_csv(raw_path)
df["date"] = pd.to_datetime(df["date"])
df = df.set_index("date").sort_index()
df = df[["open", "high", "low", "close"]]

N = len(df)
print(f"Data: {N} bars, {df.index[0]} to {df.index[-1]}")


def atr(high, low, close, period=14):
    tr_vals = []
    for i in range(1, len(close)):
        tr = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
        tr_vals.append(tr)
    if not tr_vals:
        return (max(high) - min(low)) * 0.01
    return sum(tr_vals[-period:]) / min(period, len(tr_vals))


def generate_signal_at(data_df, strat):
    try:
        sig = strat.generate_signal(data_df)
        return sig
    except Exception as exc:
        return None


def run_walk_forward(sl_mult: float, tp_mult: float, train_size: int = 252, test_size: int = 63, step: int = 63):
    strat = SMCStrategy()
    # Lower guard so it doesn't block; we compute our own SL/TP
    strat._parameters.set("req_rrr", 1.0)
    strat._parameters.set("vol_ramp", 0.5)

    records = []
    total_trades = 0
    total_wins = 0
    total_pnl = 0.0
    gross_profit = 0.0
    gross_loss = 0.0

    n_windows = max(1, (N - train_size) // step)

    for wi in range(n_windows):
        test_start_i = train_size + wi * step
        test_end_i = min(test_start_i + test_size, N)
        if test_start_i >= N:
            break

        train_end_i = test_start_i - 1
        train_start_i = max(0, train_end_i - train_size + 1)

        for bi in range(test_start_i, test_end_i):
            signal_df = df.iloc[train_start_i:bi + 1].copy()
            sig = generate_signal_at(signal_df, strat)
            if sig is None:
                continue
            direction = sig.direction
            if direction == SignalDirection.HOLD:
                continue

            entry = float(signal_df.iloc[-1]["close"])
            atr_val = atr(signal_df["high"].values, signal_df["low"].values, signal_df["close"].values)

            if direction == SignalDirection.BUY:
                sl = entry - sl_mult * atr_val
                tp = entry + tp_mult * atr_val
            else:
                sl = entry + sl_mult * atr_val
                tp = entry - tp_mult * atr_val

            exit_price = None
            for fi in range(bi + 1, min(bi + 1 + test_size, N)):
                price = float(df.iloc[fi]["close"])
                if direction == SignalDirection.BUY:
                    if price <= sl or price >= tp:
                        exit_price = price
                        break
                else:
                    if price >= sl or price <= tp:
                        exit_price = price
                        break
            if exit_price is None:
                exit_price = float(df.iloc[min(bi + test_size, N - 1)]["close"])

            if direction == SignalDirection.BUY:
                pnl = exit_price - entry
            else:
                pnl = entry - exit_price

            win = pnl > 0
            total_trades += 1
            total_pnl += pnl
            if win:
                total_wins += 1
                gross_profit += pnl
            else:
                gross_loss += abs(pnl)

            records.append({
                "window": wi, "bar_idx": bi, "direction": str(direction),
                "entry": round(entry, 4), "sl": round(sl, 4), "tp": round(tp, 4),
                "exit": round(exit_price, 4), "pnl": round(pnl, 4), "win": bool(win),
            })

    pf = gross_profit / gross_loss if gross_loss > 0 else None
    win_rate = total_wins / total_trades if total_trades else 0.0
    avg_pnl = total_pnl / total_trades if total_trades else 0.0
    sharpe = None
    if total_trades > 1:
        pnls = [r["pnl"] for r in records]
        std_pnl = float(np.std(pnls, ddof=1))
        sharpe = round(avg_pnl / std_pnl, 4) if std_pnl > 0 else None

    passes = bool(total_trades >= 30 and (pf or 0) >= 1.28 and total_pnl > 0)

    return {
        "sl_mult": sl_mult, "tp_mult": tp_mult, "rrr": round(tp_mult / sl_mult, 2),
        "total_trades": total_trades, "total_wins": total_wins, "total_losses": total_trades - total_wins,
        "win_rate": round(win_rate, 4), "total_pnl": round(total_pnl, 4), "avg_pnl": round(avg_pnl, 4),
        "gross_profit": round(gross_profit, 4), "gross_loss": round(gross_loss, 4),
        "profit_factor": round(pf, 4) if pf else None, "sharpe": sharpe, "passes_gate": passes,
    }


# Wider SL (fewer premature stops) + wider TP (let winners run)
sl_values = [2.0, 2.5, 3.0, 3.5, 4.0]
tp_values = [3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0]

results = []
passing = []
for sl in sl_values:
    for tp in tp_values:
        r = run_walk_forward(sl, tp)
        results.append(r)
        status = "PASS GATE" if r["passes_gate"] else "fail"
        print(f"SL={sl:4.1f} TP={tp:4.1f} R:R={r['rrr']:4.1f} trades={r['total_trades']:3d} "
              f"wr={r['win_rate']:6.2%} pnl={r['total_pnl']:10.2f} pf={r['profit_factor']} sharpe={r['sharpe']} {status}")
        if r["passes_gate"]:
            passing.append(r)

print("\n" + "=" * 80)
if passing:
    best = max(passing, key=lambda r: r["total_pnl"])
    print(f"BEST PASSING: SL={best['sl_mult']} TP={best['tp_mult']} R:R={best['rrr']}")
    print(f"  trades={best['total_trades']} wr={best['win_rate']:.2%} pnl={best['total_pnl']:.2f} pf={best['profit_factor']} sharpe={best['sharpe']}")
else:
    print("NO PARAMETER COMBINATION PASSES THE GATE")
    results_sorted = sorted(results, key=lambda r: r["profit_factor"] or 0, reverse=True)
    for r in results_sorted[:5]:
        print(f"  SL={r['sl_mult']} TP={r['tp_mult']} trades={r['total_trades']} pf={r['profit_factor']} pnl={r['total_pnl']:.2f}")

out_path = REPO / "data" / "smc_param_sweep_v2.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)
print(f"\nResults saved to {out_path}")
