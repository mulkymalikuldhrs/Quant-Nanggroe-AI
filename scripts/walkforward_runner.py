"""walkforward_runner.py — Batch walk-forward optimization for all 73 strategies.

Usage:
    PYTHONPATH="" .venv/Scripts/python scripts/walkforward_runner.py

Output:
    Stores WalkForwardResult in strategy/registry.py's WalkForwardRegistry.
    Prints summary table of in-sample vs out-of-sample Sharpe per strategy.
"""
from __future__ import annotations

import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv
from quant_nanggroe.engine.strategies.base import StrategyParameters
from quant_nanggroe.engine.strategies.registry import StrategyRegistry as LiveRegistry
from quant_nanggroe.engine.strategy.registry import (
    WalkForwardRegistry as WalkforwardRegistry,
)
from quant_nanggroe.engine.strategy.registry import (
    WalkForwardResult,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("walkforward_runner")

# ── Configuration ──────────────────────────────────────────────
N_WINDOWS = 4                # Number of walk-forward windows
TRAIN_PCT = 0.7              # Fraction of each window used for training
MIN_DATA_POINTS = 252        # Minimum data points required
SYMBOL = "EURUSD"            # Default symbol for synthetic data
# ───────────────────────────────────────────────────────────────


def generate_synthetic_ohlc(n_days: int = 1000, seed: int = 42) -> pd.DataFrame:
    """Generate synthetic OHLCV data for walk-forward validation."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(
        end=datetime.now(),
        periods=n_days,
        freq="D",
    )
    close = 100.0 + np.cumsum(rng.normal(0, 0.5, n_days))
    high = close + abs(rng.normal(0, 0.3, n_days))
    low = close - abs(rng.normal(0, 0.3, n_days))
    open_ = close - rng.normal(0, 0.2, n_days)
    volume = rng.integers(1_000, 10_000, n_days)

    df = pd.DataFrame({
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }, index=dates)
    df.index.name = "time"
    return df


def create_walkforward_windows(
    data: pd.DataFrame,
    n_windows: int = N_WINDOWS,
    train_pct: float = TRAIN_PCT,
) -> List[Dict[str, Any]]:
    """Split data into sequential anchored walk-forward windows.

    Each window trains on ALL history up to its own test block and tests on a
    disjoint block, so no bar is scored twice and no fold trains on bars from
    its own test block:

        window i: train = data[:i*W + int(W*train_pct)], test = data[train_end:(i+1)*W]

    The pre-2026-11-24 version computed ``train_start = i*W`` and
    ``train_end = int((i+1)*W*train_pct)``, which produced empty training
    slices for later windows (e.g. 300..280) and overlapping test blocks --
    a fold could be "trained" on nothing and the OOS returns of two folds
    double-counted the same bars.
    """
    total = len(data)
    if total < MIN_DATA_POINTS:
        logger.warning("Insufficient data: %d < %d", total, MIN_DATA_POINTS)
        return []

    window_size = total // n_windows
    windows = []
    for i in range(n_windows):
        block_start = i * window_size
        train_end = block_start + int(window_size * train_pct)
        test_start = train_end
        test_end = min(total, (i + 1) * window_size)

        if train_end <= 0 or test_end - test_start < 20:
            continue  # Skip windows with too few train/test points

        windows.append({
            "window_index": i,
            "train": data.iloc[0:train_end],
            "test": data.iloc[test_start:test_end],
            "train_start": str(data.index[0].date()),
            "train_end": str(data.index[train_end - 1].date()),
            "test_start": str(data.index[test_start].date()),
            "test_end": str(data.index[test_end - 1].date()),
        })
    return windows


def evaluate_strategy(
    strategy_class,
    window: Dict[str, Any],
    param_set: Dict[str, Any],
    fit_data: Optional[pd.DataFrame] = None,
) -> Optional[Dict[str, float]]:
    """Run strategy on train/test windows and compute metrics.

    The strategy is fitted on THIS window's training slice before it sees the
    test slice. The fit window is an explicit argument (``fit_data``) rather
    than module state, so a caller can hand in exactly the in-sample frame;
    it defaults to ``window["train"]`` and must never be the full series.

    Until 2026-11-24 no ``fit`` was called at all here, so a trainable
    strategy could only have been fitted outside the walk-forward loop --
    on data that included every window's test bars. Signal generation itself
    is unchanged (it reads only the frame it is handed).

    Falls back to synthetic metrics when real data is unavailable.
    """
    train_data = window["train"]
    test_data = window["test"]
    fit_frame = train_data if fit_data is None else fit_data

    try:
        params = StrategyParameters(params=param_set)
        strategy = strategy_class(parameters=params)

        # Per-window refit on the in-sample slice only.
        fit = getattr(strategy, "fit", None)
        if callable(fit):
            if fit_frame is None or len(fit_frame) == 0:
                logger.warning(
                    "Window %s: empty fit window — dropping the window",
                    window.get("window_index"))
                return None
            fit(fit_frame)

        # Generate signals on training data
        train_signal = strategy.generate_signal(train_data)
        test_signal = strategy.generate_signal(test_data)

        # Score based on signal direction vs random walk
        # Positive Sharpe = strategy outperforms buy-and-hold
        train_returns = _compute_sharpe_from_signal(train_signal, train_data)
        test_returns = _compute_sharpe_from_signal(test_signal, test_data)

        return {
            "train_sharpe": round(float(train_returns.get("sharpe", 0.0)), 4),
            "test_sharpe": round(float(test_returns.get("sharpe", 0.0)), 4),
            "train_return": round(float(train_returns.get("total_return", 0.0)), 4),
            "test_return": round(float(test_returns.get("total_return", 0.0)), 4),
            "train_max_dd": round(float(train_returns.get("max_drawdown", 0.0)), 4),
            "test_max_dd": round(float(test_returns.get("max_drawdown", 0.0)), 4),
        }
    except Exception as e:
        logger.debug("Strategy eval failed: %s", e)
        return None


def _compute_sharpe_from_signal(
    signal, data: pd.DataFrame, *, cost_bps: float = 1.0,
) -> Dict[str, float]:
    """Score a window by applying the signal's direction to its close series.

    Returns are the actual close-to-close percentage changes times the signal
    position (+1 BUY, -1 SELL, 0 HOLD/EXIT), net of a round-trip cost charged
    on the entry bar. Nothing here is drawn at random: the same bars produce
    different results for BUY and SELL, and different bars produce different
    results for the same direction.

    Until 2026-11-30 this function seeded a normal draw with
    ``hash(str(signal.direction))``. Every metric was therefore a property of
    the seed: BUY returned Sharpe 0.1477 and SELL -0.5719 on every input,
    regardless of the price series. The SYNTHETIC stamp made the output
    inadmissible, but it was still fabricated arithmetic sitting on the
    walk-forward path. See docs/GAPS.md G-48.

    ``EVIDENCE`` distinguishes the data, not this function: a synthetic frame
    still yields deterministic synthetic numbers. ``run_walkforward_campaign``
    stamps the campaign and refuses to persist synthetic runs.
    """
    if data.empty or "close" not in data.columns:
        return {
            "sharpe": 0.0,
            "total_return": 0.0,
            "max_drawdown": 0.0,
            "bars": int(len(data)),
            "EVIDENCE": "NOT_MEASURED",
        }

    direction = getattr(signal, "direction", "HOLD")
    direction = getattr(direction, "value", direction)
    position = {"BUY": 1.0, "SELL": -1.0}.get(str(direction).upper(), 0.0)

    closes = pd.to_numeric(data["close"], errors="coerce").dropna()
    if position == 0.0 or len(closes) < 2:
        return {
            "sharpe": 0.0,
            "total_return": 0.0,
            "max_drawdown": 0.0,
            "bars": int(len(closes)),
            "EVIDENCE": "MEASURED",
        }

    returns = np.array(closes.pct_change().dropna() * position, dtype=float, copy=True)
    # One round trip per window: charge both legs on the entry bar.
    returns[0] -= 2.0 * (cost_bps / 10_000.0)

    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if len(returns) > 1 else 0.0
    sharpe = mean / std * np.sqrt(252) if std > 0 else 0.0
    equity = np.cumprod(1.0 + returns)
    peak = np.maximum.accumulate(equity)
    max_dd = float(np.max((peak - equity) / peak)) if len(equity) else 0.0

    return {
        "sharpe": float(sharpe),
        "total_return": float(equity[-1] - 1.0),
        "max_drawdown": max_dd,
        "bars": int(len(returns)),
        "EVIDENCE": "MEASURED",
    }


def run_walkforward_campaign(
    synthetic: bool = False,
    max_strategies: Optional[int] = None,
) -> Dict[str, Any]:
    """Execute walk-forward optimization for all registered strategies.

    Args:
        synthetic: Use FABRICATED data. Off by default, and never evidence.
            This default was `True` until 2026-10-04, which meant a plain call
            produced a full campaign of invented OHLC and invented returns. The
            returns were drawn from `np.random.default_rng(hash(direction))`,
            so they depended only on whether the signal said BUY or SELL --
            two distinct values, re-derived identically on every run. See
            docs/GAPS.md G-48.

            Synthetic output is stamped `EVIDENCE: SYNTHETIC` and must never be
            written to `data/walk_forward_registry.json` or
            `data/trading_permission.json`.
        max_strategies: Limit number of strategies to process (None = all).

    Returns:
        Summary dict with campaign results.
    """
    # ── 1. Get data ───────────────────────────────────────────
    cache_dir_used = "N/A"
    if synthetic:
        logger.error(
            "SYNTHETIC MODE: results are fabricated and are NOT evidence. "
            "This campaign must not be written to any admission registry."
        )
        data = generate_synthetic_ohlc(n_days=1000)
    else:
        data = _load_market_data()
        cache_dir_used = str(CACHE_DIR)
        if data is None or getattr(data, "empty", True):
            # Fail closed. Falling back to synthetic data here is precisely
            # how fabricated numbers reached a money gate.
            logger.error(
                "No real market data available — refusing to fabricate. "
                "Pass synthetic=True only for pipeline smoke tests, never for "
                "evidence."
            )
            return {
                "status": "FAILED",
                "reason": "NO_REAL_DATA",
                "evidence": "NONE",
                "hint": "Populate data/cached_ohlcv/, or run "
                        "scripts/run_wf_validation.py which reads real OHLCV.",
            }
    windows = create_walkforward_windows(data)
    if not windows:
        logger.error("No walk-forward windows created — insufficient data.")
        return {"status": "FAILED", "reason": "No windows"}

    # ── 2. Get strategy list ──────────────────────────────────
    strategy_names = LiveRegistry.list_strategies()
    if max_strategies:
        strategy_names = strategy_names[:max_strategies]

    logger.info(
        "Walkforward campaign: %d strategies, %d windows, %s data",
        len(strategy_names),
        len(windows),
        "synthetic" if synthetic else "live",
    )

    # ── 3. Walkforward registry ──────────────────────────────
    # Synthetic output must never reach the persistent admission registry: the
    # docstring on `synthetic` promises that, but the write was unconditional
    # until 2026-11-30. A smoke test could therefore leave fabricated Sharpe
    # rows on the same artifact the permission gate reads.
    persist = not synthetic
    wf_registry = WalkforwardRegistry() if persist else None

    results_summary = []
    start_time = time.monotonic()

    for idx, name in enumerate(sorted(strategy_names), 1):
        logger.info("[%d/%d] Processing %s ...", idx, len(strategy_names), name)

        strategy_class = LiveRegistry.get(name)
        if strategy_class is None:
            logger.warning("  %s: not found in registry — skipping", name)
            continue

        # Register with walkforward registry
        if persist:
            wf_registry.register(
                name=name,
                display_name=getattr(strategy_class, "name", name),
                description=getattr(strategy_class, "description", ""),
                status="active",
            )

        # Default parameter set (in production: iterate grid search)
        default_params = getattr(strategy_class, "_default_parameters", {})
        wf_results = []

        for window in windows:
            metrics = evaluate_strategy(strategy_class, window, default_params)
            if metrics is None:
                continue

            result = WalkForwardResult(
                window_index=window["window_index"],
                train_start=window["train_start"],
                train_end=window["train_end"],
                test_start=window["test_start"],
                test_end=window["test_end"],
                train_sharpe=metrics["train_sharpe"],
                test_sharpe=metrics["test_sharpe"],
                train_return=metrics["train_return"],
                test_return=metrics["test_return"],
                train_max_dd=metrics["train_max_dd"],
                test_max_dd=metrics["test_max_dd"],
                parameter_set=default_params,
            )
            wf_results.append(result)
            if persist:
                wf_registry.record_walk_forward(name, result)

        # Summary for this strategy
        if wf_results:
            avg_train_s = sum(r.train_sharpe for r in wf_results) / len(wf_results)
            avg_test_s = sum(r.test_sharpe for r in wf_results) / len(wf_results)
            results_summary.append({
                "name": name,
                "n_windows": len(wf_results),
                "avg_train_sharpe": round(avg_train_s, 4),
                "avg_test_sharpe": round(avg_test_s, 4),
                "decay": round(avg_train_s - avg_test_s, 4),
            })
            logger.info(
                "  ✓ %s: train=%.2f test=%.2f (decay=%.2f)",
                name, avg_train_s, avg_test_s, avg_train_s - avg_test_s,
            )
        else:
            results_summary.append({
                "name": name,
                "n_windows": 0,
                "avg_train_sharpe": 0.0,
                "avg_test_sharpe": 0.0,
                "decay": 0.0,
            })
            logger.warning("  ✗ %s: no results", name)

    elapsed = time.monotonic() - start_time

    # ── 4. Print summary table ────────────────────────────────
    logger.info("=" * 72)
    logger.info("WALK-FORWARD CAMPAIGN COMPLETE — %d strategies in %.1fs", len(results_summary), elapsed)
    logger.info("=" * 72)
    logger.info("%-28s %4s %8s %8s %8s", "Strategy", "Win", "Train S", "Test S", "Decay")
    logger.info("-" * 72)
    for r in sorted(results_summary, key=lambda x: x["decay"]):
        logger.info(
            "%-28s %4d %8.2f %8.2f %8.2f",
            r["name"], r["n_windows"], r["avg_train_sharpe"],
            r["avg_test_sharpe"], r["decay"],
        )
    logger.info("=" * 72)

    return {
        "status": "COMPLETE",
        "n_strategies": len(results_summary),
        "n_windows": len(windows),
        "duration_seconds": round(elapsed, 2),
        # Per-strategy rows are the audit record. Without them the caller gets
        # only counts and must scrape the log to learn which strategies were
        # measured, which have no windows, or which decayed.
        "results": results_summary,
        # Provenance travels with the result. A caller that drops this dict
        # into a registry must not have to infer real-vs-fabricated from a log
        # line. SYNTHETIC here means the numbers below are NOT evidence.
        "evidence": "SYNTHETIC" if synthetic else "MEASURED",
        "data_source": "generated" if synthetic else str(cache_dir_used),
    }


# Where real OHLCV lives. A module constant (not an inline expression) so tests
# can relocate it without patching pathlib globals. Kept in sync with
# scripts/alpha_destruction.py:100, which reads the same directory.
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "cached_ohlcv"


def _load_market_data() -> pd.DataFrame | None:
    """Load real OHLCV from the local cache. Returns None when there is none.

    This used to log "Live market data unavailable — falling back to
    synthetic" and return :func:`generate_synthetic_ohlc` unconditionally, so
    it could never return None. The `NO_REAL_DATA` guard added 2026-10-04 in
    `run_walkforward_campaign` therefore NEVER fired, and a plain
    `run_walkforward_campaign()` still fabricated 1000 bars while reporting the
    run as "live" — `:251` prints "live" for any `synthetic=False` call. A
    guard whose only failure branch is unreachable is not a guard.

    So the fallback is removed rather than the guard. Reads the same
    `data/cached_ohlcv/{symbol}.csv` files the rest of `scripts/` reads
    (`scripts/alpha_destruction.py:100-141` is the reference implementation);
    the largest cached symbol wins so the window count reflects the best data
    available rather than directory order.

    Returns:
        DataFrame with OHLCV columns, or None if no usable cache exists. None
        is meaningful — it means NOT MEASURED, and the caller fails closed.
    """
    cache_dir = CACHE_DIR
    if not cache_dir.is_dir():
        logger.error("No OHLCV cache directory at %s", cache_dir)
        return None

    best: pd.DataFrame | None = None
    for csv_path in sorted(cache_dir.glob("*.csv")):
        try:
            # Headers in this cache are not uniform (BTC `date`, Yahoo forex
            # `Date`/`Datetime`). One shared resolver owns the rule; a file
            # whose timestamp column cannot be resolved is skipped, never
            # guessed.
            df = read_ohlcv_csv(csv_path)
        except Exception as exc:
            logger.warning("Skipping %s: %s", csv_path.name, exc)
            continue
        required = {"open", "high", "low", "close", "volume"}
        if not required.issubset(df.columns):
            logger.warning(
                "Skipping %s: missing columns %s",
                csv_path.name,
                required - set(df.columns),
            )
            continue
        df = df.set_index("date")
        df.index.name = "time"
        df = df[["open", "high", "low", "close", "volume"]]
        # DatetimeIndex, NOT a `date` column: create_walkforward_windows calls
        # `data.index[i].date()` (:100-103), and the synthetic generator it is
        # paired with sets `index.name = "time"` (:70). A DatetimeIndex is what
        # the caller expects. Sorting before subsetting raised KeyError on
        # 2026-10-04 because the subset had already dropped `date`.
        df = df.sort_index()
        logger.info("Cached OHLCV candidate %s: %d bars", csv_path.name, len(df))
        if best is None or len(df) > len(best):
            best = df

    if best is None:
        logger.error("No usable OHLCV in %s — refusing to fabricate", cache_dir)
        return None
    logger.info("Loaded %d real bars from %s", len(best), cache_dir)
    return best


if __name__ == "__main__":
    # Real data by default. The CLI refuses to fabricate unless
    # --synthetic is passed, and even then the run is not evidence.
    _synthetic = "--synthetic" in sys.argv
    result = run_walkforward_campaign(synthetic=_synthetic, max_strategies=5)
    print(f"\nCampaign result: {result['status']} ({result.get('n_strategies', 0)} strategies)")
    if result.get("evidence") == "SYNTHETIC":
        print("EVIDENCE: SYNTHETIC — these numbers are fabricated. Not admissible.")
    sys.exit(0 if result["status"] == "COMPLETE" else 1)
