"""Causal baseline backtest primitives for the §47.4 forward plan.

The point of this module is not alpha. It is a reproducible, cost-aware
reference run with one honest negative control: a signal function that reads
the next bar must be *detected* as non-causal and refused before its result is
reported as evidence.

Execution semantics belong to :class:`BacktestEngine`, which shifts targets by
one bar. This module only builds targets, checks their causality by truncation,
and records per-period metrics.

No network, no RNG, no filesystem access. The CLI wrapper lives in
``scripts/backtest_baseline.py``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from quant_nanggroe.engine.backtest.engine import (
    BacktestConfig,
    BacktestEngine,
    MarketType,
)
from quant_nanggroe.engine.backtest.execution import (
    ExecutionConfig,
    ExecutionSimulator,
)


@dataclass(frozen=True)
class BaselineSpec:
    """One pre-registered configuration. Never mutate it between periods."""

    symbol: str = "BTC-USD"
    fast: int = 20
    slow: int = 100
    initial_capital: float = 1_000_000.0
    # These are the crypto costs the simulator actually applies. The old
    # 0.001/5.0 were the generic equity defaults, and ExecutionSimulator
    # replaces them with the crypto table whenever they match that default —
    # so the pre-registered spec advertised one cost and ran another.
    commission_rate: float = 0.002
    slippage_bps: float = 10.0
    bars_per_year: int = 365
    splits: Tuple[Tuple[str, float, float], ...] = (
        ("in_sample", 0.0, 0.6),
        ("validation", 0.6, 0.8),
        ("out_of_sample", 0.8, 1.0),
    )

    def config(self) -> BacktestConfig:
        cfg = BacktestConfig(
            initial_capital=self.initial_capital,
            market=MarketType.CRYPTO,
            commission_rate=self.commission_rate,
            slippage_bps=self.slippage_bps,
            bars_per_year=self.bars_per_year,
            max_positions=1,
            short_enabled=False,
        )
        # Refuse a spec whose advertised costs would be replaced by the
        # simulator's market defaults. A silently different cost model makes
        # every later metric a claim about a run that did not happen.
        applied = ExecutionSimulator(
            ExecutionConfig(
                commission_rate=cfg.commission_rate,
                slippage_bps=cfg.slippage_bps,
                market=cfg.market.value,
            )
        )
        if not math.isclose(applied.commission_rate, self.commission_rate, rel_tol=0, abs_tol=1e-12):
            raise ValueError(
                f"BaselineSpec commission {self.commission_rate} would be overridden "
                f"to {applied.commission_rate} by the simulator"
            )
        if not math.isclose(applied.slippage_bps, self.slippage_bps, rel_tol=0, abs_tol=1e-12):
            raise ValueError(
                f"BaselineSpec slippage {self.slippage_bps} bps would be overridden "
                f"to {applied.slippage_bps} bps by the simulator"
            )
        return cfg

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "fast": self.fast,
            "slow": self.slow,
            "initial_capital": self.initial_capital,
            "commission_rate": self.commission_rate,
            "slippage_bps": self.slippage_bps,
            "bars_per_year": self.bars_per_year,
            "splits": [list(s) for s in self.splits],
            "execution": "next_bar_close_target_weight",
            "direction": "long_or_flat",
        }


def sma_targets(close: pd.Series, fast: int, slow: int) -> pd.Series:
    """Long only while the fast SMA is above the slow SMA; otherwise flat."""
    if fast <= 0 or slow <= 0 or fast >= slow:
        raise ValueError("require 0 < fast < slow")
    fast_ma = close.rolling(fast, min_periods=fast).mean()
    slow_ma = close.rolling(slow, min_periods=slow).mean()
    return (fast_ma > slow_ma).astype(float).fillna(0.0)


def peeking_targets(close: pd.Series) -> pd.Series:
    """Deliberately leaky control: long when the *next* close is higher.

    This must never be used as a strategy. It exists so the causality check has
    a signal it is required to reject.
    """
    return (close.shift(-1) > close).astype(float)


def causality_mismatches(
    target_fn: Callable[[pd.Series], pd.Series],
    close: pd.Series,
    probes: Sequence[int],
) -> List[Dict[str, float]]:
    """Return every probe where a target changes when future bars are removed.

    For probe ``i``, the target at bar ``i`` computed with only ``close[:i+1]``
    must equal the target computed with the full series. Any mismatch means the
    signal function read data that did not exist at decision time.
    """
    if len(close) == 0:
        raise ValueError("empty close series")
    full = target_fn(close)
    mismatches: List[Dict[str, float]] = []
    for i in probes:
        if i < 0 or i >= len(close):
            continue
        partial = target_fn(close.iloc[: i + 1])
        got = float(partial.iloc[-1])
        want = float(full.iloc[i])
        if not np.isclose(got, want, equal_nan=True):
            mismatches.append({"bar": i, "truncated": got, "full": want})
    return mismatches


def probe_indices(n: int, count: int = 12) -> List[int]:
    """Deterministic spread of probes, always including the final bar."""
    if n <= 0:
        return []
    k = min(count, n)
    idx = sorted({int(round(x)) for x in np.linspace(0, n - 1, k)})
    return idx


def run_period(
    prices: pd.DataFrame,
    targets: pd.Series,
    spec: BaselineSpec,
) -> Dict[str, Any]:
    """Run one period and return metrics plus its date bounds."""
    result = BacktestEngine(spec.config()).run(prices, targets.to_frame(spec.symbol))
    metrics = result["metrics"]
    close = prices[spec.symbol]
    return {
        "start": str(prices.index[0].date()),
        "end": str(prices.index[-1].date()),
        "bars": int(len(prices)),
        "total_return": metrics.get("total_return"),
        "cagr": metrics.get("cagr"),
        "sharpe_ratio": metrics.get("sharpe_ratio"),
        "sortino_ratio": metrics.get("sortino_ratio"),
        "max_drawdown": metrics.get("max_drawdown"),
        "win_rate": metrics.get("win_rate"),
        "profit_factor": metrics.get("profit_factor"),
        "total_trades": int(result["total_trades"]),
        "final_equity": float(result["final_equity"]),
        "buy_hold_return": float(close.iloc[-1] / close.iloc[0] - 1.0),
        "excess_vs_buy_hold": float(metrics.get("total_return") or 0.0)
        - float(close.iloc[-1] / close.iloc[0] - 1.0),
    }


def split_bounds(n: int, splits: Sequence[Tuple[str, float, float]]) -> List[Tuple[str, int, int]]:
    if n <= 0:
        return []
    out: List[Tuple[str, int, int]] = []
    for name, lo_frac, hi_frac in splits:
        lo = int(round(n * lo_frac))
        hi = int(round(n * hi_frac))
        if not 0 <= lo < hi <= n:
            raise ValueError(f"invalid split {name}: {lo_frac}..{hi_frac}")
        out.append((name, lo, hi))
    if out[0][1] != 0 or out[-1][2] != n:
        raise ValueError("splits must cover the full series")
    for prev, nxt in zip(out, out[1:]):
        if prev[2] != nxt[1]:
            raise ValueError(f"splits must be contiguous: {prev[0]} -> {nxt[0]}")
    return out


def run_campaign(close: pd.Series, spec: BaselineSpec) -> Dict[str, Any]:
    """Run every split for one spec; returns a JSON-serialisable ledger."""
    close = close.astype(float)
    targets = sma_targets(close, spec.fast, spec.slow)
    prices = close.to_frame(spec.symbol)

    periods: List[Dict[str, Any]] = []
    for name, lo, hi in split_bounds(len(close), spec.splits):
        row = run_period(prices.iloc[lo:hi], targets.iloc[lo:hi], spec)
        row["period"] = name
        periods.append(row)

    probes = probe_indices(len(close))
    causal_misses = causality_mismatches(
        lambda s: sma_targets(s, spec.fast, spec.slow), close, probes
    )
    peek_misses = causality_mismatches(peeking_targets, close, probes)
    if causal_misses:
        raise AssertionError(f"causal signal failed truncation check: {causal_misses[:3]}")
    if not peek_misses:
        raise AssertionError("negative control was not detected; leakage check is blind")

    return {
        "spec": spec.to_dict(),
        "periods": periods,
        "leakage_check": {
            "probes": probes,
            "causal_mismatches": len(causal_misses),
            "negative_control_mismatches": len(peek_misses),
            "negative_control_examples": peek_misses[:5],
            "verdict": "PASS",
        },
        "trial_count": 1,
        "trial_note": "single pre-registered configuration; no parameter sweep",
    }
