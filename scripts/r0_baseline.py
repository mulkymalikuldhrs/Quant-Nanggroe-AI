#!/usr/bin/env python3
"""R0.3 Behaviour Baseline — Deterministic synthetic run of the Python engine.

This script:
1. Generates a seeded synthetic market (250 bars, no network/DB/CSV)
2. Runs the real Python engine entry points cited in R0_RUST_BEHAVIOR.md
3. Records every numeric output a Rust port must reproduce
4. --check: recomputes and diffs against plan/reports/r0_baseline.json (exit 1 on drift)
5. --write: regenerates the baseline JSON

Precision policy:
- Ratios (Sharpe, Sortino, Calmar, PF, etc.): 6 decimal places — these are the
  contract-critical numbers; Rust must match to 1e-6.
- Prices/equity/returns: 8 decimal places — typical float64 precision for
  financial values; 1e-8 avoids rounding drift in compounding.
- Counts (trades, bars, duration): exact integers — no rounding.
- Percentages (win_rate, total_return): 6 decimal places as fraction (not %).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Ensure repo root on path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Import engine entry points per R0_RUST_BEHAVIOR.md citations
from quant_nanggroe.engine.backtest.engine import BacktestConfig, BacktestEngine, MarketType, StrategyType
from quant_nanggroe.engine.backtest.execution import ExecutionConfig, ExecutionSimulator
from quant_nanggroe.engine.backtest.metrics import PerformanceMetrics
from quant_nanggroe.engine.backtest.portfolio import Portfolio, TradeRecord
from quant_nanggroe.engine.factors.base import FactorMeta
from quant_nanggroe.engine.factors.pipeline import CombineMethod, FactorPipeline
from quant_nanggroe.engine.factors.registry import FactorRegistry, get_default_registry

# Import trading_permission directly to avoid risk/__init__.py import chain
from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor
from quant_nanggroe.engine.risk.trading_permission import TradingPermission, evaluate_permission, load_permission
from quant_nanggroe.engine.strategies.registry import (
    _TRANSITION_TABLE,
    GateEvidence,
    LifecycleStage,
    StrategyLifecycleRegistry,
    StrategyRegistry,
)

BASELINE_PATH = ROOT / "plan" / "reports" / "r0_baseline.json"

# ---------------------------------------------------------------------------
# Synthetic data generation (deterministic, seeded)
# ---------------------------------------------------------------------------

SEED = 0xC0FFEE  # Fixed seed for reproducibility
N_BARS = 250
N_SYMBOLS = 3
SYMBOLS = ["SYM_A", "SYM_B", "SYM_C"]
START_DATE = pd.Timestamp("2024-01-01", tz="UTC")
FREQ = "1D"  # Daily bars

# Market parameters
INITIAL_PRICES = {"SYM_A": 100.0, "SYM_B": 50.0, "SYM_C": 200.0}
ANNUAL_DRIFT = 0.08
ANNUAL_VOL = 0.20
RISK_FREE = 0.02

def generate_synthetic_panel() -> dict[str, pd.DataFrame]:
    """Generate deterministic OHLCV panel for N_SYMBOLS over N_BARS.

    Returns dict with keys: 'open', 'high', 'low', 'close', 'volume'
    Each value is DataFrame (index=DatetimeIndex, columns=SYMBOLS).
    """
    rng = np.random.default_rng(SEED)

    # Generate log-returns with drift
    dt = 1 / 252  # daily
    n = N_BARS
    returns = rng.normal(
        (ANNUAL_DRIFT - 0.5 * ANNUAL_VOL**2) * dt,
        ANNUAL_VOL * np.sqrt(dt),
        size=(n, N_SYMBOLS)
    )

    # Build close prices
    log_prices = np.log(np.array([INITIAL_PRICES[s] for s in SYMBOLS])) + np.cumsum(returns, axis=0)
    closes = np.exp(log_prices)

    # Generate OHLC from close with intrabar noise
    intrabar_vol = ANNUAL_VOL * np.sqrt(dt) * 0.3  # ~30% of daily vol
    highs = closes * np.exp(rng.normal(0, intrabar_vol, size=(n, N_SYMBOLS)).clip(min=0))
    lows = closes * np.exp(-rng.normal(0, intrabar_vol, size=(n, N_SYMBOLS)).clip(min=0))
    # Ensure high >= close >= low
    highs = np.maximum(highs, closes)
    lows = np.minimum(lows, closes)
    opens = np.roll(closes, 1, axis=0)
    opens[0] = np.array([INITIAL_PRICES[s] for s in SYMBOLS])  # First open = initial

    # Volume (log-normal, independent)
    volumes = rng.lognormal(mean=10, sigma=0.5, size=(n, N_SYMBOLS)).astype(np.int64)

    index = pd.date_range(START_DATE, periods=n, freq=FREQ, tz="UTC")

    panel = {}
    for col_name, data in [
        ("open", opens), ("high", highs), ("low", lows),
        ("close", closes), ("volume", volumes)
    ]:
        panel[col_name] = pd.DataFrame(data, index=index, columns=SYMBOLS, dtype=np.float64)

    return panel


def generate_synthetic_signals(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Generate deterministic signals for backtest (same shape as prices.close)."""
    rng = np.random.default_rng(SEED + 1)  # Different stream
    n = len(panel["close"])
    # Simple deterministic pattern: alternating long/flat/short with some noise
    base_signal = np.tile([0.5, 0.0, -0.5, 0.0], n // 4 + 1)[:n]
    noise = rng.normal(0, 0.1, size=(n, N_SYMBOLS))
    signals = base_signal[:, None] + noise
    signals = np.clip(signals, -1.0, 1.0)
    return pd.DataFrame(signals, index=panel["close"].index, columns=SYMBOLS, dtype=np.float64)


# ---------------------------------------------------------------------------
# Engine runs
# ---------------------------------------------------------------------------

def run_backtest_engine(panel: dict[str, pd.DataFrame], signals: pd.DataFrame) -> dict[str, Any]:
    """Run BacktestEngine per R0_RUST_BEHAVIOR.md §2.1."""
    config = BacktestConfig(
        initial_capital=1_000_000.0,
        market=MarketType.EQUITY,
        strategy_type=StrategyType.SIGNAL_BASED,
        commission_rate=0.001,
        slippage_bps=5.0,
        leverage=1.0,
        risk_per_trade=0.005,
        max_positions=10,
        bars_per_year=252,
        short_enabled=True,
    )
    engine = BacktestEngine(config)
    prices = panel["close"].copy()
    result = engine.run(prices, signals)

    # Extract the numeric outputs that must be reproduced
    metrics = result.get("metrics", {})
    equity = result.get("equity_curve")
    trades = result.get("trades", [])

    return {
        "backtest_engine": {
            "final_equity": round(float(result.get("final_equity", 0)), 8),
            "total_return": round(float(metrics.get("total_return", 0)), 6),
            "cagr": round(float(metrics.get("cagr", 0)), 6),
            "max_drawdown": round(float(metrics.get("max_drawdown", 0)), 6),
            "max_drawdown_duration": int(metrics.get("max_drawdown_duration", 0)),
            "sharpe_ratio": round(float(metrics.get("sharpe_ratio", 0)), 6),
            "sortino_ratio": round(float(metrics.get("sortino_ratio", 0)), 6),
            "calmar_ratio": round(float(metrics.get("calmar_ratio", 0)), 6),
            "volatility": round(float(metrics.get("volatility", 0)), 6),
            "downside_deviation": round(float(metrics.get("downside_deviation", 0)), 6),
            "var_95": round(float(metrics.get("var_95", 0)), 6),
            "cvar_95": round(float(metrics.get("cvar_95", 0)), 6),
            "recovery_factor": round(float(metrics.get("recovery_factor", 0)), 6),
            "tail_ratio": round(float(metrics.get("tail_ratio", 0)), 6),
            "ulcer_index": round(float(metrics.get("ulcer_index", 0)), 6),
            "total_trades": int(metrics.get("total_trades", 0)),
            "win_rate": round(float(metrics.get("win_rate", 0)), 6) if metrics.get("win_rate") is not None else None,
            "profit_factor": round(float(metrics.get("profit_factor", 0)), 6) if metrics.get("profit_factor") is not None else None,
            "profit_loss_ratio": round(float(metrics.get("profit_loss_ratio", 0)), 6) if metrics.get("profit_loss_ratio") is not None else None,
            "max_consecutive_losses": int(metrics.get("max_consecutive_losses", 0)) if metrics.get("max_consecutive_losses") is not None else None,
            "avg_holding_bars": round(float(metrics.get("avg_holding_bars", 0)), 6) if metrics.get("avg_holding_bars") is not None else None,
            "avg_trade_pnl": round(float(metrics.get("avg_trade_pnl", 0)), 6) if metrics.get("avg_trade_pnl") is not None else None,
            "avg_win": round(float(metrics.get("avg_win", 0)), 6) if metrics.get("avg_win") is not None else None,
            "avg_loss": round(float(metrics.get("avg_loss", 0)), 6) if metrics.get("avg_loss") is not None else None,
            "equity_curve_len": int(len(equity)) if equity is not None else 0,
            "equity_curve_first": round(float(equity.iloc[0]), 8) if equity is not None and len(equity) > 0 else None,
            "equity_curve_last": round(float(equity.iloc[-1]), 8) if equity is not None and len(equity) > 0 else None,
        }
    }


def run_execution_simulator() -> dict[str, Any]:
    """Run ExecutionSimulator per R0_RUST_BEHAVIOR.md §2.2."""
    config = ExecutionConfig(
        commission_rate=0.001,
        slippage_bps=5.0,
        market="equity",
        min_commission=1.0,
        market_impact_coeff=0.0,
    )
    sim = ExecutionSimulator(config)

    # Test buy and sell at a fixed price
    price = 100.0
    size = 1000  # shares
    notional = price * size

    buy_price = sim.apply_slippage(price, 1)   # buy
    sell_price = sim.apply_slippage(price, -1) # sell
    commission = sim.calc_commission(size, price, is_closing=False)
    commission_close = sim.calc_commission(size, price, is_closing=True)

    return {
        "execution_simulator": {
            "buy_fill_price": round(buy_price, 8),
            "sell_fill_price": round(sell_price, 8),
            "commission_open": round(commission, 8),
            "commission_close": round(commission_close, 8),
            "slippage_bps_effective_buy": round((buy_price - price) / price * 10000, 6),
            "slippage_bps_effective_sell": round((price - sell_price) / price * 10000, 6),
        }
    }


def run_performance_metrics(panel: dict[str, pd.DataFrame], signals: pd.DataFrame) -> dict[str, Any]:
    """Run PerformanceMetrics.calculate directly per R0_RUST_BEHAVIOR.md §2.4."""
    config = BacktestConfig(
        initial_capital=1_000_000.0,
        market=MarketType.EQUITY,
        strategy_type=StrategyType.SIGNAL_BASED,
        commission_rate=0.001,
        slippage_bps=5.0,
        leverage=1.0,
        risk_per_trade=0.005,
        max_positions=10,
        bars_per_year=252,
        short_enabled=True,
    )
    engine = BacktestEngine(config)
    prices = panel["close"].copy()
    result = engine.run(prices, signals)

    equity = result.get("equity_curve")
    trades = result.get("trades", [])

    metrics_calc = PerformanceMetrics(bars_per_year=252)
    metrics = metrics_calc.calculate(equity, trades, config.initial_capital)

    # Also test empty-run path
    empty_equity = pd.Series([config.initial_capital], index=[pd.Timestamp("2024-01-01", tz="UTC")])
    empty_metrics = metrics_calc.calculate(empty_equity, [], config.initial_capital)

    return {
        "performance_metrics": {
            "final_equity": round(float(metrics.get("final_equity", 0)), 8),
            "total_return": round(float(metrics.get("total_return", 0)), 6),
            "cagr": round(float(metrics.get("cagr", 0)), 6),
            "max_drawdown": round(float(metrics.get("max_drawdown", 0)), 6),
            "max_drawdown_duration": int(metrics.get("max_drawdown_duration", 0)),
            "sharpe_ratio": round(float(metrics.get("sharpe_ratio", 0)), 6),
            "sortino_ratio": round(float(metrics.get("sortino_ratio", 0)), 6),
            "calmar_ratio": round(float(metrics.get("calmar_ratio", 0)), 6),
            "volatility": round(float(metrics.get("volatility", 0)), 6),
            "downside_deviation": round(float(metrics.get("downside_deviation", 0)), 6),
            "var_95": round(float(metrics.get("var_95", 0)), 6),
            "cvar_95": round(float(metrics.get("cvar_95", 0)), 6),
            "recovery_factor": round(float(metrics.get("recovery_factor", 0)), 6),
            "tail_ratio": round(float(metrics.get("tail_ratio", 0)), 6),
            "ulcer_index": round(float(metrics.get("ulcer_index", 0)), 6),
            "total_trades": int(metrics.get("total_trades", 0)),
            "win_rate": round(float(metrics.get("win_rate", 0)), 6) if metrics.get("win_rate") is not None else None,
            "profit_factor": round(float(metrics.get("profit_factor", 0)), 6) if metrics.get("profit_factor") is not None else None,
            "profit_loss_ratio": round(float(metrics.get("profit_loss_ratio", 0)), 6) if metrics.get("profit_loss_ratio") is not None else None,
            "max_consecutive_losses": int(metrics.get("max_consecutive_losses", 0)) if metrics.get("max_consecutive_losses") is not None else None,
            "avg_holding_bars": round(float(metrics.get("avg_holding_bars", 0)), 6) if metrics.get("avg_holding_bars") is not None else None,
            "avg_trade_pnl": round(float(metrics.get("avg_trade_pnl", 0)), 6) if metrics.get("avg_trade_pnl") is not None else None,
            "avg_win": round(float(metrics.get("avg_win", 0)), 6) if metrics.get("avg_win") is not None else None,
            "avg_loss": round(float(metrics.get("avg_loss", 0)), 6) if metrics.get("avg_loss") is not None else None,
            "max_win": round(float(metrics.get("max_win", 0)), 6) if metrics.get("max_win") is not None else None,
            "max_loss": round(float(metrics.get("max_loss", 0)), 6) if metrics.get("max_loss") is not None else None,
            "empty_run_not_measured": empty_metrics.get("not_measured", False),
            "empty_run_final_equity": round(float(empty_metrics.get("final_equity", 0)), 8),
            "empty_run_total_trades": int(empty_metrics.get("total_trades", 0)),
            "empty_run_sharpe_is_none": empty_metrics.get("sharpe_ratio") is None,
            "empty_run_profit_factor_is_none": empty_metrics.get("profit_factor") is None,
        }
    }


def run_factor_pipeline(panel: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Run FactorPipeline per R0_RUST_BEHAVIOR.md §1.2-1.4."""
    # Get default registry (registers built-in factors)
    registry = get_default_registry()

    # Create a simple factor pipeline with a few factors
    # Use factor IDs that are known to be registered
    factor_ids = list(registry.list())[:5]  # First 5 registered factors

    if not factor_ids:
        return {"factor_pipeline": {"note": "no factors registered", "factor_count": 0}}

    pipeline = FactorPipeline(factor_ids=factor_ids)
    results = pipeline.compute_panel(panel)

    # Test combine_signals - convert DataFrame results to Series (first column)
    # combine_signals expects Dict[str, pd.Series]
    series_results = {}
    for fid, df in results.items():
        if isinstance(df, pd.DataFrame) and len(df.columns) > 0:
            # Take the first symbol's series for combination test
            series_results[fid] = df.iloc[:, 0]

    # Test combine_signals
    if series_results:
        combined = pipeline.combine_signals(series_results, method=CombineMethod.MEAN, weights=None)
        combined_rank = pipeline.combine_signals(series_results, method=CombineMethod.RANK_AVERAGE, weights=None)
        combined_zscore = pipeline.combine_signals(series_results, method=CombineMethod.ZSCORE_AVERAGE, weights=None)

        return {
            "factor_pipeline": {
                "factor_count": len(factor_ids),
                "factor_ids": factor_ids,
                "computed_factors": list(results.keys()),
                "combine_mean_len": int(len(combined)) if combined is not None else 0,
                "combine_rank_len": int(len(combined_rank)) if combined_rank is not None else 0,
                "combine_zscore_len": int(len(combined_zscore)) if combined_zscore is not None else 0,
                "combine_mean_first_val": round(float(combined.iloc[0]), 8) if combined is not None and len(combined) > 0 else None,
                "combine_mean_last_val": round(float(combined.iloc[-1]), 8) if combined is not None and len(combined) > 0 else None,
                "combine_rank_first_val": round(float(combined_rank.iloc[0]), 8) if combined_rank is not None and len(combined_rank) > 0 else None,
                "combine_zscore_first_val": round(float(combined_zscore.iloc[0]), 8) if combined_zscore is not None and len(combined_zscore) > 0 else None,
            }
        }
    else:
        return {"factor_pipeline": {"factor_count": len(factor_ids), "computed_factors": [], "note": "no factors computed"}}


def run_factor_registry() -> dict[str, Any]:
    """Run FactorRegistry per R0_RUST_BEHAVIOR.md §1.5."""
    registry = get_default_registry()
    all_factors = registry.list()

    # Test get_meta on first few
    metas = {}
    for fid in all_factors[:3]:
        meta = registry.get_meta(fid)
        if meta:
            metas[fid] = {
                "id": meta.id,
                "zoo": meta.zoo,
                "theme": meta.theme,
                "universe": meta.universe,
                "columns_required": meta.columns_required,
                "decay_horizon": meta.decay_horizon,
                "min_warmup_bars": meta.min_warmup_bars,
            }

    return {
        "factor_registry": {
            "total_factors": len(all_factors),
            "sample_meta": metas,
        }
    }


def run_strategy_registry() -> dict[str, Any]:
    """Run StrategyRegistry per R0_RUST_BEHAVIOR.md §3.2."""
    registry = StrategyRegistry()
    strategies = registry.list_strategies()

    # Try to get metadata for first few
    metas = {}
    for name in strategies[:3]:
        try:
            meta = registry.get_metadata(name)
            metas[name] = meta
        except Exception:
            pass

    return {
        "strategy_registry": {
            "total_strategies": len(strategies),
            "strategy_names": strategies,
            "sample_metadata": metas,
        }
    }


def run_strategy_lifecycle() -> dict[str, Any]:
    """Run StrategyLifecycleRegistry per R0_RUST_BEHAVIOR.md §3.2."""
    lifecycle = StrategyLifecycleRegistry()

    # Test transition table (module-level _TRANSITION_TABLE)
    transitions = {}
    for from_stage in LifecycleStage:
        allowed = _TRANSITION_TABLE.get(from_stage, {})
        transitions[from_stage.value] = {
            to_stage.value: {"requires_evidence": info.requires_evidence, "gate": info.evidence_gate}
            for to_stage, info in allowed.items()
        }

    return {
        "strategy_lifecycle": {
            "stages": [s.value for s in LifecycleStage],
            "transitions": transitions,
            "singleton_id": id(StrategyLifecycleRegistry()),  # Verify singleton
        }
    }


def run_trading_permission() -> dict[str, Any]:
    """Run trading_permission gate per R0_RUST_BEHAVIOR.md §3.3."""
    import json
    import tempfile

    # Test with a non-existent strategy (should deny)
    empty_perm = TradingPermission(False, "NO_STRATEGY_VALIDATED")
    perm_unknown = evaluate_permission(empty_perm, "unknown_strategy")

    # Test with minimal valid v2 evidence (synthetic). These numbers are gate
    # INPUTS for a behaviour probe, never measurements: they exist only inside
    # this temp file, which is deleted before the next assertion. `source` and
    # `evidence_path` deliberately use a non-resolvable `r0_baseline://` scheme
    # so a leaked fixture cannot be mistaken for a real OOS artifact, and the
    # temp-file lifetime keeps it out of data/trading_permission.json.
    valid_evidence = {
        "version": 1,
        "evidence_schema": "v2",
        "strategies": {
            "test_strat": {
                "oos_profit_factor": 1.5,
                "oos_trades": 250,
                "oos_profit_factor_basis": "net",
                "evidence_schema": "v2",
                "measured_at": "2026-11-25T00:00:00+00:00",
                "source": "r0_baseline-synthetic-fixture",
                "evidence_path": "r0_baseline://synthetic-fixture/test_strat.json",
                "trade_list_sha256": "a" * 64,
                "oos_profit_factor_gross": 1.6,
                "wf_refit_per_fold": True,
                "wf_warmup_bars": 50,
                "wf_purge_bars": 50,
                "wf_embargo_bars": 50,
                # Arbitrary values that satisfy the gate's required keys; the
                # probe asserts acceptance, not investment quality.
                "deflated_sharpe_ratio": 1.0,
                "pbo": 0.1,
            }
        },
        "withdrawn": []
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(valid_evidence, f)
        temp_path = f.name
    try:
        perm_obj = load_permission(temp_path)
        perm_valid = evaluate_permission(perm_obj, "test_strat")
    finally:
        os.unlink(temp_path)

    # Test gross basis rejection
    gross_evidence = valid_evidence.copy()
    gross_evidence["strategies"]["test_strat"]["oos_profit_factor_basis"] = "gross"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(gross_evidence, f)
        temp_path = f.name
    try:
        perm_obj = load_permission(temp_path)
        perm_gross = evaluate_permission(perm_obj, "test_strat")
    finally:
        os.unlink(temp_path)

    # Test stale evidence rejection
    stale_evidence = valid_evidence.copy()
    stale_evidence["strategies"]["test_strat"]["measured_at"] = "2020-01-01T00:00:00+00:00"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(stale_evidence, f)
        temp_path = f.name
    try:
        perm_obj = load_permission(temp_path)
        perm_stale = evaluate_permission(perm_obj, "test_strat")
    finally:
        os.unlink(temp_path)

    return {
        "trading_permission": {
            "unknown_strategy_allowed": perm_unknown.allowed,
            "unknown_strategy_reason": perm_unknown.reason,
            "valid_evidence_allowed": perm_valid.allowed,
            "valid_evidence_reason": perm_valid.reason,
            "valid_evidence_oos_pf": perm_valid.oos_profit_factor,
            "valid_evidence_oos_trades": perm_valid.oos_trades,
            "gross_basis_allowed": perm_gross.allowed,
            "gross_basis_reason": perm_gross.reason,
            "stale_evidence_allowed": perm_stale.allowed,
            "stale_evidence_reason": perm_stale.reason,
        }
    }


def run_engine_risk() -> dict[str, Any]:
    """Record deterministic `DrawdownMonitor` behavior for Rust parity.

    Only non-RNG paths are recorded. Each case is a fixed equity path; the
    resulting rows are the contract the Rust kernel must reproduce.
    """
    cases: dict[str, tuple[float, float, list[float]]] = {
        "sentinel_rebaseline": (
            1_000_000.0,
            0.10,
            [1_000_000.0, 950_000.0, 900_000.0, 1_010_000.0, 1_010_000.0, 899_000.0, 1_000_000.0],
        ),
        "small_account": (
            10_000.0,
            0.10,
            [10_000.0, 11_000.0, 9_000.0, 12_000.0, 8_000.0],
        ),
        "clamped_limit": (
            1_000.0,
            0.50,
            [1_000.0, 950.0, 900.0, 880.0],
        ),
    }
    rows: dict[str, Any] = {}
    for name, (initial, limit, equities) in cases.items():
        monitor = DrawdownMonitor(max_drawdown=limit, initial_equity=initial)
        steps = []
        for equity in equities:
            info = monitor.update(equity)
            steps.append(
                {
                    "equity": round(float(equity), 8),
                    "current_drawdown": round(float(info.current_drawdown), 12),
                    "max_drawdown": round(float(info.max_drawdown), 12),
                    "drawdown_duration": int(info.drawdown_duration),
                    "recovery_factor": round(float(info.recovery_factor), 12),
                    "is_breached": bool(info.is_breached),
                }
            )
        rows[name] = {
            "initial_equity": initial,
            "requested_limit": limit,
            "effective_limit": round(float(monitor._max_dd), 12),
            "steps": steps,
            "final_snapshot": monitor.snapshot(),
            "final_status": monitor.get_status(),
        }

    restored = DrawdownMonitor()
    restored_ok = restored.restore(
        {
            "peak_equity": 100.0,
            "current_equity": 90.0,
            "max_drawdown_observed": 0.12,
            "bars_since_peak": 4,
            "needs_rebaseline": True,
        }
    )
    rejected = DrawdownMonitor()
    rejected_ok = rejected.restore({"peak_equity": 0})

    return {
        "engine_risk": {
            "drawdown": {
                "cases": rows,
                "restore": {
                    "applied": restored_ok,
                    "snapshot": restored.snapshot(),
                    "current_drawdown": round(float(restored.current_drawdown), 12),
                    "is_breached": bool(restored.is_breached),
                    "rejected_zero_peak": rejected_ok,
                },
            }
        }
    }


def collect_all_baselines() -> dict[str, Any]:
    """Run all baseline collections and return combined dict."""
    print("Generating synthetic market data...", file=sys.stderr)
    panel = generate_synthetic_panel()
    signals = generate_synthetic_signals(panel)

    print("Running backtest engine...", file=sys.stderr)
    bt = run_backtest_engine(panel, signals)

    print("Running execution simulator...", file=sys.stderr)
    exec_sim = run_execution_simulator()

    print("Running performance metrics...", file=sys.stderr)
    perf = run_performance_metrics(panel, signals)

    print("Running factor pipeline...", file=sys.stderr)
    fp = run_factor_pipeline(panel)

    print("Running factor registry...", file=sys.stderr)
    fr = run_factor_registry()

    print("Running strategy registry...", file=sys.stderr)
    sr = run_strategy_registry()

    print("Running strategy lifecycle...", file=sys.stderr)
    sl = run_strategy_lifecycle()

    print("Running trading permission...", file=sys.stderr)
    tp = run_trading_permission()

    print("Running engine risk...", file=sys.stderr)
    er = run_engine_risk()

    # Combine all
    baseline = {
        "metadata": {
            "seed": SEED,
            "n_bars": N_BARS,
            "n_symbols": N_SYMBOLS,
            "symbols": SYMBOLS,
            "start_date": str(START_DATE),
            "freq": FREQ,
            "initial_prices": INITIAL_PRICES,
            "annual_drift": ANNUAL_DRIFT,
            "annual_vol": ANNUAL_VOL,
            "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
            "precision_policy": {
                "ratios_decimals": 6,
                "prices_equity_decimals": 8,
                "counts_exact": True,
                "percentages_as_fraction": True,
            },
        },
        **bt,
        **exec_sim,
        **perf,
        **fp,
        **fr,
        **sr,
        **sl,
        **tp,
        **er,
    }
    return baseline


def write_baseline(baseline: dict[str, Any]) -> None:
    """Write baseline to JSON file."""
    BASELINE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(BASELINE_PATH, "w") as f:
        json.dump(baseline, f, indent=2, sort_keys=True)
    print(f"Baseline written to {BASELINE_PATH}", file=sys.stderr)


def check_baseline(baseline: dict[str, Any]) -> tuple[bool, list[str]]:
    """Check current baseline against stored baseline. Returns (ok, diffs)."""
    if not BASELINE_PATH.exists():
        return False, [f"Baseline file not found: {BASELINE_PATH}"]

    with open(BASELINE_PATH) as f:
        stored = json.load(f)

    # Fields that are non-deterministic and should be excluded from comparison
    EXCLUDED_PATHS = {
        ".metadata.generated_at",
        ".strategy_lifecycle.singleton_id",
    }

    diffs = []

    def compare(path: str, a: Any, b: Any) -> None:
        # Skip excluded paths
        if path in EXCLUDED_PATHS:
            return

        if isinstance(a, dict) and isinstance(b, dict):
            all_keys = set(a.keys()) | set(b.keys())
            for k in all_keys:
                if k not in a:
                    diffs.append(f"{path}.{k}: missing in current (stored={b[k]})")
                elif k not in b:
                    diffs.append(f"{path}.{k}: missing in stored (current={a[k]})")
                else:
                    compare(f"{path}.{k}", a[k], b[k])
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                diffs.append(f"{path}: list length mismatch (current={len(a)}, stored={len(b)})")
            else:
                for i, (av, bv) in enumerate(zip(a, b)):
                    compare(f"{path}[{i}]", av, bv)
        elif a != b:
            # For floats, show the difference
            if isinstance(a, float) and isinstance(b, float):
                # Handle NaN comparison: NaN == NaN should be treated as equal
                if math.isnan(a) and math.isnan(b):
                    return  # Both NaN, considered equal
                diff = abs(a - b)
                diffs.append(f"{path}: {a} != {b} (diff={diff:.2e})")
            else:
                diffs.append(f"{path}: {a} != {b}")

    import math
    compare("", baseline, stored)
    return len(diffs) == 0, diffs


def main() -> int:
    parser = argparse.ArgumentParser(description="R0.3 Behaviour Baseline")
    parser.add_argument("--check", action="store_true", help="Check against stored baseline (exit 1 on drift)")
    parser.add_argument("--write", action="store_true", help="Regenerate and write baseline")
    args = parser.parse_args()

    if not args.check and not args.write:
        parser.error("Must specify --check or --write")

    baseline = collect_all_baselines()

    if args.write:
        write_baseline(baseline)
        print("OK: baseline written")
        return 0

    if args.check:
        ok, diffs = check_baseline(baseline)
        if ok:
            print("OK: baseline matches")
            return 0
        else:
            print("DRIFT DETECTED:")
            for d in diffs:
                print(f"  {d}")
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())