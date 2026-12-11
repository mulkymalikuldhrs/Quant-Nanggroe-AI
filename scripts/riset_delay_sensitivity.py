#!/usr/bin/env python
"""X-R1: delay-sensitivity diagnostic for a fixed long-only BTC signal.

The contract is pre-registered in
``plan/experiments/contracts/x_r1_delay_sensitivity.json``.  This script only
executes that contract: it does not tune the signal, select delays after seeing
results, or claim the source paper's execution-cost saving.

Design:
  * signal at close t: long when close[t] > close[t - lookback]
  * entry at open t + 1 + delay
  * exit at close entry + holding - 1
  * commission 2 bps + slippage 1 bps per side
  * one position at a time, long only

Usage:
    .venv/Scripts/python.exe scripts/riset_delay_sensitivity.py \
        --grid plan/experiments/contracts/x_r1_delay_sensitivity.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
DEFAULT_CONTRACT = REPO / "plan" / "experiments" / "contracts" / "x_r1_delay_sensitivity.json"
DEFAULT_REPORT = REPO / "plan" / "reports" / "X_R1_DELAY_2026-12-04.md"
OHLCV = ("open", "high", "low", "close", "volume")


# ── Contract and data ──────────────────────────────────────────────────────


def load_contract(path: Path) -> Dict[str, Any]:
    contract = json.loads(path.read_text(encoding="utf-8"))
    required = (
        "task",
        "data",
        "signal",
        "delay",
        "costs",
        "benchmark",
        "flatness_criteria",
        "negative_control",
    )
    missing = [key for key in required if key not in contract]
    if missing:
        raise ValueError(f"contract missing required keys: {missing}")
    grid = contract["delay"]["grid_bars"]
    if not grid or grid != sorted(set(grid)) or any(int(d) < 0 for d in grid):
        raise ValueError("delay.grid_bars must be a non-empty, sorted, unique, non-negative list")
    if 0 not in [int(d) for d in grid]:
        raise ValueError("delay.grid_bars must include the delay-zero reference")
    if int(contract["signal"]["holding_bars"]) < 1:
        raise ValueError("signal.holding_bars must be >= 1")
    if int(contract["signal"]["lookback_bars"]) < 1:
        raise ValueError("signal.lookback_bars must be >= 1")
    if contract.get("costs", {}).get("total_rate_per_side") is None:
        raise ValueError("costs.total_rate_per_side is required")
    return contract


def load_bars(path: Path) -> pd.DataFrame:
    bars = pd.read_csv(path, index_col=0, parse_dates=True)
    missing = [column for column in OHLCV if column not in bars.columns]
    if missing:
        raise ValueError(f"{path} missing columns: {missing}")
    bars = bars[list(OHLCV)].astype(float)
    if bars.isna().any().any():
        raise ValueError(f"{path} contains NaN values")
    if (bars[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError(f"{path} contains non-positive prices")
    if not bars.index.is_monotonic_increasing:
        raise ValueError(f"{path} index is not increasing")
    if bars.index.has_duplicates:
        raise ValueError(f"{path} index contains duplicates")
    return bars


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ── Signal and simulation ──────────────────────────────────────────────────


def momentum_signal(close: np.ndarray, lookback: int) -> np.ndarray:
    """Boolean signal at close t; never reads a future bar."""
    signal = np.zeros(len(close), dtype=bool)
    if len(close) > lookback:
        signal[lookback:] = close[lookback:] > close[:-lookback]
    return signal


def simulate_trades(
    open_prices: np.ndarray,
    close_prices: np.ndarray,
    signal: np.ndarray,
    delay: int,
    holding: int,
    cost_rate: float,
) -> Tuple[np.ndarray, List[Dict[str, Any]]]:
    """Run one delayed-entry, fixed-holding, long-only path.

    A trade is only opened when flat.  Its signal is evaluated at
    ``entry_index - 1 - delay``, so a larger delay uses a staler signal.
    """
    if delay < 0:
        raise ValueError("delay must be non-negative")
    if holding < 1:
        raise ValueError("holding must be >= 1")
    if not (0.0 <= cost_rate < 1.0):
        raise ValueError("cost_rate must be in [0, 1)")

    n = len(close_prices)
    equity = np.ones(n, dtype=float)
    trades: List[Dict[str, Any]] = []
    i = 1
    while i < n:
        signal_index = i - 1 - delay
        if signal_index >= 0 and bool(signal[signal_index]):
            exit_index = i + holding - 1
            if exit_index >= n:
                break
            base = float(equity[i - 1])
            entry_price = float(open_prices[i]) * (1.0 + cost_rate)
            exit_price = float(close_prices[exit_index]) * (1.0 - cost_rate)
            for mark in range(i, exit_index):
                equity[mark] = base * float(close_prices[mark]) / entry_price
            equity[exit_index] = base * exit_price / entry_price
            trades.append(
                {
                    "signal_index": int(signal_index),
                    "entry_index": int(i),
                    "exit_index": int(exit_index),
                    "entry_price": entry_price,
                    "exit_price": exit_price,
                    "net_return": exit_price / entry_price - 1.0,
                    "holding_bars": int(exit_index - i + 1),
                }
            )
            i = exit_index + 1
        else:
            if i > 0:
                equity[i] = equity[i - 1]
            i += 1
    return equity, trades


def max_drawdown(equity: np.ndarray) -> float:
    if len(equity) == 0:
        return 0.0
    peaks = np.maximum.accumulate(equity)
    return float(np.min(equity / peaks - 1.0))


def sharpe_from_returns(returns: np.ndarray) -> float:
    if len(returns) < 2:
        return 0.0
    std = float(np.std(returns, ddof=1))
    if std <= 1e-15:
        return 0.0
    return float(np.mean(returns) / std * math.sqrt(365.0))


def bootstrap_sharpe_ci(
    returns: np.ndarray, n_boot: int = 2000, seed: int = 20261204
) -> Optional[List[float]]:
    """iid bootstrap percentile interval; documented as not regime-aware."""
    if len(returns) < 2 or n_boot < 1:
        return None
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(returns), size=(n_boot, len(returns)))
    samples = returns[draws]
    means = samples.mean(axis=1)
    stds = samples.std(axis=1, ddof=1)
    valid = stds > 1e-15
    if not valid.any():
        return None
    sharpes = means[valid] / stds[valid] * math.sqrt(365.0)
    low, high = np.percentile(sharpes, [2.5, 97.5])
    return [round(float(low), 4), round(float(high), 4)]


def metrics_for(
    equity: np.ndarray,
    trades: Sequence[Dict[str, Any]],
    bars: pd.DataFrame,
    delay: int,
    seed: int,
    n_boot: int,
) -> Dict[str, Any]:
    returns = equity[1:] / equity[:-1] - 1.0 if len(equity) > 1 else np.array([])
    trade_returns = np.array([t["net_return"] for t in trades], dtype=float)
    gross_profit = float(trade_returns[trade_returns > 0].sum()) if len(trade_returns) else 0.0
    gross_loss = float(-trade_returns[trade_returns < 0].sum()) if len(trade_returns) else 0.0
    if gross_loss > 1e-15:
        profit_factor: Optional[float] = round(gross_profit / gross_loss, 4)
    elif gross_profit > 0:
        profit_factor = None
    else:
        profit_factor = 0.0
    exposure_days = sum(int(t["holding_bars"]) for t in trades)
    dates = [d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d) for d in bars.index]
    for trade in trades:
        trade["entry_date"] = dates[trade["entry_index"]]
        trade["exit_date"] = dates[trade["exit_index"]]
        trade["signal_date"] = dates[trade["signal_index"]]
    return {
        "delay_bars": int(delay),
        "total_trades": len(trades),
        "net_return": round(float(equity[-1] - 1.0), 6),
        "sharpe_ratio": round(sharpe_from_returns(returns), 4),
        "sharpe_ci95": bootstrap_sharpe_ci(returns, n_boot=n_boot, seed=seed),
        "max_drawdown": round(max_drawdown(equity), 6),
        "win_rate": round(float((trade_returns > 0).mean()), 4) if len(trade_returns) else None,
        "profit_factor": profit_factor,
        "exposure": round(exposure_days / len(bars), 4) if len(bars) else 0.0,
        "trades": trades,
    }


def buy_and_hold_metrics(
    bars: pd.DataFrame, cost_rate: float, seed: int, n_boot: int
) -> Dict[str, Any]:
    close = bars["close"].to_numpy(dtype=float)
    if len(close) < 2:
        raise ValueError("buy-and-hold needs at least two bars")
    entry = close[0] * (1.0 + cost_rate)
    equity = close / entry
    equity[-1] = close[-1] * (1.0 - cost_rate) / entry
    trade = {
        "signal_index": 0,
        "entry_index": 0,
        "exit_index": len(close) - 1,
        "entry_price": float(entry),
        "exit_price": float(close[-1] * (1.0 - cost_rate)),
        "net_return": float(close[-1] * (1.0 - cost_rate) / entry - 1.0),
        "holding_bars": len(close),
    }
    result = metrics_for(equity, [trade], bars, -1, seed, n_boot)
    result["delay_bars"] = None
    result["label"] = "buy_and_hold"
    return result


# ── Control, statistics, verdict ───────────────────────────────────────────


def shuffled_bars(bars: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Shuffle close-to-close log returns; synthetic control, never history."""
    close = bars["close"].to_numpy(dtype=float)
    log_returns = np.diff(np.log(close))
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(log_returns)
    synthetic_close = close[0] * np.exp(np.concatenate(([0.0], np.cumsum(shuffled))))
    synthetic = bars.copy()
    for column in ("open", "high", "low", "close"):
        synthetic[column] = synthetic_close
    return synthetic


