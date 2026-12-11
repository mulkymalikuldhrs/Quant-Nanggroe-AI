"""Walk-Forward Evidence Runner — QNA OOS gate evidence for capital admission.

Runs walk-forward (rolling + CPCV) on a candidate strategy with per-fold
re-fitting (no pre-computed signals → no lookahead bias), saves results to
data/walk_forward_evidence/<strategy>/<run_id>/ for admission review.

Usage (no network credentials needed for CCXT public data):
    python scripts/run_walk_forward_evidence.py --strategy bollinger_mr --symbol BTC/USDT --interval 1d --days 1000
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.backtest.engine import BacktestConfig, BacktestEngine
from quant_nanggroe.engine.backtest.walk_forward import WalkForwardAnalyzer
from quant_nanggroe.engine.strategies.base import StrategyParameters

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def load_ohlcv(symbol: str, interval: str, days: int) -> pd.DataFrame:
    """Fetch OHLCV via yfinance (public market data, no auth needed)."""
    import yfinance as yf

    end_dt = datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(days=days)

    ticker = yf.Ticker(symbol)
    df = ticker.history(start=start_dt, end=end_dt, interval=interval.replace("1d", "1d").replace("1D", "1d"))
    if df is None or df.empty:
        raise RuntimeError(f"No OHLCV data returned for {symbol} {interval}")

    # Normalize columns to lowercase (engine expects open/high/low/close/volume)
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df.sort_index()

    logger.info(
        "Loaded %d bars for %s [%s -> %s]",
        len(df), symbol, df.index[0], df.index[-1],
    )
    return df


def run_wf(strategy_cls, params: dict, prices: pd.DataFrame, mode: str,
           train_window: int = 252, test_window: int = 63) -> dict[str, Any]:
    """Run walk-forward analysis with per-fold re-fit."""
    engine = BacktestEngine(
        BacktestConfig(
            initial_capital=1_000_000.0,
            commission_rate=0.001,
            slippage_bps=5.0,
            bars_per_year=252,
        )
    )
    analyzer = WalkForwardAnalyzer(
        engine=engine,
        train_window=train_window,
        test_window=test_window,
        mode=mode,
        min_observations=60,
        purge_gap=10,
        embargo=5,
    )
    result = analyzer.analyze_strategy(
        prices=prices,
        strategy_class=strategy_cls,
        strategy_params=params,
    )
    return result


def summarize(result: dict) -> dict[str, Any]:
    """Extract OOS gate-relevant metrics from WF result."""
    agg = result.get("aggregate", {})
    stab = result.get("stability")
    return {
        "mode": result.get("mode"),
        "n_windows": agg.get("num_windows", 0),
        "avg_oos_return": agg.get("avg_oos_return", 0.0),
        "median_oos_return": agg.get("median_oos_return", 0.0),
        "avg_oos_sharpe": agg.get("avg_oos_sharpe", 0.0),
        "median_oos_sharpe": agg.get("median_oos_sharpe", 0.0),
        "oos_sharpe_std": agg.get("oos_sharpe_std", 0.0),
        "fold_profit_share": agg.get("fold_profit_share", 0.0),
        "oos_win_rate_mean": agg.get("oos_win_rate_mean", 0.0),
        "total_oos_trades": agg.get("total_oos_trades", 0),
        "median_fold_oos_trades": agg.get("median_fold_oos_trades", 0),
        "under_sampled": agg.get("under_sampled", True),
        "worst_oos_return": agg.get("worst_oos_return", 0.0),
        "best_oos_return": agg.get("best_oos_return", 0.0),
        "avg_degradation": (result.get("degradation_stats", {}) or {}).get(
            "avg_degradation", 0.0),
        "degradation_pass_rate": (result.get("degradation_stats", {}) or {}).get(
            "pass_rate", 0.0),
        "sharpe_stability": stab.sharpe_stability if stab else 0.0,
        "sharpe_positive_rate": stab.sharpe_positive_rate if stab else 0.0,
        "return_positive_rate": stab.return_positive_rate if stab else 0.0,
        "degradation_consistency": stab.degradation_consistency if stab else 0.0,
        "sharpe_rank_correlation": stab.sharpe_rank_correlation if stab else 0.0,
        "effective_tests": stab.effective_tests if stab else 0,
        "windows": [
            {
                "train_start": str(w.train_start),
                "train_end": str(w.train_end),
                "test_start": str(w.test_start),
                "test_end": str(w.test_end),
                "is_return": w.in_sample_return,
                "oos_return": w.out_of_sample_return,
                "is_sharpe": w.in_sample_sharpe,
                "oos_sharpe": w.out_of_sample_sharpe,
                "oos_trades": w.oos_trades,
                "oos_win_rate": w.oos_win_rate,
                "degradation_ratio": w.degradation_ratio,
            }
            for w in result.get("windows", [])
        ],
    }


def passes_oos_gate(summary: dict) -> tuple[bool, list[str]]:
    """OOS admission gate: PF>=1.30 equivalent via Sharpe, >=200 net trades, OOS data."""
    reasons: list[str] = []
    if summary["total_oos_trades"] < 200:
        reasons.append(f"total_oos_trades={summary['total_oos_trades']} < 200")
    if summary["avg_oos_sharpe"] < 1.0:  # PF>=1.30 ≈ Sharpe>=1.0 proxy
        reasons.append(f"avg_oos_sharpe={summary['avg_oos_sharpe']:.3f} < 1.0")
    if summary["under_sampled"]:
        reasons.append("under_sampled: folds/trades too few")
    return len(reasons) == 0, reasons


def main() -> int:
    parser = argparse.ArgumentParser(description="Walk-forward evidence runner")
    parser.add_argument("--strategy", default="quant_nanggroe.engine.strategies.bollinger_mr.BollingerMrStrategy",
                        help="Strategy class name")
    parser.add_argument("--symbol", default="BTC-USD")
    parser.add_argument("--interval", default="1d")
    parser.add_argument("--days", type=int, default=1000)
    parser.add_argument("--train-window", type=int, default=252)
    parser.add_argument("--test-window", type=int, default=63)
    parser.add_argument(
        "--strategy-params",
        default='{"period": 20, "num_std": 2.0}',
        help="JSON string of strategy constructor parameters",
    )
    args = parser.parse_args()

    prices = load_ohlcv(args.symbol, args.interval, args.days)

    import importlib

    mod_name, cls_name = args.strategy.rsplit(".", 1)
    mod = importlib.import_module(mod_name)
    strategy_cls = getattr(mod, cls_name)
    params = json.loads(args.strategy_params)

    modes = ["rolling", "cpcv"]
    results: dict[str, Any] = {}

    for mode in modes:
        logger.info("Running walk-forward mode=%s ...", mode)
        result = run_wf(
            strategy_cls,
            {"parameters": StrategyParameters(params=params)}, prices,
            mode=mode,
            train_window=args.train_window,
            test_window=args.test_window,
        )
        summary = summarize(result)
        passed, reasons = passes_oos_gate(summary)
        summary["passes_oos_gate"] = passed
        summary["gate_reasons"] = reasons
        results[mode] = summary
        logger.info(
            "Mode %s: n_windows=%d total_oos_trades=%d avg_oos_sharpe=%.3f passes=%s",
            mode, summary["n_windows"], summary["total_oos_trades"],
            summary["avg_oos_sharpe"], passed,
        )

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = REPO / "data" / "walk_forward_evidence" / args.strategy / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    evidence = {
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "strategy": args.strategy,
        "symbol": args.symbol,
        "interval": args.interval,
        "days": args.days,
        "train_window": args.train_window,
        "test_window": args.test_window,
        "data_hash_sha256": hashlib.sha256(
            pd.util.hash_pandas_object(prices, index=True).values
        ).hexdigest(),
        "results": results,
        "oos_gate": {
            "required_pf": 1.30,
            "required_min_trades": 200,
            "required_oos": True,
            "notes": "Sharpe>=1.0 used as PF>=1.30 proxy; final PF from journal reconciliation.",
        },
    }
    (out_dir / "evidence.json").write_text(json.dumps(evidence, indent=2))
    logger.info("Evidence written to %s/evidence.json", out_dir)

    # Markdown report for human review
    md = _report(evidence)
    (out_dir / "report.md").write_text(md)
    logger.info("Report written to %s/report.md", out_dir)
    return 0


def _report(evidence: dict) -> str:
    lines: list[str] = [
        f"# Walk-Forward Evidence — {evidence['strategy']}",
        f"Run: {evidence['run_id']}  |  {evidence['timestamp_utc']} UTC",
        f"Symbol: {evidence['symbol']} | Interval: {evidence['interval']} | Days: {evidence['days']}",
        f"Data hash: {evidence['data_hash_sha256'][:16]}",
        "",
        "## OOS Admission Gate",
        "| Metric | Rolling | CPCV | Threshold |",
        "|---|---|---|---|",
    ]
    for mode in ("rolling", "cpcv"):
        r = evidence["results"][mode]
        lines.append(
            f"| total_oos_trades | {r['total_oos_trades']} | {r['total_oos_trades']} | >= 200 |"
        )
        lines.append(
            f"| avg_oos_sharpe | {r['avg_oos_sharpe']:.3f} | {r['avg_oos_sharpe']:.3f} | >= 1.0 (PF>=1.30 proxy) |"
        )
        lines.append(
            f"| passes_oos_gate | {r['passes_oos_gate']} | {r['passes_oos_gate']} | true |"
        )
    lines.append("")
    lines.append("## Per-Fold Results (Rolling)")
    lines.append(
        "| Window | Train | Test | IS Return | OOS Return | IS Sharpe | OOS Sharpe | OOS Trades | Degradation |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for w in evidence["results"]["rolling"]["windows"]:
        lines.append(
            f"| {w['test_start'][:10]} | {w['train_start'][:10]} | {w['test_end'][:10]} | "
            f"{w['is_return']:.4f} | {w['oos_return']:.4f} | {w['is_sharpe']:.3f} | "
            f"{w['oos_sharpe']:.3f} | {w['oos_trades']} | {w['degradation_ratio']:.3f} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
