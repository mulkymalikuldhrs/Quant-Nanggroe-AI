#!/usr/bin/env python
"""Backtest, tune, and walk-forward every registered QNA strategy.

Campaign shape (deliberately bounded and reproducible):

  1. Full-period backtest with default parameters on cached BTC-USD daily data.
  2. Bounded grid tuning on the first 70% of bars (max two numeric parameters,
     three values each, plus the default).
  3. Single holdout evaluation of the selected parameters on the last 30%.
  4. Five-fold out-of-sample evaluation with the selected parameters frozen.

This is research evidence, not strategy admission. The tuning sample is
in-sample by construction; the holdout is the only clean evaluation, and the
walk-forward folds reuse earlier bars. Capital remains NO-GO.

Usage:
    PYTHONPATH= .venv/Scripts/python scripts/campaign_strategies.py
    PYTHONPATH= .venv/Scripts/python scripts/campaign_strategies.py --only bollinger_mr,adx
"""
from __future__ import annotations

import argparse
import ast
import csv
import inspect
import itertools
import json
import os
import subprocess
import sys
import textwrap
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
DATA_FILE = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.tradeable.csv"
OUT_DIR = REPO / "data" / "strategy_campaign"
RECORDS_DIR = OUT_DIR / "records"
MIN_TUNE_TRADES = 10
MAX_CONFIGS = 10
TRAIN_FRAC = 0.70

sys.path.insert(0, str(REPO))
sys.path.insert(0, str(SCRIPTS))

from quant_nanggroe.engine.strategies import StrategyRegistry  # noqa: E402
from quant_nanggroe.engine.strategies.base import StrategyParameters  # noqa: E402
from scripts.audit_all_strategies import (  # noqa: E402
    gate_result,
    generate_notes,
    generate_signals_bar_by_bar,
    run_backtest,
    walk_forward_5fold,
)

_METRIC_FIELDS = (
    "total_trades",
    "net_pnl",
    "profit_factor",
    "win_rate",
    "sharpe_ratio",
    "max_drawdown",
    "total_return",
    "cagr",
)


def load_prices(data_file: Path = DATA_FILE) -> pd.DataFrame:
    prices = pd.read_csv(data_file, index_col=0, parse_dates=True)
    return prices[["open", "high", "low", "close", "volume"]]


def _extract_tunable_params(cls: Any) -> List[Tuple[str, Any]]:
    """Read numeric ``_parameters.get(key, default)`` declarations in source order."""
    try:
        source = textwrap.dedent(inspect.getsource(cls))
        tree = ast.parse(source)
    except Exception:
        return []

    found: List[Tuple[int, str, Any]] = []
    seen = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (
            isinstance(fn, ast.Attribute)
            and fn.attr == "get"
            and isinstance(fn.value, ast.Attribute)
            and fn.value.attr == "_parameters"
        ):
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant):
            continue
        key = node.args[0].value
        if not isinstance(key, str) or key in seen:
            continue
        default = node.args[1] if len(node.args) > 1 else None
        if not isinstance(default, ast.Constant):
            continue
        if isinstance(default.value, bool) or not isinstance(default.value, (int, float)):
            continue
        seen.add(key)
        found.append((node.lineno, key, default.value))
    found.sort(key=lambda item: item[0])
    return [(key, default) for _, key, default in found]


def _grid_values(key: str, default: Any) -> List[Any]:
    if isinstance(default, int):
        if default <= 1:
            values = [1, 2]
        elif default <= 5:
            values = [max(1, default - 1), default, default + 1]
        else:
            values = [
                max(2, int(round(default * 0.7))),
                default,
                max(2, int(round(default * 1.4))),
            ]
    elif isinstance(default, float):
        if abs(default) < 1e-9:
            return []
        factor = 2.0 if abs(default) < 0.01 else 1.25
        values = [default / factor, default, default * factor]
    else:
        return []

    cleaned: List[Any] = []
    for value in values:
        if isinstance(default, int):
            value = int(value)
        else:
            value = round(float(value), 6)
            if any(token in key for token in ("pct", "percentile")) and 0 < default <= 100:
                value = min(99.0, max(0.01, value))
        if value not in cleaned:
            cleaned.append(value)
    return cleaned


def _choose_params(cls: Any) -> List[Tuple[str, Any]]:
    params = _extract_tunable_params(cls)
    params = [p for p in params if _grid_values(p[0], p[1])]
    return params[:2]