def _rank(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=float)
    ranks[order] = np.arange(len(values), dtype=float)
    # average ties, though the delay grid has none
    unique, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    sums = np.zeros(len(unique), dtype=float)
    np.add.at(sums, inverse, ranks)
    return sums[inverse] / counts[inverse]


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    xa, ya = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(xa) < 2 or len(xa) != len(ya):
        return 0.0
    rx, ry = _rank(xa), _rank(ya)
    if rx.std() <= 1e-15 or ry.std() <= 1e-15:
        return 0.0
    return float(np.corrcoef(rx, ry)[0, 1])


def classify(
    results: Sequence[Dict[str, Any]], contract: Dict[str, Any]
) -> Dict[str, Any]:
    delays = [int(r["delay_bars"]) for r in results]
    sharpes = [float(r["sharpe_ratio"]) for r in results]
    criteria = contract["flatness_criteria"]
    early_max = int(criteria.get("early_delay_max_bars", 5))
    supported_max = float(criteria["supported_max_abs_early_delta"])
    supported_min_rho = float(criteria["supported_min_spearman"])
    falsified_max_rho = float(criteria["falsified_max_spearman"])
    falsified_min_drop = float(criteria["falsified_min_drop"])
    zero = next(s for d, s in zip(delays, sharpes) if d == 0)
    early = [s for d, s in zip(delays, sharpes) if d <= early_max]
    max_abs_early = max(abs(s - zero) for s in early)
    drop = zero - min(sharpes)
    rho = spearman(delays, sharpes)
    supported = max_abs_early <= supported_max and rho > supported_min_rho
    falsified = rho <= falsified_max_rho and drop >= falsified_min_drop
    if falsified:
        verdict = "FALSIFIED"
    elif supported:
        verdict = "SUPPORTED"
    else:
        verdict = "INCONCLUSIVE"
    return {
        "verdict": verdict,
        "zero_delay_sharpe": round(zero, 4),
        "max_abs_early_delta": round(max_abs_early, 4),
        "max_drop_from_zero": round(drop, 4),
        "spearman_delay_sharpe": round(rho, 4),
        "criteria": criteria,
    }


