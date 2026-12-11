"""Debug SMC signal generation per bar."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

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

strat = SMCStrategy()


def generate_signal_at(data_df, strat):
    try:
        sig = strat.generate_signal(data_df)
        return sig
    except Exception:
        return None


# Test: generate signal on full data
sig = strat.generate_signal(df)
print(f"Full data signal: direction={sig.direction}, entry={sig.entry_price}, sl={sig.stop_loss}, tp={sig.take_profit}, reasoning={sig.reasoning}")

# Test: generate signal on train-only data (first 252 bars)
train_df = df.iloc[:252].copy()
sig2 = strat.generate_signal(train_df)
print(f"Train (252 bars) signal: direction={sig2.direction}, entry={sig2.entry_price}, sl={sig2.stop_loss}, tp={sig2.take_profit}, reasoning={sig2.reasoning}")

# Test: generate signal on each bar of first test window (bars 252-314)
print("\nPer-bar signals on first test window:")
for bi in range(252, 262):
    signal_df = df.iloc[:bi + 1].copy()
    sig = generate_signal_at(signal_df, strat)
    if sig and sig.direction != SignalDirection.HOLD:
        print(f"  Bar {bi} ({df.index[bi]}): direction={sig.direction}, entry={sig.entry_price:.2f}, sl={sig.stop_loss:.4f}, tp={sig.take_profit:.4f}")
    elif bi % 10 == 0:
        print(f"  Bar {bi}: HOLD")