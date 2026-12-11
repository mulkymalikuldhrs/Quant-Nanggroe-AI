"""Phase 5: Risk parameter optimization for gate-passing strategies.

Grid-sweeps Kelly fraction, risk-per-trade, and min R:R on top of known
best strategy params. Uses AutoTuner with walk-forward validation.

Outputs: results/phase5_risk_optimization.json
"""
from __future__ import annotations

import itertools
import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd

_ROOT = Path(__file__).resolve().parents[1]  # worktree root
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "scripts"))

from quant_nanggroe.engine.backtest.auto_tune import auto_tune_strategy
from quant_nanggroe.engine.backtest.backtester import Backtester
from quant_nanggroe.engine.backtest.engine import BacktestConfig
from quant_nanggroe.engine.strategies import create_strategy
from quant_nanggroe.engine.strategies.base import StrategyParameters
from quant_nanggroe.engine.strategies.dhaher_system import DhaherSystem

log = logging.getLogger("Phase5.Optimize")

# Registered names (lowercase per StrategyRegistry)
LIVE = {
    "dhaher_system": {"lookback": 20, "atr_mult": 1.2, "rr_min": 2.5, "min_confluence": 2},
    "wyckoff": {"lookback": 50, "volume_threshold": 1.3},
    "mean_rev": {"k_period": 14, "d_period": 5, "oversold": 25, "overbought": 75},
}

# Risk parameter grid
KELLY_FRACTIONS = [0.15, 0.25, 0.40]
RISK_PER_TRADE = [0.003, 0.005, 0.008]
MIN_RR = [1.5, 2.0, 2.5]

SYMBOL = "EURUSD"
TIMEFRAME = "M15"
N_BARS = 20000


def load_data(symbol=SYMBOL, n_bars=N_BARS) -> pd.DataFrame | None:
    """Load OHLCV data via MT5 or yfinance fallback."""
    try:
        import MetaTrader5 as mt5
        if mt5.initialize():
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M15, 0, n_bars)
            mt5.shutdown()
            if rates is not None and len(rates) > 100:
                df = pd.DataFrame(rates)
                df["time"] = pd.to_datetime(df["time"], unit="s")
                df.set_index("time", inplace=True)
                df.rename(columns={"tick_volume": "volume"}, inplace=True)
                return df[["open", "high", "low", "close", "volume"]]
    except Exception:
        pass

    try:
        import yfinance as yf
        ticker = "EURUSD=X" if symbol == "EURUSD" else symbol
        df = yf.download(ticker, period="60d", interval="15m", progress=False, auto_adjust=True)
        if isinstance(df, pd.DataFrame) and len(df) > 100:
            if "Volume" in df.columns:
                df.rename(columns={"Volume": "volume"}, inplace=True)
            df.index = pd.to_datetime(df.index)
            return df[["Open", "High", "Low", "Close", "volume"]].rename(
                columns={c: c.lower() for c in ["Open", "High", "Low", "Close", "volume"]}
            )
    except Exception:
        pass

    return None


def make_strategy(name, params):
    """Instantiate strategy by registered name with correct param format."""
    if name == "dhaher_system":
        # DhaherSystem accepts direct kwargs via DFStrategyAdapter
        return DhaherSystem(**params)
    # wyckoff, mean_rev, etc. use StrategyParameters
    sp = StrategyParameters(params=params)
    return create_strategy(name, parameters=sp)


def backtest_with_risk(strategy_name, base_params, kelly_fraction, risk_per_trade, min_rr, data):
    """Run backtest with risk parameters."""
    config = BacktestConfig(
        risk_per_trade=risk_per_trade,
        leverage=3.0,
        bars_per_year=252,
        vol_target_ann=0.30,
    )
    backtester = Backtester(config)
    try:
        strategy = make_strategy(strategy_name, base_params)
        if strategy is None:
            return None
        result = backtester.run_single(strategy, data)
        result["kelly_fraction"] = kelly_fraction
        result["risk_per_trade"] = risk_per_trade
        result["min_rr"] = min_rr
        return result
    except Exception as e:
        log.debug(f"{strategy_name} {base_params} kelly={kelly_fraction} rr={min_rr}: {e}")
        return None


def score(r):
    """Score result: higher=better. Gate: SR>0.5, ret>0%, DD>-25%."""
    if r is None or r.get("num_trades", 0) < 5:
        return -999
    sr, ret, dd = r.get("sharpe", 0), r.get("total_return", 0), r.get("max_drawdown", 0)
    score = sr * 10 + ret * 0.1
    if sr > 0.5 and ret > 0 and dd > -0.25:
        score += 50
    return score