def evaluate(
    bars: pd.DataFrame,
    contract: Dict[str, Any],
    seed: int = 20261204,
    n_boot: int = 2000,
) -> Dict[str, Any]:
    close = bars["close"].to_numpy(dtype=float)
    open_prices = bars["open"].to_numpy(dtype=float)
    lookback = int(contract["signal"]["lookback_bars"])
    holding = int(contract["signal"]["holding_bars"])
    cost_rate = float(contract["costs"]["total_rate_per_side"])
    grid = [int(d) for d in contract["delay"]["grid_bars"]]
    signal = momentum_signal(close, lookback)

    results = []
    for delay in grid:
        equity, trades = simulate_trades(
            open_prices, close, signal, delay, holding, cost_rate
        )
        results.append(metrics_for(equity, trades, bars, delay, seed, n_boot))

    control_bars = shuffled_bars(bars, seed)
    control_close = control_bars["close"].to_numpy(dtype=float)
    control_open = control_bars["open"].to_numpy(dtype=float)
    control_signal = momentum_signal(control_close, lookback)
    control_results = []
    for delay in grid:
        equity, trades = simulate_trades(
            control_open, control_close, control_signal, delay, holding, cost_rate
        )
        control_results.append(
            metrics_for(equity, trades, control_bars, delay, seed, n_boot)
        )

    benchmark = buy_and_hold_metrics(bars, cost_rate, seed, n_boot)
    classification = classify(results, contract)
    control_classification = classify(control_results, contract)
    control_pass = control_classification["verdict"] != "FALSIFIED"
    overall = classification["verdict"] if control_pass else "CONTROL_FAILED"
    return {
        "task": contract["task"],
        "data": {
            "path": str(contract["data"]["path"]),
            "rows": int(len(bars)),
            "start": bars.index[0].strftime("%Y-%m-%d"),
            "end": bars.index[-1].strftime("%Y-%m-%d"),
            "sha256": contract["data"]["sha256"],
        },
        "contract": {
            "signal": contract["signal"],
            "delay": contract["delay"],
            "costs": contract["costs"],
        },
        "results": results,
        "benchmark": benchmark,
        "negative_control": {
            "pass": bool(control_pass),
            "classification": control_classification,
            "results": control_results,
        },
        "classification": classification,
        "overall_verdict": overall,
        "seed": seed,
        "bootstrap_resamples": n_boot,
    }


