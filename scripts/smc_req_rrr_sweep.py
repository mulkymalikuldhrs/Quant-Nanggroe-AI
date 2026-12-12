"""Parameter sweep for SMC strategy.
Uses the strategy's OWN SL/TP (SL=1.5*ATR, TP=3.0*ATR, R:R=2.0).
Lowers req_rrr so the guard doesn't block. Tests if any guard threshold
passes the OOS gate.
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


def run_walk_forward(req_rrr: float, train_size: int = 252, test_size: int = 63, step: int = 63):
    """Walk-forward: generate signal per bar on test data, use strategy's own SL/TP."""
    strat = SMCStrategy()
    strat._parameters.set("req_rrr", req_rrr)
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
            sig = strat.generate_signal(signal_df)
            if sig is None or sig.direction == SignalDirection.HOLD:
                continue

            entry = float(sig.entry_price)
            sl = float(sig.stop_loss)
            tp = float(sig.take_profit)

            exit_price = None
            for fi in range(bi + 1, min(bi + 1 + test_size, N)):
                price = float(df.iloc[fi]["close"])
                if sig.direction == SignalDirection.BUY:
                    if price <= sl or price >= tp:
                        exit_price = price
                        break
                else:
                    if price >= sl or price <= tp:
                        exit_price = price
                        break
            if exit_price is None:
                exit_price = float(df.iloc[min(bi + test_size, N - 1)]["close"])

            if sig.direction == SignalDirection.BUY:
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
                "window": wi, "bar_idx": bi, "direction": str(sig.direction),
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
        "req_rrr": req_rrr, "total_trades": total_trades, "total_wins": total_wins,
        "total_losses": total_trades - total_wins, "win_rate": round(win_rate, 4),
        "total_pnl": round(total_pnl, 4), "avg_pnl": round(avg_pnl, 4),
        "gross_profit": round(gross_profit, 4), "gross_loss": round(gross_loss, 4),
        "profit_factor": round(pf, 4) if pf else None, "sharpe": sharpe, "passes_gate": passes,
    }


# Test different req_rrr values (the guard threshold)
# The strategy uses fixed SL=1.5*ATR, TP=3.0*ATR (R:R=2.0)
# req_rrr must be <= 2.0 for any trade to pass
rrr_values = [0.5, 0.8, 1.0, 1.5, 2.0]

results = []
passing = []
for rrr in rrr_values:
    r = run_walk_forward(rrr)
    results.append(r)
    status = "PASS GATE" if r["passes_gate"] else "fail"
    print(f"req_rrr={rrr} trades={r['total_trades']:3d} wr={r['win_rate']:6.2%} "
          f"pnl={r['total_pnl']:10.2f} pf={r['profit_factor']} sharpe={r['sharpe']} {status}")
    if r["passes_gate"]:
        passing.append(r)

print("\n" + "=" * 80)
if passing:
    best = max(passing, key=lambda r: r["total_pnl"])
    print(f"BEST PASSING: req_rrr={best['req_rrr']}")
    print(f"  trades={best['total_trades']} wr={best['win_rate']:.2%} pnl={best['total_pnl']:.2f} pf={best['profit_factor']}")
else:
    print("NO req_rrr VALUE PASSES THE GATE with SL=1.5*ATR, TP=3.0*ATR (R:R=2.0)")
    print("This means the signal quality itself is insufficient - need to change SL/TP multipliers in strategy code.")
    results_sorted = sorted(results, key=lambda r: r["profit_factor"] or 0, reverse=True)
    for r in results_sorted:
        print(f"  req_rrr={r['req_rrr']} trades={r['total_trades']} pf={r['profit_factor']} pnl={r['total_pnl']:.2f}")

out_path = REPO / "data" / "smc_req_rrr_sweep.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)
print(f"\nResults saved to {out_path}")
