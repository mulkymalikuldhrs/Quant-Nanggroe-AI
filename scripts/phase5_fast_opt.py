import itertools
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from quant_nanggroe.engine.backtest.backtester import Backtester
from quant_nanggroe.engine.backtest.engine import BacktestConfig
from quant_nanggroe.engine.strategies.dhaher_system import DhaherSystem


def load_data():
    try:
        import yfinance as yf
        df = yf.download("EURUSD=X", period="60d", interval="15m", progress=False, auto_adjust=True)
        if isinstance(df, pd.DataFrame) and len(df) > 100:
            if "Volume" in df.columns:
                df.rename(columns={"Volume": "volume"}, inplace=True)
            df.index = pd.to_datetime(df.index)
            return df[["Open", "High", "Low", "Close", "volume"]].rename(
                columns={c: c.lower() for c in ["Open", "High", "Low", "Close", "volume"]}
            )
    except Exception as e:
        print(f"yfinance failed: {e}")
    return None

data = load_data()
if data is None:
    print("FAIL: no data")
    sys.exit(1)

print(f"Data: {len(data)} bars")

BASE_PARAMS = {"lookback": 20, "atr_mult": 1.2, "rr_min": 2.5, "min_confluence": 2}
KELLY = [0.15, 0.25, 0.40]
RISK = [0.003, 0.005, 0.008]
RR = [2.0, 2.5, 3.0]

best = None
combos = list(itertools.product(KELLY, RISK, RR))
print(f"Sweeping {len(combos)} risk combos on DhaherSystem...")

for kf, rpt, mrr in combos:
    strat = DhaherSystem(**BASE_PARAMS)
    config = BacktestConfig(risk_per_trade=rpt, leverage=3.0, bars_per_year=252, vol_target_ann=0.30)
    try:
        bt = Backtester(config)
        r = bt.run_single(strat, data)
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
                "sharpe": round(sr, 3), "total_return": round(ret, 4),
                "max_drawdown": round(dd, 4), "num_trades": trades,
                "score": round(score, 3)
            }
            print(f"  NEW BEST: kelly={kf} rpt={rpt} rr={mrr} SR={sr:.3f} Ret={ret:.2%} DD={dd:.2%} trades={trades}")
    except Exception as e:
        print(f"  FAIL {kf}/{rpt}/{mrr}: {e}")

if best:
    print("\nBEST:")
    print(json.dumps(best, indent=2))
else:
    print("NO BEST")