# ── Report ─────────────────────────────────────────────────────────────────


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _table(results: Sequence[Dict[str, Any]], include_delay: bool = True) -> str:
    header = "| Delay (bars) | Trades | Net return | Sharpe | 95% CI | Max DD | Win rate | PF | Exposure |"
    rule = "|---:|---:|---:|---:|---|---:|---:|---:|---:|"
    if not include_delay:
        header = "| Portfolio | Trades | Net return | Sharpe | 95% CI | Max DD | Win rate | PF | Exposure |"
        rule = "|---|---:|---:|---:|---|---:|---:|---:|---:|"
    lines = [header, rule]
    for row in results:
        ci = row.get("sharpe_ci95")
        ci_text = "n/a" if not ci else f"[{ci[0]:.2f}, {ci[1]:.2f}]"
        delay = "buy & hold" if not include_delay else str(row["delay_bars"])
        lines.append(
            "| {delay} | {trades} | {net} | {sharpe} | {ci} | {dd} | {win} | {pf} | {exp} |".format(
                delay=delay,
                trades=row["total_trades"],
                net=_fmt(row["net_return"]),
                sharpe=_fmt(row["sharpe_ratio"]),
                ci=ci_text,
                dd=_fmt(row["max_drawdown"]),
                win="n/a" if row["win_rate"] is None else f"{row['win_rate'] * 100:.1f}%",
                pf=_fmt(row["profit_factor"]),
                exp=f"{row['exposure'] * 100:.1f}%",
            )
        )
    return "\n".join(lines)