def _valid_combo(combo: Dict[str, Any]) -> bool:
    if "fast" in combo and "slow" in combo and combo["fast"] >= combo["slow"]:
        return False
    if "min_period" in combo and "max_period" in combo and combo["min_period"] >= combo["max_period"]:
        return False
    if "min_lag" in combo and "max_lag" in combo and combo["min_lag"] >= combo["max_lag"]:
        return False
    if "oversold" in combo and "overbought" in combo and combo["oversold"] >= combo["overbought"]:
        return False
    return True


def _build_combos(cls: Any, max_configs: int) -> Tuple[List[Dict[str, Any]], List[Tuple[str, Any]]]:
    params = _choose_params(cls)
    if not params:
        return [{}], []
    values = [_grid_values(key, default) for key, default in params]
    combos: List[Dict[str, Any]] = [{}]
    for raw in itertools.product(*values):
        combo = dict(zip([p[0] for p in params], raw))
        if _valid_combo(combo) and combo not in combos:
            combos.append(combo)
        if len(combos) >= max_configs:
            break
    return combos, params


def _instantiate(cls: Any, params: Dict[str, Any]) -> Any:
    if params:
        try:
            return cls(parameters=StrategyParameters(params=dict(params)))
        except TypeError:
            return cls(**params)
    return cls()


def _evaluate(cls: Any, params: Dict[str, Any], data: pd.DataFrame) -> Dict[str, Any]:
    strategy = _instantiate(cls, params)
    signals = generate_signals_bar_by_bar(strategy, data)
    result = run_backtest(data, signals)
    return result["metrics"]


def _metric_subset(metrics: Dict[str, Any]) -> Dict[str, Any]:
    return {key: metrics.get(key) for key in _METRIC_FIELDS}


def _rank_key(trial: Dict[str, Any]) -> Tuple[Any, ...]:
    metrics = trial.get("metrics") or {}
    trades = int(metrics.get("total_trades") or 0)
    sharpe = float(metrics.get("sharpe_ratio") or 0.0)
    pf = float(metrics.get("profit_factor") or 0.0)
    ret = float(metrics.get("total_return") or 0.0)
    if trades < MIN_TUNE_TRADES:
        return (0, trades, sharpe, pf, ret)
    return (1, sharpe, pf, ret)


