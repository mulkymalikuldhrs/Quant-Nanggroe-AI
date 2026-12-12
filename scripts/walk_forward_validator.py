"""Walk-forward validator (double out-of-sample)."""

from __future__ import annotations

import itertools
import json
import logging
from typing import Any, Dict, List, Optional, Type

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def _metrics(signals: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Round-trip metrics from per-bar signals.

    A trade opens on the first BUY/SELL bar and closes when the signal leaves
    that side (flat or opposite). Counting every held bar as a "trade" would
    inflate ``oos_trades`` and let a handful of positions look like hundreds.
    A position still open on the last bar is marked to that bar's price.
    """
    returns: List[float] = []
    position: Optional[str] = None
    entry_price = 0.0
    for s in signals:
        sig = s.get("signal")
        price = float(s["price"])
        if position is None:
            if sig in ("BUY", "SELL"):
                position = sig
                entry_price = price
            continue
        if sig == position:
            continue
        ret = (price - entry_price) / (entry_price + 1e-10)
        returns.append(-ret if position == "SELL" else ret)
        if sig in ("BUY", "SELL"):
            position = sig
            entry_price = price
        else:
            position = None
            entry_price = 0.0
    if position is not None and signals:
        price = float(signals[-1]["price"])
        ret = (price - entry_price) / (entry_price + 1e-10)
        returns.append(-ret if position == "SELL" else ret)

    wins = sum(1 for r in returns if r > 0)
    pf_num = sum(r for r in returns if r > 0)
    pf_den = -sum(r for r in returns if r < 0)
    pf = pf_num / (pf_den + 1e-10)
    return {
        "trades": len(returns),
        "pf": round(pf, 4),
        "win_rate": round(wins / (len(returns) + 1e-10), 4),
    }


def _param_combinations(param_grid: Dict[str, List]) -> List[Dict[str, Any]]:
    """Cartesian product of a parameter grid, as constructor kwargs."""
    keys = list(param_grid)
    if not keys:
        return [{}]
    return [dict(zip(keys, values))
            for values in itertools.product(*(param_grid[k] for k in keys))]


def _fit_on_train(strategy: Any, train: pd.DataFrame) -> None:
    """Fit ``strategy`` on the fold's OWN training slice.

    The fit window is the argument -- this function has no access to the full
    frame, so a fold cannot be trained on bars it is scored on. Strategies
    without a ``fit`` hook are stateless and need no training.
    """
    fit = getattr(strategy, "fit", None)
    if callable(fit):
        fit(train)


def walk_forward(strategy_cls: Type, df: pd.DataFrame, param_grid: Optional[Dict[str, List]] = None,
                train_size: int = 200, test_size: int = 100, step: int = 100, purge: int = 0, warmup: int = 0) -> Dict[str, Any]:
    """Anchored walk-forward with a purged boundary.

    ``warmup`` is the strategy's label horizon (how many bars a signal's
    label consumes), not a signal-window offset. ``purge`` is the number of
    bars dropped between the end of train and the start of test. Requiring
    ``purge >= warmup`` is the contract that prevents a test bar from being
    decided from a label whose horizon overlaps it; the purge gap itself is
    what enforces that separation.
    """
    assert purge >= warmup, 'purge must be >= warmup'
    is_signals_all = []
    oos_signals_all = []
    folds = 0
    for start in range(0, len(df) - train_size - purge - test_size + 1, step):
        train = df.iloc[start: start + train_size]
        test_start = start + train_size + purge
        test = df.iloc[test_start: test_start + test_size]
        best_pf = -1.0
        best_params: Dict[str, Any] = {}
        if param_grid:
            # Refit per fold: every candidate is FITTED ON THE TRAIN SLICE and
            # scored on the train slice alone. The test window is not opened
            # until the parameters have been chosen.
            for candidate in _param_combinations(param_grid):
                try:
                    probe = strategy_cls(**candidate)
                    _fit_on_train(probe, train)
                    pf = _metrics(probe.generate_signals(train))["pf"]
                except Exception as exc:  # noqa: BLE001 - a bad combo is skipped
                    logger.warning("param combo %s failed on train: %s", candidate, exc)
                    continue
                if pf > best_pf:
                    best_pf = pf
                    best_params = candidate
        # One fresh instance per fold, fitted on this fold's train window.
        strat = strategy_cls(**best_params)
        _fit_on_train(strat, train)
        is_sig = strat.generate_signals(train)
        oos_sig = strat.generate_signals(test)
        is_signals_all.extend(is_sig)
        oos_signals_all.extend(oos_sig)
        folds += 1
    is_m = _metrics(is_signals_all)
    oos_m = _metrics(oos_signals_all)
    wfe = oos_m["pf"] / (is_m["pf"] + 1e-10)
    return {
        "is_pf": is_m["pf"],
        "oos_pf": oos_m["pf"],
        "is_trades": is_m["trades"],
        "oos_trades": oos_m["trades"],
        "walk_forward_efficiency": round(wfe, 4),
        "n_folds": folds,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--strategy", default="deep_unified_mom")
    parser.add_argument("--csv", required=True)
    args = parser.parse_args()
    import importlib
    mod = importlib.import_module("quant_nanggroe.engine.strategies." + args.strategy)
    # find the concrete strategy class (skip the abstract Strategy base)
    from quant_nanggroe.engine.strategies.base import Strategy as _BaseStrategy
    cls = None
    for attr in dir(mod):
        o = getattr(mod, attr)
        if isinstance(o, type) and attr.endswith("Strategy"):
            if o is _BaseStrategy:
                continue
            cls = o
    if cls is None:
        raise SystemExit(f"No concrete Strategy class found in module '{args.strategy}'")
    df = pd.read_csv(args.csv)
    if "close" not in df.columns and df.shape[1] > 3:
        df = df.rename(columns={df.columns[3]: "close"})
    res = walk_forward(cls, df)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