def render_report(result: Dict[str, Any], contract_path: Path) -> str:
    contract_sha = sha256_file(contract_path)
    classification = result["classification"]
    control = result["negative_control"]
    control_class = control["classification"]
    overall = result["overall_verdict"]
    lines = [
        "# X-R1 — delay-sensitivity diagnostic (2026-12-04)",
        "",
        "**Status:** executed research diagnostic. Not strategy admission, not a",
        "profitability claim. Capital remains **NO-GO**.",
        "",
        "## Pre-registration",
        "",
        f"- Contract: `{contract_path.relative_to(REPO)}`",
        f"- Contract SHA256: `{contract_sha}`",
        f"- Data: `{result['data']['path']}`",
        f"- Data SHA256: `{result['data']['sha256']}`",
        f"- Rows: {result['data']['rows']} ({result['data']['start']} .. {result['data']['end']})",
        "- The delay grid, signal, holding period, costs, null, benchmark, and",
        "  negative control were fixed before execution.",
        "",
        "## Design",
        "",
        "| Item | Value |",
        "|---|---|",
        "| Signal | 20-bar long-only time-series momentum: long at close t when close[t] > close[t-20] |",
        "| Entry | open[t+1+delay] |",
        "| Exit | close[entry + 4] (5-bar holding) |",
        "| Position | long only, one position at a time, all-in |",
        "| Costs | 2 bps commission + 1 bps slippage per side (3 bps/side) |",
        "| Delays | 0, 1, 2, 3, 5, 7, 10, 15, 20 bars |",
        "| Benchmark | buy-and-hold BTC with the same round-trip cost |",
        "| Uncertainty | iid bootstrap of daily returns, 2,000 resamples, seed 20261204 |",
        "",
        "The signal is evaluated only on information available at the signal bar.",
        "A delay makes the signal staler; it does not fabricate an intraday fill.",
        "",
        "## Results — every pre-registered delay",
        "",
        _table(result["results"]),
        "",
        "## Benchmark",
        "",
        _table([result["benchmark"]], include_delay=False),
        "",
        "## Null and pre-registered verdict",
        "",
        f"- Delay-0 Sharpe: **{classification['zero_delay_sharpe']:.4f}**",
        f"- Max absolute early (0..5 bar) Sharpe difference: **{classification['max_abs_early_delta']:.4f}**",
        f"- Max Sharpe drop from delay 0: **{classification['max_drop_from_zero']:.4f}**",
        f"- Spearman(delay, Sharpe): **{classification['spearman_delay_sharpe']:.4f}**",
        f"- Primary verdict: **{classification['verdict']}**",
        f"- Overall verdict after control: **{overall}**",
        "",
        "Pre-registered rule: SUPPORTED when the 0..5 bar maximum absolute",
        "difference is <= 0.10 and Spearman > -0.50; FALSIFIED when Spearman",
        "<= -0.80 and the drop is >= 0.30; otherwise INCONCLUSIVE.",
        "",
        "## Negative control — shuffled returns",
        "",
        f"- Control passed: **{control['pass']}**",
        f"- Control verdict: **{control_class['verdict']}**",
        f"- Control Spearman: {control_class['spearman_delay_sharpe']:.4f};",
        f"  control max drop: {control_class['max_drop_from_zero']:.4f}",
        "",
        _table(control["results"]),
        "",
        "The control shuffles close-to-close log returns and rebuilds a synthetic",
        "close path. It is a falsification check only; it is not market data and",
        "is never used as evidence about BTC.",
        "",
        "## Interpretation",
        "",
    ]
    if overall == "CONTROL_FAILED":
        lines.append(
            "The shuffled-return control reproduced a monotone delay effect. "
            "Per the pre-registration, this report does **not** issue a delay "
            "verdict; the experiment is blocked pending a control redesign."
        )
    elif overall == "FALSIFIED":
        lines.append(
            "The fixed signal shows a monotone, economically large Sharpe loss "
            "across the pre-registered delay grid. The weaker H-E1 flatness "
            "claim is falsified for this signal and sample."
        )
    elif overall == "SUPPORTED":
        lines.append(
            "Net Sharpe is flat within the pre-registered tolerance over the "
            "early delay region, and the monotone-loss falsifier did not fire. "
            "This supports the weaker H-E1 claim for this one fixed signal and "
            "sample; it is not evidence for the source paper's schedule."
        )
    else:
        lines.append(
            "The result is inconclusive under the pre-registered thresholds: "
            "the early differences or the monotone-loss statistic did not "
            "cleanly satisfy either verdict. The full grid is reported above; "
            "no delay was removed."
        )
    lines += [
        "",
        "## Limits",
        "",
        "- Single asset (BTC-USD), daily bars, long only, one fixed signal and",
        "  holding period. Results do not generalize to every strategy.",
        "- Delay is a bar shift, not an execution schedule, fill model, or",
        "  market-impact calibration.",
        "- 1,825 daily bars give limited power for small Sharpe differences; the",
        "  bootstrap interval is iid and does not correct regime dependence.",
        "- This does **not** test or reproduce the source paper's 10–17%",
        "  execution-cost saving. QNA has no fills or impact model for that claim.",
        "- Research evidence only: no strategy promotion, permission change,",
        "  risk-limit change, or capital authorization.",
        "",
        "## Reproduce",
        "",
        "```powershell",
        ".venv\\Scripts\\python.exe scripts\\riset_delay_sensitivity.py --grid plan\\experiments\\contracts\\x_r1_delay_sensitivity.json",
        ".venv\\Scripts\\python.exe -m pytest tests\\test_riset_delay_sensitivity.py -q -p no:cacheprovider",
        "```",
        "",
    ]
    return "\n".join(lines)


# ── CLI ────────────────────────────────────────────────────────────────────


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--json", action="store_true", help="print machine-readable results")
    args = parser.parse_args(argv)

    contract = load_contract(args.grid.resolve())
    data_path = (args.data or (REPO / contract["data"]["path"])).resolve()
    out_path = args.out.resolve()
    actual_sha = sha256_file(data_path)
    if actual_sha != contract["data"]["sha256"]:
        raise SystemExit(
            f"data SHA256 mismatch: contract={contract['data']['sha256']} actual={actual_sha}"
        )
    bars = load_bars(data_path)
    if len(bars) != int(contract["data"]["rows"]):
        raise SystemExit(
            f"row count mismatch: contract={contract['data']['rows']} actual={len(bars)}"
        )
    result = evaluate(bars, contract)
    report = render_report(result, args.grid.resolve())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")

    print(
        f"X-R1: {result['overall_verdict']} | "
        f"delays={len(result['results'])} | "
        f"sharpe0={result['classification']['zero_delay_sharpe']} | "
        f"spearman={result['classification']['spearman_delay_sharpe']} | "
        f"control_pass={result['negative_control']['pass']}"
    )
    print(f"report: {out_path}")
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
