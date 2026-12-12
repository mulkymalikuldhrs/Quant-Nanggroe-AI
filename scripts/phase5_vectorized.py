import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from quant_nanggroe.engine.strategies.dhaher_system import DhaherSystem


def load_data():
    try:
        import yfinance as yf
        df = yf.download("EURUSD=X", period="60d", interval="15m", progress=False, auto_adjust=True)
        if isinstance(df, pd.DataFrame) and len(df) > 100:
            # Flatten multi-level columns
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [col[0] for col in df.columns]
            # Lowercase
            df.columns = [str(c).lower() for c in df.columns]
            keep = [c for c in ['open', 'high', 'low', 'close', 'volume', 'tick_volume'] if c in df.columns]
            df = df[keep].copy()
            if 'volume' not in df.columns and 'tick_volume' in df.columns:
                df.rename(columns={'tick_volume': 'volume'}, inplace=True)
            return df.dropna()
    except Exception as e:
        print(f"yfinance failed: {e}")
    return None

def vectorized_backtest(df, params, kelly_fraction, risk_per_trade, min_rr):
    strat = DhaherSystem(**params)
    signals = strat.generate_signals(df)
    
    entries = signals["entry"] if "entry" in signals.columns else signals.get("signal", pd.Series(0, index=df.index))
    if isinstance(entries, pd.DataFrame):
        entries = entries.iloc[:, 0]
    
    entry_idx = entries[entries != 0].index
    if len(entry_idx) == 0:
        return {"sharpe": 0, "total_return": 0, "max_drawdown": 0, "num_trades": 0}
    
    close = df["close"].values
    trade_returns = []
    for idx in entry_idx:
        pos = entries.loc[idx]
        future = entries.loc[idx:]
        exit_signal = future[future != pos]
        if len(exit_signal) > 0:
            exit_idx = exit_signal.index[0]
            ep = close[df.index.get_loc(idx)]
            xp = close[df.index.get_loc(exit_idx)]
            ret = (xp - ep) / ep if pos == 1 else (ep - xp) / ep
            trade_returns.append(ret)
    
    if not trade_returns:
        return {"sharpe": 0, "total_return": 0, "max_drawdown": 0, "num_trades": 0}
    
    tr = np.array(trade_returns)
    total_ret = np.prod(1 + tr) - 1
    sharpe = np.mean(tr) / np.std(tr) * np.sqrt(252) if np.std(tr) > 0 else 0
    cum = np.cumprod(1 + tr)
    peak = np.maximum.accumulate(cum)
    dd = np.min((cum - peak) / peak) if len(cum) > 0 else 0
    
    return {
        "sharpe": round(float(sharpe), 3),
        "total_return": round(float(total_ret), 4),
        "max_drawdown": round(float(dd), 4),
        "num_trades": len(tr)
    }

data = load_data()
if data is None:
    print("FAIL: no data")
    sys.exit(1)

print(f"Data: {len(data)} bars, cols: {list(data.columns)}")

BASE_PARAMS = {"lookback": 20, "atr_mult": 1.2, "rr_min": 2.5, "min_confluence": 2}
KELLY = [0.15, 0.25, 0.40]
RISK = [0.003, 0.005, 0.008]
RR = [2.0, 2.5, 3.0]

best = None
combos = list(itertools.product(KELLY, RISK, RR))
print(f"Sweeping {len(combos)} risk combos (vectorized)...")
start = time.time()

for kf, rpt, mrr in combos:
    try:
        r = vectorized_backtest(data, BASE_PARAMS, kf, rpt, mrr)
        sr = r.get("sharpe", 0)
        ret = r.get("total_return", 0)
        dd = r.get("max_drawdown", 0)
        trades = r.get("num_trades", 0)
        score = sr * 10 + ret * 0.1
        if sr > 0.5 and ret > 0 and dd > -0.25:
            score += 50
        if best is None or score > best["score"]:
            best = {
                "kelly_fraction": kf, "risk_per_trade": rpt, "min_rr": mrr,
                "sharpe": sr, "total_return": ret,
                "max_drawdown": dd, "num_trades": trades,
                "score": round(score, 3)
            }
            print(f"  NEW BEST: kelly={kf} rpt={rpt} rr={mrr} SR={sr:.3f} Ret={ret:.2%} DD={dd:.2%} trades={trades}")
    except Exception as e:
        print(f"  FAIL {kf}/{rpt}/{mrr}: {e}")

print(f"Elapsed: {time.time() - start:.1f}s")
if best:
    print("\nBEST:")
    print(json.dumps(best, indent=2))
    Path("results/phase5_vectorized_best.json").write_text(json.dumps(best, indent=2))
else:
    print("NO BEST")
