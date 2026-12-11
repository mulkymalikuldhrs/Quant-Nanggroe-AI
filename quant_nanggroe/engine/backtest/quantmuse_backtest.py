"""QuantMuse backtest adapter for QNA.

Converts QNA bar data to QuantMuse DataFrame contract,
invokes QuantMuse backtest path, and converts results into QNA BacktestReport.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from quant_nanggroe.engine.backtest.portfolio import TradeRecord
from quant_nanggroe.engine.backtest.report import BacktestReport


class QuantMuseBacktestError(Exception):
    """Raised when QuantMuse backtest cannot proceed."""


def run_quantmuse_backtest(
    strategy_name: str,
    ohlcv: pd.DataFrame,
    params: Optional[Dict[str, Any]] = None,
) -> BacktestReport:
    """Run a QuantMuse-style backtest and return a QNA BacktestReport.

    - Converts QNA OHLCV to QuantMuse DataFrame schema.
    - Invokes QuantMuse backtest path.
    - Converts QuantMuse trade records into QNA TradeRecord.
    - Builds BacktestReport from QNA reporting module.
    """
    try:
        import quantmuse  # noqa: F401 - optional dependency gate
        from quantmuse.data_service.backtest import BacktestEngine
        from quantmuse.data_service.strategies import strategy_registry
    except Exception as exc:  # pragma: no cover - optional dep missing
        raise QuantMuseBacktestError(f"QuantMuse dependency unavailable: {exc}") from exc

    if ohlcv is None or ohlcv.empty:
        raise QuantMuseBacktestError("OHLCV data is empty")

    required_cols = {"open", "high", "low", "close", "volume"}
    missing = required_cols.difference(ohlcv.columns)
    if missing:
        raise QuantMuseBacktestError(f"OHLCV missing columns: {missing}")

    strategy_cls = strategy_registry.get_strategy(strategy_name)
    strategy = strategy_cls(parameters=params or {})

    engine = BacktestEngine(initial_capital=100_000)
    results = engine.run_backtest(strategy, ohlcv.copy())

    trades: list[TradeRecord] = []
    for trade in getattr(results, "trades", []) or []:
        trades.append(
            TradeRecord(
                symbol=str(trade.get("symbol", "")),
                direction=int(trade.get("direction", 1)),
                entry_price=float(trade.get("entry_price", 0.0)),
                exit_price=float(trade.get("exit_price", 0.0)),
                entry_time=pd.Timestamp(trade.get("entry_time")),
                exit_time=pd.Timestamp(trade.get("exit_time")),
                size=float(trade.get("size", 0.0)),
                pnl=float(trade.get("pnl", 0.0)),
                pnl_pct=float(trade.get("pnl_pct", 0.0)),
                exit_reason=str(trade.get("exit_reason", "")),
                commission=float(trade.get("commission", 0.0)),
                holding_bars=int(trade.get("holding_bars", 0)),
            )
        )

    report = BacktestReport(
        trades=trades,
        equity_curve=getattr(results, "equity_curve", None),
        metrics=getattr(results, "metrics", {}),
    )
    return report


__all__ = ["run_quantmuse_backtest", "QuantMuseBacktestError"]