def run_worker(name: str, out_path: Path, max_configs: int, data_file: Path) -> None:
    prices = load_prices(data_file)
    split = int(len(prices) * TRAIN_FRAC)
    train = prices.iloc[:split]
    test = prices.iloc[split:]

    cls = StrategyRegistry.get(name)
    base: Dict[str, Any] = {
        "strategy": name,
        "data_bars": int(len(prices)),
        "train_bars": int(len(train)),
        "test_bars": int(len(test)),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    if cls is None:
        base.update({"error": "not registered", "verdict": "REJECT"})
        _write_json(out_path, base)
        return

    combos, params = _build_combos(cls, max_configs)
    base["tunable_params"] = [
        {"name": key, "default": default, "values": _grid_values(key, default)}
        for key, default in params
    ]

    trials: List[Dict[str, Any]] = []
    for combo in combos:
        trial: Dict[str, Any] = {"params": combo}
        try:
            metrics = _evaluate(cls, combo, train)
            trial["metrics"] = _metric_subset(metrics)
            trial["score"] = list(_rank_key(trial))
        except Exception as exc:  # fail closed per trial, keep the campaign alive
            trial["error"] = f"{type(exc).__name__}: {exc}"
            trial["score"] = [0, 0, 0, 0, 0]
        trials.append(trial)

    best = max(trials, key=_rank_key)
    best_params = best.get("params") or {}
    base["tuning"] = {
        "split": "first 70% train / last 30% holdout",
        "min_trades": MIN_TUNE_TRADES,
        "max_configs": max_configs,
        "trials": trials,
        "selected_params": best_params,
        "selected_on": "train sharpe (min 10 trades); fallback most trades",
    }

    try:
        oos_metrics = _evaluate(cls, best_params, test)
        base["holdout"] = _metric_subset(oos_metrics)
    except Exception as exc:
        base["holdout"] = {"error": f"{type(exc).__name__}: {exc}"}
        oos_metrics = {}

    try:
        base["default_full"] = _metric_subset(_evaluate(cls, {}, prices))
    except Exception as exc:
        base["default_full"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        full_metrics = _evaluate(cls, best_params, prices)
        base["full_backtest"] = _metric_subset(full_metrics)
    except Exception as exc:
        base["full_backtest"] = {"error": f"{type(exc).__name__}: {exc}"}
        full_metrics = {}

    try:
        wf = walk_forward_5fold(cls, prices, strategy_params=best_params)
        base["walk_forward"] = {
            "aggregate": wf.get("aggregate", {}),
            "folds": wf.get("folds", []),
        }
    except Exception as exc:
        base["walk_forward"] = {"error": f"{type(exc).__name__}: {exc}", "aggregate": {}}

    try:
        base["verdict"] = gate_result(full_metrics, base["walk_forward"].get("aggregate", {}))
    except Exception:
        base["verdict"] = "REJECT"
    try:
        base["notes"] = generate_notes(full_metrics, cls)
    except Exception:
        base["notes"] = "notes unavailable"

    base["finished_at"] = datetime.now(timezone.utc).isoformat()
    _write_json(out_path, base)


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def run_campaign(
    only: Optional[List[str]],
    timeout: int,
    max_configs: int,
    data_file: Path,
    resume: bool = False,
) -> List[Dict[str, Any]]:
    names = sorted(StrategyRegistry.list_strategies())
    if only:
        wanted = {name.strip() for name in only if name.strip()}
        names = [name for name in names if name in wanted]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    total = len(names)
    for index, name in enumerate(names, 1):
        record_path = RECORDS_DIR / f"{name}.json"
        if resume and record_path.exists():
            try:
                results.append(json.loads(record_path.read_text(encoding="utf-8")))
                print(f"[{index}/{total}] {name} ... cached", flush=True)
                continue
            except json.JSONDecodeError:
                pass
        started = time.time()
        tmp = OUT_DIR / f"_worker_{name}.json"
        print(f"[{index}/{total}] {name} ...", flush=True)
        env = {**os.environ, "PYTHONPATH": f"{REPO};{SCRIPTS}"}
        cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            name,
            "--out",
            str(tmp),
            "--max-configs",
            str(max_configs),
            "--data",
            str(data_file),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
                cwd=str(REPO),
            )
            if tmp.exists():
                record = json.loads(tmp.read_text(encoding="utf-8"))
                tmp.unlink(missing_ok=True)
            else:
                record = {
                    "strategy": name,
                    "error": f"worker produced no output (exit {proc.returncode})",
                    "stderr": (proc.stderr or "")[-2000:],
                    "verdict": "REJECT",
                }
        except subprocess.TimeoutExpired:
            record = {"strategy": name, "error": f"timeout after {timeout}s", "verdict": "REJECT"}
            tmp.unlink(missing_ok=True)
        except Exception as exc:
            record = {"strategy": name, "error": f"{type(exc).__name__}: {exc}", "verdict": "REJECT"}
            tmp.unlink(missing_ok=True)

        record["elapsed_sec"] = round(time.time() - started, 2)
        results.append(record)
        _write_json(record_path, record)
        print(
            f"    -> {record.get('verdict', 'ERROR')} "
            f"full_trades={((record.get('full_backtest') or {}).get('total_trades'))} "
            f"oos_sharpe={((record.get('holdout') or {}).get('sharpe_ratio'))} "
            f"({record['elapsed_sec']}s)",
            flush=True,
        )

    return results


def _csv_row(record: Dict[str, Any]) -> Dict[str, Any]:
    full = record.get("full_backtest") or {}
    oos = record.get("holdout") or {}
    wf = (record.get("walk_forward") or {}).get("aggregate") or {}
    selected = (record.get("tuning") or {}).get("selected_params") or {}
    return {
        "strategy": record.get("strategy"),
        "verdict": record.get("verdict"),
        "selected_params": json.dumps(selected, sort_keys=True),
        "full_trades": full.get("total_trades"),
        "full_pf": full.get("profit_factor"),
        "full_sharpe": full.get("sharpe_ratio"),
        "full_return": full.get("total_return"),
        "full_maxdd": full.get("max_drawdown"),
        "oos_trades": oos.get("total_trades"),
        "oos_pf": oos.get("profit_factor"),
        "oos_sharpe": oos.get("sharpe_ratio"),
        "oos_return": oos.get("total_return"),
        "oos_maxdd": oos.get("max_drawdown"),
        "wf_trades": wf.get("total_oos_trades"),
        "wf_avg_sharpe": wf.get("avg_oos_sharpe"),
        "wf_fold_profit_share": wf.get("fold_profit_share"),
        "error": record.get("error"),
        "elapsed_sec": record.get("elapsed_sec"),
    }


def write_outputs(results: List[Dict[str, Any]], data_file: Path, max_configs: int) -> None:
    try:
        source = str(data_file.resolve().relative_to(REPO)).replace("\\", "/")
    except ValueError:
        source = str(data_file)
    prices = load_prices(data_file)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_source": source,
        "data_bars": int(len(prices)),
        "data_start": str(prices.index.min().date()),
        "data_end": str(prices.index.max().date()),
        "train_frac": TRAIN_FRAC,
        "max_configs": max_configs,
        "min_tune_trades": MIN_TUNE_TRADES,
        "capital_status": "NO-GO",
        "disclaimer": "Research evidence only. Tuning is in-sample; holdout is one clean slice. Not an admission or edge claim.",
        "results": results,
    }
    _write_json(OUT_DIR / "campaign.json", payload)

    rows = [_csv_row(record) for record in results]
    with (OUT_DIR / "campaign.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ["strategy"])
        writer.writeheader()
        writer.writerows(rows)

    ranked = [
        row for row in rows
        if row["oos_sharpe"] is not None and (row["oos_trades"] or 0) >= MIN_TUNE_TRADES
    ]
    ranked.sort(key=lambda row: float(row["oos_sharpe"]), reverse=True)
    verdicts: Dict[str, int] = {}
    for record in results:
        verdicts[record.get("verdict", "ERROR")] = verdicts.get(record.get("verdict", "ERROR"), 0) + 1

    lines = [
        "# Strategy Campaign — Backtest / Tuning / Walk-Forward",
        "",
        f"- Generated: {payload['generated_at']}",
        f"- Data: `{payload['data_source']}` ({payload['data_bars']} daily bars, "
        f"{payload['data_start']} .. {payload['data_end']})",
        f"- Tuning: first {int(TRAIN_FRAC * 100)}% of bars, max {max_configs} configs per strategy",
        f"- Holdout: last {int((1 - TRAIN_FRAC) * 100)}% of bars",
        "- Capital: **NO-GO**. Research evidence only; not an admission or edge claim.",
        "",
        "## Verdict counts",
        "",
    ]
    for verdict, count in sorted(verdicts.items()):
        lines.append(f"- {verdict}: {count}")
    lines += [
        "",
        f"## Top holdout results (Sharpe, >= {MIN_TUNE_TRADES} trades)",
        "",
        "| Strategy | OOS Sharpe | OOS PF | OOS Return | OOS Trades | Full PF | Full Trades | Verdict |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in ranked[:20]:
        lines.append(
            f"| {row['strategy']} | {row['oos_sharpe']:.3f} | {row['oos_pf']} | "
            f"{row['oos_return']} | {row['oos_trades']} | {row['full_pf']} | "
            f"{row['full_trades']} | {row['verdict']} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        f"- Single asset (BTC-USD daily), {payload['data_bars']} bars, long-only execution in the harness.",
        "- Tuning selects parameters on the first 70%; the last 30% is the only clean holdout.",
        "- Five-fold results freeze the selected parameters and reuse earlier bars.",
        "- Strategies requiring multi-symbol, fundamental, news, or alternative data may report zero trades.",
        "- Costs: 0.02% commission (COMMISSION_RATE=0.0002) and 1 bps slippage, 2% stop / 3% target from the audit harness.",
    ]
    (OUT_DIR / "campaign.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", help="internal: run one strategy worker")
    parser.add_argument("--out", type=Path, help="internal: worker output path")
    parser.add_argument("--only", help="comma-separated strategy names")
    parser.add_argument("--timeout", type=int, default=600, help="per-strategy timeout seconds")
    parser.add_argument("--max-configs", type=int, default=MAX_CONFIGS)
    parser.add_argument(
        "--data",
        type=Path,
        default=DATA_FILE,
        help="OHLCV CSV with date,open,high,low,close,volume",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse data/strategy_campaign/records/<name>.json when present",
    )
    args = parser.parse_args()

    if args.worker:
        if not args.out:
            parser.error("--worker requires --out")
        run_worker(args.worker, args.out, args.max_configs, args.data)
        return 0

    only = args.only.split(",") if args.only else None
    results = run_campaign(only, args.timeout, args.max_configs, args.data, args.resume)
    write_outputs(results, args.data, args.max_configs)
    print(f"\nWrote {OUT_DIR / 'campaign.json'}")
    print(f"Wrote {OUT_DIR / 'campaign.csv'}")
    print(f"Wrote {OUT_DIR / 'campaign.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
