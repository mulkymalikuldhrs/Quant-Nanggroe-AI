#!/usr/bin/env python3
"""Pre-registered walk-forward parameter grid for weak strategies.

Research-only. The cached OHLCV is not admission evidence, so this script
stamps every output ``RESEARCH_ONLY_UNVERIFIED_DATA`` and never writes
strategy state, the lifecycle ledger, or ``data/trading_permission.json``.

Selection rule is fixed before running: score every candidate on the training
slice only, pick the candidate with the highest mean training Sharpe, then
report that candidate's untouched test-slice result. All candidates are
written to the output, including losers, so the trial count is auditable.

Usage:
    python scripts/tune_walkforward_grid.py --from-walkforward-results \
        results/walkforward_all_2026-12-11.json --threshold 0.0 \
        --output results/tuning_grid_2026-12-12.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from walkforward_runner import (  # noqa: E402
    CACHE_DIR,
    _compute_sharpe_from_signal,
    _load_market_data,
    create_walkforward_windows,
)

from quant_nanggroe.engine.strategies import StrategyRegistry  # noqa: E402
from quant_nanggroe.engine.strategies.base import StrategyParameters  # noqa: E402

logger = logging.getLogger("tune_walkforward_grid")

FACTORS = (0.5, 0.8, 1.2, 2.0)
MAX_PARAMS = 6


@dataclass(frozen=True)
class Candidate:
    label: str
    params: dict[str, Any]


def _parameter_items(value: Any) -> list[tuple[str, Any]]:
    if hasattr(value, "items"):
        return list(value.items())
    if hasattr(value, "__dict__"):
        return list(vars(value).items())
    return []


def _numeric_baseline(strategy: Any) -> dict[str, float | int]:
    values: dict[str, float | int] = {}
    getter = getattr(strategy, "get_parameters", None)
    if callable(getter):
        for key, value in _parameter_items(getter()):
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)):
                values[str(key)] = value
    for key, value in vars(strategy).items():
        if key.startswith("_") or key in values:
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)):
            values[key] = value
    return dict(sorted(values.items()))


def _proposed(value: float | int, factor: float) -> float | int:
    if isinstance(value, int):
        proposed = max(1, int(round(value * factor)))
        if proposed == value:
            proposed = value + (1 if factor >= 1 else -1)
        return max(1, proposed)
    return float(value) * factor


def _candidates(baseline: dict[str, float | int]) -> list[Candidate]:
    out = [Candidate("baseline", dict(baseline))]
    for key in list(baseline)[:MAX_PARAMS]:
        for factor in FACTORS:
            proposed = _proposed(baseline[key], factor)
            label = f"{key}*{factor:g}"
            out.append(Candidate(label, {**baseline, key: proposed}))
    return out


def _apply(strategy: Any, params: dict[str, Any]) -> None:
    strategy._parameters = StrategyParameters(params=dict(params))
    for key, value in params.items():
        if key in vars(strategy) or not key.startswith("_"):
            try:
                setattr(strategy, key, value)
            except (AttributeError, TypeError):
                pass


def _evaluate(
    strategy_class: Any,
    params: dict[str, Any],
    window: dict[str, Any],
) -> dict[str, float] | None:
    try:
        strategy = strategy_class()
    except Exception as exc:  # noqa: BLE001 - recorded, not hidden
        raise RuntimeError(f"construct failed: {exc}") from exc
    _apply(strategy, params)
    fit = getattr(strategy, "fit", None)
    if callable(fit):
        fit(window["train"])
    train_signal = strategy.generate_signal(window["train"])
    test_signal = strategy.generate_signal(window["test"])
    train = _compute_sharpe_from_signal(train_signal, window["train"])
    test = _compute_sharpe_from_signal(test_signal, window["test"])
    return {
        "train_sharpe": round(float(train["sharpe"]), 4),
        "test_sharpe": round(float(test["sharpe"]), 4),
        "train_return": round(float(train["total_return"]), 4),
        "test_return": round(float(test["total_return"]), 4),
        "test_bars": int(test.get("bars", 0)),
    }


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _selection(
    strategy_class: Any,
    baseline: dict[str, float | int],
    windows: list[dict[str, Any]],
) -> dict[str, Any]:
    trials = []
    for candidate in _candidates(baseline):
        fold_metrics = []
        error = None
        for window in windows:
            try:
                metrics = _evaluate(strategy_class, candidate.params, window)
            except Exception as exc:  # noqa: BLE001
                error = str(exc)
                break
            if metrics is not None:
                fold_metrics.append(metrics)
        if error is not None or not fold_metrics:
            trials.append({
                "label": candidate.label,
                "params": candidate.params,
                "status": "FAILED",
                "error": error or "no folds",
            })
            continue
        trials.append({
            "label": candidate.label,
            "params": candidate.params,
            "status": "MEASURED",
            "mean_train_sharpe": _mean([m["train_sharpe"] for m in fold_metrics]),
            "mean_test_sharpe": _mean([m["test_sharpe"] for m in fold_metrics]),
            "mean_test_return": _mean([m["test_return"] for m in fold_metrics]),
            "folds": fold_metrics,
        })

    measured = [t for t in trials if t["status"] == "MEASURED"]
    if not measured:
        return {"status": "FAILED", "trials": trials, "reason": "no measured candidate"}
    # Selection uses training Sharpe only. The test column is untouched.
    selected = max(measured, key=lambda t: t["mean_train_sharpe"])
    baseline_trial = next((t for t in measured if t["label"] == "baseline"), None)
    return {
        "status": "MEASURED",
        "selected": selected,
        "baseline": baseline_trial,
        "delta_test_sharpe": round(
            selected["mean_test_sharpe"] - (baseline_trial["mean_test_sharpe"] if baseline_trial else 0.0),
            4,
        ),
        "trials": trials,
    }


def _dataset_fingerprint() -> dict[str, Any]:
    from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv

    best_path: Path | None = None
    best_rows = -1
    for path in sorted(CACHE_DIR.glob("*.csv")):
        try:
            frame = read_ohlcv_csv(path)
        except Exception:  # noqa: BLE001 - mirrors the loader's skip rule
            continue
        if {"open", "high", "low", "close", "volume"} - set(frame.columns):
            continue
        if len(frame) > best_rows:
            best_path, best_rows = path, len(frame)
    if best_path is None:
        return {"cache_dir": str(CACHE_DIR), "file": None}
    digest = hashlib.sha256(best_path.read_bytes()).hexdigest()
    sidecar = best_path.with_suffix(best_path.suffix + ".provenance.json")
    provenance: dict[str, Any] = {}
    if sidecar.is_file():
        try:
            provenance = json.loads(sidecar.read_text())
        except (OSError, json.JSONDecodeError):
            provenance = {"unreadable": True}
    return {
        "cache_dir": str(CACHE_DIR),
        "file": best_path.name,
        "sha256": digest,
        "rows_parsed": best_rows,
        "provenance": provenance,
        "admission_eligible": provenance.get("admission_eligible") is True,
    }


def _names_from_results(path: Path, threshold: float) -> list[str]:
    payload = json.loads(path.read_text())
    rows = payload.get("results", payload if isinstance(payload, list) else [])
    names = [
        row["name"]
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("avg_test_sharpe"), (int, float))
        and float(row["avg_test_sharpe"]) <= threshold
    ]
    return sorted(set(names))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategies", default=None, help="Comma-separated names; overrides results filter")
    parser.add_argument("--from-walkforward-results", default="results/walkforward_all_2026-12-11.json")
    parser.add_argument("--threshold", type=float, default=0.0, help="Select names with avg_test_sharpe <= threshold")
    parser.add_argument("--max-strategies", type=int, default=None)
    parser.add_argument("--output", default="results/tuning_grid_2026-12-12.json")
    parser.add_argument("--append", action="store_true", help="Merge into an existing output file")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    data = _load_market_data()
    if data is None or data.empty:
        logger.error("No cached OHLCV; refusing to tune on fabricated data.")
        return 2
    windows = create_walkforward_windows(data)
    if not windows:
        logger.error("Insufficient data for walk-forward windows.")
        return 2

    if args.strategies:
        names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    else:
        result_path = REPO / args.from_walkforward_results
        if not result_path.is_file():
            logger.error("Walk-forward results not found: %s", result_path)
            return 2
        names = _names_from_results(result_path, args.threshold)
    if args.max_strategies:
        names = names[: args.max_strategies]
    if not names:
        logger.error("No strategies selected.")
        return 2

    fingerprint = _dataset_fingerprint()
    records: dict[str, Any] = {}
    failures: dict[str, str] = {}
    output = REPO / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.append and output.is_file():
        prior = json.loads(output.read_text())
        if prior.get("schema") != "qna.tuning_grid.v1":
            logger.error("Refusing to append to foreign schema: %s", output)
            return 2
        records.update(prior.get("results", {}))
        failures.update(prior.get("failures", {}))

    def persist(status: str) -> None:
        measured_now = [r for r in records.values() if r.get("status") == "MEASURED"]
        payload = {
            "schema": "qna.tuning_grid.v1",
            "status": status,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "evidence": "RESEARCH_ONLY_UNVERIFIED_DATA" if not fingerprint["admission_eligible"] else "MEASURED",
            "admission_eligible": False,
            "data": fingerprint,
            "selection_rule": "max mean train Sharpe; test slice untouched",
            "grid": {"factors": list(FACTORS), "max_params": MAX_PARAMS, "one_at_a_time": True},
            "n_strategies": len(records),
            "n_trials": sum(len(r.get("trials", [])) for r in records.values()),
            "n_measured": len(measured_now),
            "improved_test_positive": sum(
                1 for r in measured_now if r.get("selected", {}).get("mean_test_sharpe", 0.0) > 0
            ),
            "results": records,
            "failures": failures,
            "capital_status": "NO-GO",
            "promotion": "NONE",
        }
        temp = output.with_suffix(output.suffix + ".tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        temp.replace(output)

    for index, name in enumerate(names, 1):
        logger.info("[%d/%d] %s", index, len(names), name)
        if name in records:
            logger.info("  already recorded, skipping")
            continue
        failures.pop(name, None)
        strategy_class = StrategyRegistry.get(name)
        if strategy_class is None:
            failures[name] = "not registered"
            persist("IN_PROGRESS")
            continue
        try:
            baseline = _numeric_baseline(strategy_class())
        except Exception as exc:  # noqa: BLE001
            failures[name] = f"construct failed: {exc}"
            persist("IN_PROGRESS")
            continue
        if not baseline:
            failures[name] = "no numeric parameter discovered"
            persist("IN_PROGRESS")
            continue
        records[name] = {
            "baseline_params": baseline,
            "window_count": len(windows),
            **_selection(strategy_class, baseline, windows),
        }
        persist("IN_PROGRESS")

    persist("COMPLETE")
    logger.info(
        "Wrote %s: %d strategies, %d trials, %d measured",
        output,
        len(records),
        sum(len(r.get("trials", [])) for r in records.values()),
        sum(1 for r in records.values() if r.get("status") == "MEASURED"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