def optimize_risk(strategy_name, base_params, data):
    """Grid search risk params on fixed strategy config."""
    best = None
    combos = list(itertools.product(KELLY_FRACTIONS, RISK_PER_TRADE, MIN_RR))
    log.info(f"  Risk sweep: {len(combos)} combos × {strategy_name}")

    for kf, rpt, mrr in combos:
        r = backtest_with_risk(strategy_name, base_params, kf, rpt, mrr, data)
        s = score(r)
        if best is None or s > best["score"]:
            best = {
                "strategy": strategy_name,
                "base_params": dict(base_params),
                "kelly_fraction": kf,
                "risk_per_trade": rpt,
                "min_rr": mrr,
                "score": round(s, 3),
                "sharpe": round(r["sharpe"], 3) if r else 0,
                "total_return": round(r["total_return"], 4) if r else 0,
                "max_drawdown": round(r["max_drawdown"], 4) if r else 0,
                "num_trades": r.get("num_trades", 0) if r else 0,
            }
    return best


def optimize_strategy_params(strategy_name, data):
    """Strategy param grid + risk sweep."""
    grids = {
        "dhaher_system": {
            "lookback": [15, 20, 25],
            "atr_mult": [0.8, 1.0, 1.2, 1.5],
            "rr_min": [2.0, 2.5, 3.0],
            "min_confluence": [1, 2, 3],
        },
        "wyckoff": {
            "lookback": [30, 40, 50, 60],
            "volume_threshold": [1.2, 1.3, 1.5],
        },
        "mean_rev": {
            "k_period": [10, 14, 20],
            "d_period": [3, 5],
            "oversold": [20, 25, 30],
            "overbought": [70, 75, 80],
        },
    }

    grid = grids.get(strategy_name, {})
    if not grid:
        return optimize_risk(strategy_name, LIVE[strategy_name], data)

    log.info(f"  Strategy grid: {grid}")
    try:
        results = auto_tune_strategy(
            strategy_name, data, grid, top_n=3, n_windows=3, max_combinations=120,
        )
        if not results:
            log.warning(f"  No valid strategy params for {strategy_name}")
            return optimize_risk(strategy_name, LIVE[strategy_name], data)

        best_strat = results[0]
        strat_params = best_strat["params"]
        log.info(f"  Best strategy: {strat_params} SR={best_strat['sharpe']:.3f}")

        risk_best = optimize_risk(strategy_name, strat_params, data)
        if risk_best:
            risk_best["base_params"] = strat_params
            risk_best["strategy_sharpe"] = best_strat["sharpe"]
        return risk_best

    except Exception as e:
        log.warning(f"  AutoTune failed for {strategy_name}: {e}")
        return optimize_risk(strategy_name, LIVE[strategy_name], data)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    t0 = time.time()
    log.info("═══ Phase 5: Risk Optimization ═══")

    data = load_data()
    if data is None or len(data) < 200:
        log.error(f"Insufficient data: {len(data) if data is not None else 0} bars")
        return

    log.info(f"Data: {len(data)} bars {TIMEFRAME} {SYMBOL}")

    results = []
    for name in ["wyckoff", "mean_rev", "dhaher_system"]:
        log.info(f"\n📊 Optimizing {name}...")
        best = optimize_strategy_params(name, data)
        if best:
            results.append(best)
            passed = "✅" if best["sharpe"] > 0.5 and best["total_return"] > 0 and best["max_drawdown"] > -0.25 else "❌"
            log.info(
                f"  WINNER: {passed} SR={best['sharpe']:.3f} Ret={best['total_return']:.2%} "
                f"DD={best['max_drawdown']:.2%} trades={best['num_trades']} "
                f"kelly={best['kelly_fraction']} rpt={best['risk_per_trade']:.2%} rr={best['min_rr']}"
            )

    results.sort(key=lambda r: r["score"], reverse=True)

    out = Path("results/phase5_risk_optimization.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "results": results}, indent=2))
    log.info(f"Saved to {out}")

    print("\n" + "=" * 70)
    print("PHASE 5 OPTIMIZATION RESULTS")
    print("=" * 70)
    for r in results:
        st = "✅" if r["sharpe"] > 0.5 and r["total_return"] > 0 and r["max_drawdown"] > -0.25 else "❌"
        print(
            f"{st} {r['strategy']:<20} SR={r['sharpe']:.3f} Ret={r['total_return']:.2%} "
            f"DD={r['max_drawdown']:.2%} trades={r['num_trades']} "
            f"kelly={r['kelly_fraction']} rpt={r['risk_per_trade']:.2%} rr={r['min_rr']}"
        )
    print("=" * 70)
    print(f"Elapsed: {time.time() - t0:.0f}s")
    return results


if __name__ == "__main__":
    main()
