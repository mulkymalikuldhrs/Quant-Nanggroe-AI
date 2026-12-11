"""Targeted strategy audit — backtest each importable strategy on BTC-USD data.

Runs a vectorized backtest per strategy, gates by Profit Factor (>=1.30 PASS,
<1.0 REJECT, trades<200 REJECT, else HOLD), and writes results to
data/strategy_audit.json. Strategies that fail to import are logged and skipped.
Uses a per-strategy thread timeout to avoid hanging on slow strategies.
Results are written incrementally so partial progress is visible.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("strategy_audit")

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv  # noqa: E402
from quant_nanggroe.engine.strategies import get_strategy_metadata, list_strategies  # noqa: E402

DATA_PATH = Path("data/cached_ohlcv/BTC-USD_1d.tradeable.csv")
OUTPUT_PATH = Path("data/strategy_audit.json")
CHECKPOINT_PATH = Path("data/strategy_audit_checkpoint.json")

COMMISSION_BPS = 2.0
POSITION_SIZE = 10000.0
STRATEGY_TIMEOUT = 20  # seconds per strategy backtest


def load_prices() -> pd.DataFrame:
    df = read_ohlcv_csv(DATA_PATH)
    df = df.set_index("date").sort_index()
    return df


def build_signal_series_fast(strategy, prices: pd.DataFrame) -> pd.Series:
    """Build signal series, preferring the vectorized generate_signals(df) interface.

    Falls back to single-bar generate_signal loop only if needed.
    Returns a pd.Series of {1.0, -1.0, 0.0} aligned to prices index.
    """
    # Interface 1: vectorized generate_signals -> DataFrame with 'entry' column
    if hasattr(strategy, "generate_signals") and callable(getattr(strategy, "generate_signals")):
        try:
            sigs = strategy.generate_signals(prices)
            if sigs is not None and "entry" in sigs.columns:
                entry = sigs["entry"].astype(float)
                entry = entry.replace([np.inf, -np.inf], 0.0).fillna(0.0)
                # Normalize to {1, -1, 0}
                entry = entry.where(entry == 1.0, entry.where(entry == -1.0, 0.0))
                return entry
        except Exception:
            pass  # fall through to single-bar loop

    # Interface 2: single-bar generate_signal — loop over expanding windows
    signals = pd.Series(0.0, index=prices.index)
    warmup_period = 50
    if hasattr(strategy, "warmup_period") and callable(getattr(strategy, "warmup_period")):
        try:
            warmup_period = int(strategy.warmup_period())
        except Exception:
            pass
    for i in range(len(prices)):
        if i + 1 < warmup_period:
            continue
        window = prices.iloc[: i + 1]
        try:
            sig = strategy.generate_signal(window)
        except Exception:
            continue
        if sig is None:
            continue
        direction = getattr(sig, "direction", None)
        if direction is None and isinstance(sig, dict):
            direction = sig.get("signal", "HOLD")
        if direction is None:
            continue
        # Handle both enum (SignalDirection.BUY) and plain string ("BUY")
        dir_str = direction.value if hasattr(direction, "value") else str(direction)
        if dir_str in ("BUY", "LONG_REVERT", "LONG"):
            signals.iloc[i] = 1.0
        elif dir_str in ("SELL", "SHORT_REVERT", "SHORT"):
            signals.iloc[i] = -1.0
    return signals


def simple_backtest(prices: pd.DataFrame, signals: pd.Series) -> dict:
    """Vectorized backtest returning PF, trades, returns, drawdown."""
    pos = signals.shift(1).fillna(0.0)
    changes = pos.diff().abs()
    closes = prices["close"]
    returns = closes.pct_change().fillna(0.0)
    strategy_ret = pos * returns
    commission = changes * COMMISSION_BPS / 10000.0
    net_ret = strategy_ret - commission
    cum = (1.0 + net_ret).cumprod()
    total_return = float(cum.iloc[-1] - 1.0) if len(cum) > 0 else 0.0
    n = len(net_ret)
    ann_return = float(cum.iloc[-1]) ** (252 / n) - 1 if n > 0 and cum.iloc[-1] > 0 else 0.0
    vol = float(np.std(net_ret.values)) * np.sqrt(252) if n > 0 else 0.0
    sharpe = ann_return / vol if vol > 0 else 0.0
    running_max = cum.cummax()
    drawdown = (cum - running_max) / running_max
    max_dd = float(drawdown.min()) if len(drawdown) > 0 else 0.0
    calmar = ann_return / abs(max_dd) if max_dd < 0 else 0.0

    pnl = net_ret * POSITION_SIZE
    total_trades = int((changes > 0).sum())
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    gross_win = float(wins.sum()) if len(wins) > 0 else 0.0
    gross_loss = float(abs(losses.sum())) if len(losses) > 0 else 0.0
    profit_factor = gross_win / gross_loss if gross_loss > 0 else float("inf")
    win_rate = float(len(wins) / total_trades) if total_trades > 0 else 0.0
    net_pnl = float(pnl.sum())

    return {
        "total_return": total_return,
        "annual_return": ann_return,
        "sharpe": sharpe,
        "max_drawdown": max_dd,
        "calmar": calmar,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "total_trades": total_trades,
        "net_pnl": net_pnl,
        "gross_win": gross_win,
        "gross_loss": gross_loss,
    }


def gate(bt: dict) -> str:
    pf = bt["profit_factor"]
    trades = bt["total_trades"]
    if pf >= 1.30 and trades >= 200:
        return "PASS"
    if pf < 1.0 or trades < 200:
        return "REJECT"
    return "HOLD"


def is_candidate(bt: dict) -> bool:
    pf = bt["profit_factor"]
    trades = bt["total_trades"]
    if 1.0 <= pf < 1.30:
        return True
    if pf >= 1.30 and trades < 200:
        return True
    return False


class StrategyTimeoutError(Exception):
    pass


def run_backtest_with_timeout(strategy, prices: pd.DataFrame, timeout: float):
    """Run build_signal_series + backtest in a thread, with timeout."""
    result_box = {}

    def _worker():
        try:
            sig = build_signal_series_fast(strategy, prices)
            result_box["signals"] = sig
            bt = simple_backtest(prices, sig)
            result_box["bt"] = bt
            result_box["n_signals"] = int((sig.abs() > 0).sum())
        except Exception as e:
            result_box["error"] = e
            result_box["traceback"] = traceback.format_exc(limit=5)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=timeout)
    if t.is_alive():
        raise StrategyTimeoutError(f"Backtest exceeded {timeout}s timeout")
    if "error" in result_box:
        raise result_box["error"]
    return result_box


def save_checkpoint(results: list) -> None:
    """Write results to checkpoint file for live visibility."""
    output = {"timestamp": datetime.now(timezone.utc).isoformat(), "results": results}
    CHECKPOINT_PATH.write_text(json.dumps(output, indent=2, default=str))


def main() -> None:
    prices = load_prices()
    log.info("Loaded %d bars of BTC-USD data", len(prices))

    strategy_names = list_strategies()
    results = []

    for idx, name in enumerate(sorted(strategy_names)):
        entry: dict = {
            "strategy": name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": None,
            "class_name": None,
            "parameters": None,
        }
        try:
            meta = get_strategy_metadata(name)
            entry["parameters"] = meta.get("parameters", {})
            entry["class_name"] = meta.get("class_name", None)
        except Exception:
            entry["parameters"] = None

        try:
            from quant_nanggroe.engine.strategies.registry import create_strategy

            strategy = create_strategy(name)
            if strategy is None:
                entry["status"] = "IMPORT_FAILED"
                entry["error"] = "create_strategy returned None"
                results.append(entry)
                save_checkpoint(results)
                log.info("[%d/%d] %s = IMPORT_FAILED", idx + 1, len(strategy_names), name)
                continue
            entry["class_name"] = strategy.__class__.__name__
        except Exception as e:
            entry["status"] = "IMPORT_FAILED"
            entry["error"] = str(e)
            entry["traceback"] = traceback.format_exc(limit=3)
            results.append(entry)
            save_checkpoint(results)
            log.info("[%d/%d] %s = IMPORT_FAILED: %s", idx + 1, len(strategy_names), name, str(e)[:60])
            continue

        try:
            box = run_backtest_with_timeout(strategy, prices, STRATEGY_TIMEOUT)
            bt = box["bt"]
            entry["status"] = "BACKTESTED"
            entry["signal_count"] = box["n_signals"]
            entry["profit_factor"] = bt["profit_factor"]
            entry["total_trades"] = bt["total_trades"]
            entry["total_return"] = bt["total_return"]
            entry["annual_return"] = bt["annual_return"]
            entry["sharpe"] = bt["sharpe"]
            entry["max_drawdown"] = bt["max_drawdown"]
            entry["calmar"] = bt["calmar"]
            entry["win_rate"] = bt["win_rate"]
            entry["net_pnl"] = bt["net_pnl"]
            entry["gross_win"] = bt["gross_win"]
            entry["gross_loss"] = bt["gross_loss"]
            g = gate(bt)
            entry["gate"] = g
            entry["candidate_for_tuning"] = is_candidate(bt)

            # Handle infinity PF
            if entry["profit_factor"] == float("inf"):
                entry["profit_factor"] = "inf"

            results.append(entry)
            save_checkpoint(results)
            pf_display = entry["profit_factor"] if isinstance(entry["profit_factor"], str) else f"{entry['profit_factor']:.2f}"
            log.info("[%d/%d] %s = %s  PF=%s trades=%d", idx + 1, len(strategy_names), name, g, pf_display, entry["total_trades"])
        except StrategyTimeoutError as e:
            entry["status"] = "TIMEOUT"
            entry["error"] = str(e)
            entry["gate"] = "REJECT"
            entry["candidate_for_tuning"] = False
            results.append(entry)
            save_checkpoint(results)
            log.info("[%d/%d] %s = TIMEOUT", idx + 1, len(strategy_names), name)
        except Exception as e:
            entry["status"] = "BACKTEST_FAILED"
            entry["error"] = str(e)
            entry["traceback"] = traceback.format_exc(limit=5)
            results.append(entry)
            save_checkpoint(results)
            log.info("[%d/%d] %s = BACKTEST_FAILED: %s", idx + 1, len(strategy_names), name, str(e)[:60])

    passed = [r for r in results if r.get("gate") == "PASS"]
    rejected = [r for r in results if r.get("gate") == "REJECT"]
    hold = [r for r in results if r.get("gate") == "HOLD"]
    candidates = [r for r in results if r.get("candidate_for_tuning")]

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data_file": str(DATA_PATH),
        "bar_count": len(prices),
        "total_strategies": len(strategy_names),
        "passed": len(passed),
        "rejected": len(rejected),
        "hold": len(hold),
        "candidates_for_tuning": len(candidates),
        "import_failed": sum(1 for r in results if r["status"] == "IMPORT_FAILED"),
        "backtest_failed": sum(1 for r in results if r["status"] == "BACKTEST_FAILED"),
        "timeout": sum(1 for r in results if r["status"] == "TIMEOUT"),
        "gates": {
            "PASS": "PF>=1.30 and trades>=200",
            "REJECT": "PF<1.0 or trades<200",
            "HOLD": "flat (1.0<=PF<1.30 or 200<=trades with PF>=1.30)",
        },
    }

    output = {"summary": summary, "results": results}
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(output, indent=2, default=str))
    # Remove checkpoint
    CHECKPOINT_PATH.unlink(missing_ok=True)

    print(f"\n{'='*60}")
    print(f"✅ Audit complete. Results written to {OUTPUT_PATH}")
    print(f"   Total: {len(strategy_names)} | PASS: {len(passed)} | REJECT: {len(rejected)} | HOLD: {len(hold)}")
    print(f"   Candidates: {len(candidates)} | ImportFailed: {summary['import_failed']} | Timeout: {summary['timeout']}")
    print(f"{'='*60}")

    if candidates:
        print("\n🎯 Tuning candidates (PF in [1.0, 1.30) or PF>=1.30 with <200 trades):")
        for r in sorted(candidates, key=lambda x: x.get("profit_factor", 0) if isinstance(x.get("profit_factor", 0), float) else 0, reverse=True):
            pf = r.get("profit_factor", 0)
            pf_str = f"{pf:.2f}" if isinstance(pf, float) else str(pf)
            print(f"   {r['strategy']:<25} PF={pf_str}  trades={r['total_trades']}  gate={r['gate']}")
    if failed := [r for r in results if r["status"] in ("IMPORT_FAILED", "BACKTEST_FAILED", "TIMEOUT")]:
        print("\n⚠️  Failed strategies:")
        for r in failed:
            print(f"   {r['strategy']:<25} {r['status']}: {r.get('error','')[:80]}")


if __name__ == "__main__":
    main()
