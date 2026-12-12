"""Backtest API routes."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.api.schemas import (
    BacktestRequest,
    BacktestResultResponse,
    BacktestSubmissionResponse,
    MonteCarloSummary,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Backtest result storage keyed by backtest_id
_backtests: dict[str, dict[str, Any]] = {}

# Persistent backtest state file
_BACKTEST_STATE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "paper_state", "backtests.jsonl",
)


def _load_backtests() -> None:
    """Restore in-memory backtest state from the JSONL file on module load."""
    if not os.path.exists(_BACKTEST_STATE):
        return
    try:
        with open(_BACKTEST_STATE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                bt_id = record.get("id")
                if bt_id:
                    _backtests[bt_id] = record
    except Exception as exc:
        logger.warning("Failed to load backtest state: %s", exc)


def _persist_backtest(backtest_id: str) -> None:
    """Append a backtest record to the JSONL file."""
    record = _backtests.get(backtest_id)
    if record is None:
        return
    try:
        os.makedirs(os.path.dirname(_BACKTEST_STATE), exist_ok=True)
        # Remove non-serializable request object before persisting
        clean = {k: v for k, v in record.items() if k != "request"}
        with open(_BACKTEST_STATE, "a", encoding="utf-8") as f:
            f.write(json.dumps(clean, default=str) + "\n")
    except Exception as exc:
        logger.warning("Failed to persist backtest %s: %s", backtest_id, exc)


# Load existing state on import
_load_backtests()


_MC_MIN_TRADES = 30
_MC_SIMULATIONS = 1000
_MC_SEED = 42


def _trade_pnl(trade: Any) -> float | None:
    """Read a closed-trade P&L from either an engine object or a dict row."""
    if isinstance(trade, dict):
        for key in ("pnl", "profit", "profit_abs"):
            if key in trade:
                value = trade[key]
                break
        else:
            return None
    else:
        value = getattr(trade, "pnl", None)
        if value is None:
            value = getattr(trade, "profit", None)
    try:
        pnl = float(value)
    except (TypeError, ValueError):
        return None
    return pnl if pnl == pnl and abs(pnl) != float("inf") else None


def _monte_carlo_summary(
    trades: list[Any],
    initial_capital: float,
    random_seed: int = _MC_SEED,
) -> MonteCarloSummary:
    """Bootstrap closed-trade returns; refuse to invent a distribution.

    A run with fewer than ``_MC_MIN_TRADES`` priced exits (or a non-positive
    initial capital) returns ``NOT_MEASURED`` with all numeric fields ``None``.
    That keeps "not measured" distinguishable from a measured flat result.
    """
    if initial_capital <= 0:
        return MonteCarloSummary(
            status="NOT_MEASURED",
            trade_count=0,
            reason="initial capital must be positive",
        )

    pnls = [p for p in (_trade_pnl(t) for t in trades) if p is not None]
    if len(pnls) < _MC_MIN_TRADES:
        return MonteCarloSummary(
            status="NOT_MEASURED",
            trade_count=len(pnls),
            random_seed=random_seed,
            reason=f"needs at least {_MC_MIN_TRADES} priced trades, found {len(pnls)}",
        )

    import pandas as pd

    from quant_nanggroe.engine.backtest.monte_carlo import MonteCarloSimulator

    returns = [p / initial_capital for p in pnls]
    simulator = MonteCarloSimulator(
        num_simulations=_MC_SIMULATIONS,
        random_seed=random_seed,
    )
    result = simulator.simulate_bootstrap(
        pd.Series(returns),
        initial_capital=initial_capital,
        metric="total_return",
    )
    return MonteCarloSummary(
        status="MEASURED",
        method="bootstrap_returns",
        num_simulations=result.num_simulations,
        trade_count=len(pnls),
        original_return=round(result.original_value, 6),
        mean_return=round(result.mean_value, 6),
        median_return=round(result.median_value, 6),
        p5_return=round(result.p5, 6),
        p95_return=round(result.p95, 6),
        probability_of_loss=round(result.probability_of_loss, 6),
        random_seed=random_seed,
    )



def _run_backtest(backtest_id: str, request: BacktestRequest) -> None:
    """Execute a backtest synchronously and store the results.

    Supports both core and freqtrade engines depending on request.engine.
    """
    try:
        import numpy as np
        import pandas as pd

        from quant_nanggroe.engine.backtest.engine import BacktestConfig, BacktestEngine, MarketType
        from quant_nanggroe.engine.backtest.loaders.yfinance_loader import YFinanceLoader
        from quant_nanggroe.engine.strategies import create_strategy

        # Mark as running
        _backtests[backtest_id]["status"] = "RUNNING"

        loader = YFinanceLoader()
        symbol = request.symbol
        yf_symbol = symbol if "." in symbol else f"{symbol}.US"
        data_map = loader.fetch(
            codes=[yf_symbol],
            start_date=request.start_date,
            end_date=request.end_date,
            interval="1D",
        )

        price_df_raw = data_map.get(yf_symbol) or data_map.get(symbol)
        if price_df_raw is None or (hasattr(price_df_raw, 'empty') and price_df_raw.empty):
            _backtests[backtest_id]["status"] = "FAILED"
            _backtests[backtest_id]["error"] = f"No price data available for {symbol}"
            _persist_backtest(backtest_id)
            return

        close = price_df_raw["close"] if "close" in price_df_raw.columns else price_df_raw.iloc[:, 0]
        prices = price_df_raw[["close"]].copy()
        prices.columns = [symbol]

        if getattr(request, "engine", "core") == "freqtrade":
            ohlcv = pd.DataFrame({
                "open": price_df_raw["open"] if "open" in price_df_raw.columns else close,
                "high": price_df_raw["high"] if "high" in price_df_raw.columns else close,
                "low": price_df_raw["low"] if "low" in price_df_raw.columns else close,
                "close": close,
                "volume": (
                    price_df_raw["volume"] if "volume" in price_df_raw.columns
                    else pd.Series(1e6, index=close.index)
                ),
            })
            strategy_name = request.strategy
            try:
                strategy = create_strategy(strategy_name)
                warmup = strategy.warmup_period() if hasattr(strategy, "warmup_period") else 0
                raw_signal = np.zeros(len(ohlcv))
                from quant_nanggroe.types.signals import Signal, SignalType
                for i in range(warmup, len(ohlcv)):
                    window = ohlcv.iloc[: i + 1]
                    sig = strategy.generate_signal(window)
                    if sig is not None and isinstance(sig, Signal):
                        raw_signal[i] = 1.0 if sig.signal_type == SignalType.BUY else -1.0 if sig.signal_type == SignalType.SELL else 0.0
                    else:
                        raw_signal[i] = 0.0
                signals = pd.DataFrame(raw_signal, index=prices.index, columns=[symbol])
            except Exception as strat_exc:
                logger.error("Strategy '%s' failed (%s) — no silent SMA fallback; marking backtest FAILED", strategy_name, strat_exc)
                raise

            from quant_nanggroe.engine.backtest.freqtrade_engine import FreqtradeEngine
            engine = FreqtradeEngine(config=BacktestConfig(
                initial_capital=request.initial_capital,
                commission_rate=request.commission,
                slippage_bps=request.slippage * 10000,
                market=MarketType.EQUITY,
            ))
            freqtrade_result = engine.run_from_cached_ohlcv(
                symbol=symbol,
                signals=signals,
                initial_capital=request.initial_capital,
                fee=request.commission,
            )
            metrics = freqtrade_result.get("metrics", {})
            equity_curve = freqtrade_result.get("equity_curve", pd.Series(dtype=float))
            trades = freqtrade_result.get("trades", [])
            curve_data = [round(float(v), 2) for v in equity_curve.values[:200]] if hasattr(equity_curve, "values") else []
            _backtests[backtest_id].update({
                "status": "COMPLETED",
                "total_return": metrics.get("total_return", 0.0),
                "sharpe_ratio": metrics.get("sharpe_ratio", 0.0),
                "max_drawdown": metrics.get("max_drawdown", 0.0),
                "win_rate": metrics.get("win_rate", 0.0),
                "total_trades": len(trades),
                "profit_factor": metrics.get("profit_factor", 0.0),
                "avg_trade_pnl": metrics.get("avg_trade_pnl", 0.0),
                "avg_win": metrics.get("avg_win", 0.0),
                "avg_loss": metrics.get("avg_loss", 0.0),
                "equity_curve": curve_data,
                "final_equity": metrics.get("final_equity", request.initial_capital),
            })
        else:
            strategy_name = request.strategy
            try:
                strategy = create_strategy(strategy_name)
                warmup = strategy.warmup_period() if hasattr(strategy, "warmup_period") else 0
                raw_signal = np.zeros(len(close))
                from quant_nanggroe.types.signals import Signal, SignalType
                for i in range(warmup, len(prices)):
                    window = prices.iloc[: i + 1]
                    sig = strategy.generate_signal(window)
                    if sig is not None and isinstance(sig, Signal):
                        raw_signal[i] = 1.0 if sig.signal_type == SignalType.BUY else -1.0 if sig.signal_type == SignalType.SELL else 0.0
                    else:
                        raw_signal[i] = 0.0
                signals = pd.DataFrame(raw_signal, index=prices.index, columns=[symbol])
            except Exception as strat_exc:
                logger.error("Strategy '%s' failed (%s) — no silent SMA fallback; marking backtest FAILED", strategy_name, strat_exc)
                raise

            config = BacktestConfig(
                initial_capital=request.initial_capital,
                commission_rate=request.commission,
                slippage_bps=request.slippage * 10000,
                market=MarketType.EQUITY,
            )
            engine = BacktestEngine(config)
            result = engine.run(prices, signals)

            metrics = result.get("metrics", {})
            equity_curve = result.get("equity_curve")
            trades = result.get("trades", [])
            curve_data = [round(float(v), 2) for v in equity_curve.values[:200]] if equity_curve is not None and len(equity_curve) > 0 else []
            _backtests[backtest_id].update({
                "status": "COMPLETED",
                "total_return": metrics.get("total_return", 0.0),
                "sharpe_ratio": metrics.get("sharpe_ratio", 0.0),
                "max_drawdown": metrics.get("max_drawdown", 0.0),
                "win_rate": metrics.get("win_rate", 0.0),
                "total_trades": len(trades),
                "profit_factor": metrics.get("profit_factor", 0.0),
                "avg_trade_pnl": metrics.get("avg_trade_pnl", 0.0),
                "avg_win": metrics.get("avg_win", 0.0),
                "avg_loss": metrics.get("avg_loss", 0.0),
                "equity_curve": curve_data,
                "final_equity": result.get("final_equity", request.initial_capital),
            })

        _backtests[backtest_id]["monte_carlo"] = _monte_carlo_summary(
            trades, request.initial_capital
        ).model_dump()
        _persist_backtest(backtest_id)
    except Exception as exc:
        logger.error("backtest_execution_failed id=%s error=%s", backtest_id, exc)
        _backtests[backtest_id]["status"] = "FAILED"
        _backtests[backtest_id]["error"] = str(exc)
        _persist_backtest(backtest_id)


@router.post("/run", response_model=BacktestSubmissionResponse)
async def submit_backtest(request: BacktestRequest, http_request: Request) -> BacktestSubmissionResponse:
    """Submit a backtest for execution.

    Queues a backtest run with the specified strategy and parameters.
    The backtest is executed asynchronously using the BacktestEngine
    with data loaded from YFinanceLoader.

    Args:
        request: BacktestRequest with strategy configuration.

    Returns:
        BacktestSubmissionResponse with backtest ID and status.

    Raises:
        HTTPException 428: no pre-registered experiment contract exists for
            ``request.strategy`` (blueprint §12). Registration is deliberate;
            see ``quant_nanggroe.research.experiment_contract``.
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.TRADER)
    from quant_nanggroe.research.experiment_contract import (
        ExperimentContractError,
        require_contract_for_backtest,
    )

    try:
        require_contract_for_backtest(request.strategy)
    except ExperimentContractError as exc:
        raise HTTPException(status_code=428, detail=str(exc)) from exc

    backtest_id = str(uuid.uuid4())
    _backtests[backtest_id] = {
        "id": backtest_id,
        "status": "QUEUED",
        "symbol": request.symbol,
        "strategy": request.strategy,
        "request": request,
    }
    _persist_backtest(backtest_id)

    # Run the backtest in a background thread so the API returns immediately
    asyncio.get_event_loop().run_in_executor(
        None,
        _run_backtest,
        backtest_id,
        request,
    )

    return BacktestSubmissionResponse(
        backtest_id=backtest_id,
        symbol=request.symbol,
        strategy=request.strategy,
    )


@router.get("/result/{backtest_id}", response_model=BacktestResultResponse)
async def get_backtest_result(backtest_id: str) -> BacktestResultResponse:
    """Get backtest results by ID.

    Args:
        backtest_id: Backtest identifier returned from submission.

    Returns:
        BacktestResultResponse with results or current status.
    """
    bt = _backtests.get(backtest_id)
    if not bt:
        return BacktestResultResponse(
            backtest_id=backtest_id,
            status="NOT_FOUND",
            symbol="",
            strategy="",
            error="Backtest not found",
        )

    return BacktestResultResponse(
        backtest_id=backtest_id,
        status=bt.get("status", "UNKNOWN"),
        symbol=bt["symbol"],
        strategy=bt["strategy"],
        total_return=bt.get("total_return", 0.0),
        sharpe_ratio=bt.get("sharpe_ratio", 0.0),
        max_drawdown=bt.get("max_drawdown", 0.0),
        win_rate=bt.get("win_rate", 0.0),
        total_trades=bt.get("total_trades", 0),
        profit_factor=bt.get("profit_factor", 0.0),
        avg_trade_pnl=bt.get("avg_trade_pnl", 0.0),
        avg_win=bt.get("avg_win", 0.0),
        avg_loss=bt.get("avg_loss", 0.0),
        equity_curve=bt.get("equity_curve", []),
        monte_carlo=bt.get("monte_carlo"),
        error=bt.get("error"),
    )


@router.get("/list")
async def list_backtests() -> dict[str, Any]:
    """List all backtests.

    Returns:
        Dict with list of backtest summaries.
    """
    return {
        "backtests": [
            {
                "id": bt["id"],
                "status": bt.get("status", "UNKNOWN"),
                "symbol": bt["symbol"],
                "strategy": bt["strategy"],
            }
            for bt in _backtests.values()
        ],
        "total": len(_backtests),
    }

@router.get("/strategies")
async def list_strategies() -> list[dict[str, Any]]:
    """List available strategies from the live registry.

    Includes walk-forward validation status when WalkForwardRegistry
    has results for a strategy.
    """
    from quant_nanggroe.api.routes.strategies import get_strategy_metadata
    from quant_nanggroe.engine.strategies import create_strategy
    from quant_nanggroe.engine.strategies import list_strategies as _list

    # Lazy-load WalkForwardRegistry for validation status
    wf_registry = None
    try:
        from quant_nanggroe.engine.strategy.registry import WalkForwardRegistry
        wf_registry = WalkForwardRegistry()
    except Exception:
        pass

    result = []
    for name in _list():
        meta = get_strategy_metadata(name)
        try:
            s = create_strategy(name)
            required = s.required_columns() if hasattr(s, "required_columns") else []
        except Exception:
            required = []

        # Walk-forward validation status
        wf_status: dict[str, Any] = {"validated": False, "oos_sharpe": None, "decayed": None}
        if wf_registry is not None:
            wf_meta = wf_registry.get(name)
            if wf_meta is not None and wf_meta.oos_sharpes:
                avg_oos = sum(wf_meta.oos_sharpes) / len(wf_meta.oos_sharpes)
                wf_status = {
                    "validated": True,
                    "oos_sharpe": round(avg_oos, 4),
                    "n_windows": len(wf_meta.oos_sharpes),
                    # Same three-state rule as /walk-forward/status (see the
                    # comment there): decay is a COMPARISON between a fold's
                    # own in-sample and out-of-sample Sharpe. summary()
                    # answers decay=None exactly when that comparison cannot
                    # be made, and decayed() then answers None too. Reporting
                    # that as False here would assert "did not decay" for a
                    # comparison that was never made — so reuse the registry's
                    # own statement of unavailability as the third state and
                    # only ask decayed() when it has an answer to give.
                    "decayed": (
                        None
                        if _measured(wf_registry.summary(name).get("decay")) is None
                        else bool(wf_registry.decayed(name))
                    ),
                }

        result.append({
            # The registry key is what create_strategy() and the experiment
            # contract accept. Stripping underscores produced ids such as
            # "macd" for a registered "m_a_c_d" and made every selection 428/400.
            "id": name,
            "name": name.replace("_", " ").title(),
            "status": "idle",
            "sharpe": 0.0,
            "category": meta.get("category", ""),
            "asset_classes": meta.get("asset_classes", []),
            "required_columns": required,
            "walk_forward": wf_status,
        })
    return result


@router.get("/engines")
async def list_engines() -> list[str]:
    """Available backtest engines via real codebase introspection.

    Mirrors dashboard/src/app/api/backtest/engines/route.ts: each engine
    name is listed only when its class actually imports.
    """
    engines: list[str] = []
    try:
        from quant_nanggroe.engine.strategies.strategy_evolver import StrategyEvolver  # noqa: F401
        engines.append("StrategyEvolver (real backtest)")
    except Exception:
        pass
    try:
        from quant_nanggroe.engine.backtest.freqtrade_engine import FreqtradeEngine  # noqa: F401
        engines.append("FreqtradeEngine (event-driven)")
    except Exception:
        pass
    try:
        from quant_nanggroe.engine.strategies.self_finetune import SelfFineTuner  # noqa: F401
        engines.append("SelfFineTuner (param grid-search)")
    except Exception:
        pass
    try:
        from quant_nanggroe.engine.live.adaptive_integration import AdaptiveSignalPipeline  # noqa: F401
        engines.append("AdaptiveSignalPipeline (regime-based)")
    except Exception:
        pass
    try:
        from quant_nanggroe.engine.backtest.walk_forward import WalkForwardAnalyzer  # noqa: F401
        engines.append("WalkForward (5-fold)")
    except Exception:
        pass
    return engines


@router.get("/factors")
async def list_factors() -> list[dict[str, Any]]:
    """Factor zoos from the canonical registry.

    The previous body counted top-level definitions per file under
    ``engine/factors/``. That is not a factor count: files hold helpers, and
    the real catalog lives in ``FactorRegistry`` (class- and function-based
    factors loaded from zoos). The endpoint now reports registry zoos so the
    dashboard cannot disagree with the engine.
    """
    from fastapi import HTTPException

    try:
        from quant_nanggroe.engine.factors.registry import get_default_registry

        registry = get_default_registry()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Factor registry unavailable: {exc}") from exc

    health = registry.health()
    descriptions = {
        "alpha101": "WorldQuant Alpha101 formulas",
        "gtja191": "GTJA 191 short-horizon factors",
        "qlib158": "Qlib Alpha158 feature set",
        "academic": "Peer-reviewed factor definitions",
        "technical": "Price/volume technical factors",
        "fundamental": "Fundamental statement factors",
    }
    out = [
        {
            "name": zoo,
            "count": count,
            "description": descriptions.get(zoo, ""),
        }
        for zoo, count in sorted(health.get("by_zoo", {}).items())
        if count > 0
    ]
    if not out:
        raise HTTPException(status_code=503, detail="Factor registry loaded zero factors")
    return out


# ── Walk-Forward Analysis Endpoint ────────────────────────────────────────


@router.post("/walk-forward")
async def run_walk_forward(body: dict[str, Any], http_request: Request) -> dict[str, Any]:
    """Run walk-forward analysis on a strategy with real data.

    Body params:
        strategy: Strategy name (required)
        symbol: Symbol to test on (default: BTC-USD)
        period: Data period (default: 6mo)
        train_window: Training window in bars (default: 120)
        test_window: Test window in bars (default: 60)
        mode: Walk-forward mode: rolling|anchored|cpcv (default: cpcv)
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.TRADER)
    try:
        import pandas as pd
        import yfinance as yf

        from quant_nanggroe.engine.backtest.engine import BacktestConfig, BacktestEngine
        from quant_nanggroe.engine.backtest.walk_forward import WalkForwardAnalyzer
        from quant_nanggroe.engine.strategies import create_strategy

        strategy_name = body.get("strategy")
        if not strategy_name:
            return {"error": "strategy parameter required"}

        symbol = body.get("symbol", "BTC-USD")
        period = body.get("period", "6mo")
        train_window = int(body.get("train_window", 120))
        test_window = int(body.get("test_window", 60))
        mode = body.get("mode", "cpcv")

        # Fetch data
        ticker_map = {
            "BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD",
            "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
        }
        yf_sym = ticker_map.get(symbol, symbol)
        df = yf.Ticker(yf_sym).history(period=period)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]

        if len(df) < train_window + test_window + 20:
            return {
                "error": f"Insufficient data: {len(df)} bars < {train_window + test_window + 20} required",
                "symbol": symbol,
                "strategy": strategy_name,
            }

        # Create strategy instance
        strategy = create_strategy(strategy_name)
        if strategy is None:
            return {"error": f"Strategy '{strategy_name}' not found"}

        # Infer bars_per_year from data spacing
        med_delta = df.index.to_series().diff().median()
        if med_delta is not None and med_delta.total_seconds() > 0:
            bars_per_year = int(pd.Timedelta(days=365) / med_delta)
        else:
            bars_per_year = 252

        # Configure engine
        engine = BacktestEngine(BacktestConfig(
            initial_capital=10000.0,
            commission_rate=0.001,
            slippage_bps=5.0,
            bars_per_year=bars_per_year,
        ))

        # Run walk-forward with per-fold strategy re-fitting
        analyzer = WalkForwardAnalyzer(
            engine=engine,
            train_window=train_window,
            test_window=test_window,
            mode=mode,
            purge_gap=5,
            embargo=3,
        )

        wf_result = analyzer.analyze_strategy(
            prices=df,
            strategy_class=type(strategy),
            strategy_params={},
        )

        # Format results
        windows = wf_result.get("windows", [])
        aggregate = wf_result.get("aggregate", {})
        stability = wf_result.get("stability")

        return {
            "strategy": strategy_name,
            "symbol": symbol,
            "mode": mode,
            "n_folds": len(windows),
            "aggregate": aggregate,
            "stability": {
                "sharpe_stability": stability.sharpe_stability if stability else 0.0,
                "return_stability": stability.return_stability if stability else 0.0,
                "sharpe_positive_rate": stability.sharpe_positive_rate if stability else 0.0,
                "effective_tests": stability.effective_tests if stability else 0,
            } if stability else {},
            "windows": [
                {
                    "fold": i + 1,
                    "train_period": f"{w.train_start.date()} → {w.train_end.date()}",
                    "test_period": f"{w.test_start.date()} → {w.test_end.date()}",
                    "is_sharpe": round(w.in_sample_sharpe, 4),
                    "oos_sharpe": round(w.out_of_sample_sharpe, 4),
                    "is_return": round(w.in_sample_return, 4),
                    "oos_return": round(w.out_of_sample_return, 4),
                    "degradation": round(w.degradation_ratio, 4),
                    "oos_trades": w.oos_trades,
                }
                for i, w in enumerate(windows)
            ],
            "status": "completed",
        }
    except Exception as exc:
        logger.error("walk_forward_failed: %s", exc)
        return {"error": str(exc), "status": "failed"}


# ── Parameter Tuning Endpoint ─────────────────────────────────────────────


@router.post("/tune")
async def tune_strategy(body: dict[str, Any], http_request: Request) -> dict[str, Any]:
    """Auto-tune strategy parameters using grid search + walk-forward validation.

    Body params:
        strategy: Strategy name (required)
        symbol: Symbol to test on (default: BTC-USD)
        period: Data period (default: 1y)
        param_grid: Dict of param_name -> [values] to search
        top_n: Return top N results (default: 5)
        n_windows: Walk-forward windows (default: 4)

    A tune is a research backtest: it requires a pre-registered contract, and
    every requested grid value must already be declared there. A grid that
    grows after results were seen is exactly the selection bias the contract
    exists to prevent, so it is refused rather than silently expanded.
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.TRADER)
    from quant_nanggroe.research.experiment_contract import ExperimentContractError, require_contract_for_backtest

    strategy_name = body.get("strategy")
    if not strategy_name:
        return {"error": "strategy parameter required"}
    try:
        contract = require_contract_for_backtest(str(strategy_name))
    except ExperimentContractError as exc:
        return {"error": str(exc), "status": "refused", "reason_code": "NO_EXPERIMENT_CONTRACT"}

    requested = body.get("param_grid") or {}
    undeclared: dict[str, list[Any]] = {}
    for axis, values in requested.items():
        declared = set(contract.parameter_grid.get(axis, ()))
        extra = [v for v in (values or []) if v not in declared]
        if axis not in contract.parameter_grid or extra:
            undeclared[str(axis)] = extra
    if undeclared:
        return {
            "error": "param_grid exceeds the pre-registered contract",
            "status": "refused",
            "reason_code": "GRID_NOT_PREREGISTERED",
            "undeclared": undeclared,
        }

    try:
        import pandas as pd
        import yfinance as yf

        from quant_nanggroe.engine.backtest.auto_tune import AutoTuner, ParameterGrid

        strategy_name = body.get("strategy")
        if not strategy_name:
            return {"error": "strategy parameter required"}

        param_grid = body.get("param_grid")
        if not param_grid:
            return {"error": "param_grid parameter required (e.g. {'fast_period': [10, 20, 30]})"}

        symbol = body.get("symbol", "BTC-USD")
        period = body.get("period", "1y")
        top_n = int(body.get("top_n", 5))
        n_windows = int(body.get("n_windows", 4))

        # Fetch data
        ticker_map = {
            "BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD",
            "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
        }
        yf_sym = ticker_map.get(symbol, symbol)
        df = yf.Ticker(yf_sym).history(period=period)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]

        if len(df) < 100:
            return {"error": f"Insufficient data: {len(df)} bars < 100 required"}

        # Run auto-tuning
        tuner = AutoTuner(
            strategy_name=strategy_name,
            param_grid=ParameterGrid(param_grid),
            data=df,
            n_windows=n_windows,
        )
        results = tuner.tune(top_n=top_n, verbose=False)

        return {
            "strategy": strategy_name,
            "symbol": symbol,
            "n_combinations_tested": len(results),
            "top_results": [
                {
                    "rank": i + 1,
                    "params": r.params,
                    "sharpe": round(r.sharpe, 4),
                    "total_return": round(r.total_return, 4),
                    "num_trades": r.num_trades,
                }
                for i, r in enumerate(results)
            ],
            "status": "completed",
        }
    except Exception as exc:
        logger.error("tune_failed: %s", exc)
        return {"error": str(exc), "status": "failed"}


# ── Batch Walk-Forward for All Strategies ─────────────────────────────────


@router.post("/walk-forward/batch")
async def batch_walk_forward(body: dict[str, Any] | None = None, *, http_request: Request) -> dict[str, Any]:
    """Run walk-forward validation on all registered strategies.

    Body params (optional):
        symbol: Symbol to test on (default: BTC-USD)
        period: Data period (default: 6mo)
        max_strategies: Limit number of strategies (default: 50)
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.TRADER)
    try:
        import pandas as pd
        import yfinance as yf

        from quant_nanggroe.engine.backtest.engine import BacktestConfig, BacktestEngine
        from quant_nanggroe.engine.backtest.walk_forward import WalkForwardAnalyzer
        from quant_nanggroe.engine.strategies import create_strategy, list_strategies
        from quant_nanggroe.engine.strategy.registry import WalkForwardRegistry

        body = body or {}
        symbol = body.get("symbol", "BTC-USD")
        period = body.get("period", "6mo")
        max_strategies = int(body.get("max_strategies", 50))

        # Fetch data once
        ticker_map = {
            "BTC-USD": "BTC-USD", "ETH-USD": "ETH-USD",
            "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
        }
        yf_sym = ticker_map.get(symbol, symbol)
        df = yf.Ticker(yf_sym).history(period=period)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]

        if len(df) < 200:
            return {"error": f"Insufficient data: {len(df)} bars < 200 required"}

        # Infer bars_per_year
        med_delta = df.index.to_series().diff().median()
        if med_delta is not None and med_delta.total_seconds() > 0:
            bars_per_year = int(pd.Timedelta(days=365) / med_delta)
        else:
            bars_per_year = 252

        engine = BacktestEngine(BacktestConfig(
            initial_capital=10000.0,
            commission_rate=0.001,
            slippage_bps=5.0,
            bars_per_year=bars_per_year,
        ))

        wf_registry = WalkForwardRegistry()
        all_names = list_strategies()[:max_strategies]

        results = []
        for name in all_names:
            try:
                strategy = create_strategy(name)
                if strategy is None:
                    continue

                analyzer = WalkForwardAnalyzer(
                    engine=engine,
                    train_window=max(120, int(len(df) * 0.6)),
                    test_window=max(60, int(len(df) * 0.2)),
                    mode="rolling",
                    purge_gap=5,
                    embargo=3,
                )

                wf_result = analyzer.analyze_strategy(
                    prices=df,
                    strategy_class=type(strategy),
                    strategy_params={},
                )

                aggregate = wf_result.get("aggregate", {})
                oos_sharpe = aggregate.get("avg_oos_sharpe", 0.0)
                oos_return = aggregate.get("avg_oos_return", 0.0)
                n_folds = len(wf_result.get("windows", []))

                # Record in WalkForwardRegistry
                try:
                    from quant_nanggroe.engine.strategy.registry import WalkForwardResult as WFResult
                    wf_registry.register(name)
                    wf_reg_result = WFResult(
                        window_index=0,
                        train_sharpe=aggregate.get("avg_is_sharpe", 0.0),
                        test_sharpe=oos_sharpe,
                        train_return=aggregate.get("avg_is_return", 0.0),
                        test_return=oos_return,
                        train_max_dd=aggregate.get("avg_is_max_dd", 0.0),
                        test_max_dd=aggregate.get("avg_oos_max_dd", 0.0),
                    )
                    wf_registry.record_walk_forward(name, wf_reg_result)
                except Exception:
                    pass

                results.append({
                    "strategy": name,
                    "n_folds": n_folds,
                    "oos_sharpe": round(oos_sharpe, 4),
                    "oos_return": round(oos_return, 4),
                    "status": "validated" if n_folds > 0 else "no_folds",
                })
            except Exception as exc:
                results.append({
                    "strategy": name,
                    "status": "error",
                    "error": str(exc),
                })

        # Sort by OOS Sharpe descending
        results.sort(key=lambda x: x.get("oos_sharpe", 0.0), reverse=True)

        return {
            "symbol": symbol,
            "n_strategies_tested": len(results),
            "results": results,
            "status": "completed",
        }
    except Exception as exc:
        logger.error("batch_walk_forward_failed: %s", exc)
        return {"error": str(exc), "status": "failed"}


# ── Walk-Forward Status Endpoint ──────────────────────────────────────────


def _measured(value: Any) -> float | None:
    """Pass a measured number through; anything else crosses the wire as null.

    summary() reports None for a figure it has no reference for — a fold whose
    training window starts at bar 0 has no in-sample Sharpe, so there is no
    number to report. `dict.get(key, default)` cannot express that (summary
    always emits the key), and substituting 0.0 would only recreate the
    fabricated measurement one layer up: a reader would see "0.00" and could
    not tell it apart from a strategy that genuinely measured zero.

    So null stays null, and the consumer is required to handle "unknown".
    Booleans are excluded deliberately: `isinstance(True, int)` is True, and
    a flag must never cross as 1.0.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _measured_count(value: Any) -> int:
    """A count is compared with `> 0`, so a missing or non-integer is 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return int(value)


@router.get("/walk-forward/status")
async def walk_forward_status() -> dict[str, Any]:
    """Get walk-forward validation status for all strategies.

    Returns summary from WalkForwardRegistry including OOS Sharpe,
    decay status, and stability metrics.

    A figure the registry could not measure is emitted as JSON null, never as
    0.0. `decayed` is a three-state field: true, false, or null for "not
    decidable" (no fold has a training reference to compare against).
    """
    try:
        from quant_nanggroe.engine.strategy.registry import WalkForwardRegistry

        wf_registry = WalkForwardRegistry()
        all_strategies = wf_registry.list()

        results = []
        for meta in all_strategies:
            summary = wf_registry.summary(meta.name)
            n_windows = _measured_count(summary.get("n_windows"))
            # A strategy with no recorded folds has NO measurement, and
            # summary() still answers 0.0 for its test Sharpe and stability. A
            # 0.0 there is a fabricated figure -- the UI would print "0.00" for a
            # strategy that was never run, indistinguishable from one that
            # genuinely scored zero. With no windows there is no denominator,
            # so every measured field reports null.
            if n_windows > 0:
                avg_train_sharpe = _measured(summary.get("avg_train_sharpe"))
                avg_test_sharpe = _measured(summary.get("avg_test_sharpe"))
                decay = _measured(summary.get("decay"))
                stability = _measured(summary.get("stability"))
            else:
                avg_train_sharpe = avg_test_sharpe = decay = stability = None
            # Decay is a COMPARISON between a fold's own in-sample and
            # out-of-sample Sharpe. summary() returns decay=None exactly when
            # that comparison cannot be made, and decayed() then answers False
            # — which on its own reads as "did not decay". Reuse the registry's
            # own statement of unavailability as the third state so the route
            # never re-derives the rule, and only ask decayed() when it has an
            # answer to give.
            if decay is None:
                decayed: bool | None = None
            else:
                decayed = bool(wf_registry.decayed(meta.name))
            results.append({
                "strategy": meta.name,
                "status": meta.status,
                "n_windows": n_windows,
                "avg_train_sharpe": avg_train_sharpe,
                "avg_test_sharpe": avg_test_sharpe,
                "decay": decay,
                "stability": stability,
                "decayed": decayed,
            })

        # Sort by avg_test_sharpe descending. An unmeasured OOS Sharpe sorts
        # last rather than raising: subtracting None is a TypeError, and the
        # `try` above would turn a sort bug into a 200 OK full-table outage.
        results.sort(
            key=lambda r: (
                r["avg_test_sharpe"] if r["avg_test_sharpe"] is not None else float("-inf")
            ),
            reverse=True,
        )

        # Best OOS performers
        best_oos = wf_registry.best_oos(n=5)

        decidable = [r for r in results if r["decayed"] is not None]
        return {
            "total_strategies": len(results),
            "validated": sum(1 for r in results if r["n_windows"] > 0),
            # Counted over decidable rows only. Folding "unknown" in here would
            # report fewer decays than were actually observed.
            "decayed": sum(1 for r in decidable if r["decayed"]),
            # Named, not hidden: a reader must be able to see how much of the
            # registry this verdict covers.
            "decayed_unknown": len(results) - len(decidable),
            "results": results,
            "best_oos": best_oos,
            "status": "ok",
        }
    except Exception as exc:
        logger.error("walk_forward_status_failed: %s", exc)
        return {"error": str(exc), "status": "failed"}


# ── Evolution Status Endpoint ─────────────────────────────────────────────


@router.get("/evolution/status")
async def evolution_status() -> dict[str, Any]:
    """Get strategy evolution status from StrategyEvolver.

    Returns evolution statistics and recent attempts.
    """
    try:
        from quant_nanggroe.engine.strategies.strategy_evolver import StrategyEvolver

        evolver = StrategyEvolver()
        stats = evolver.get_stats()
        history = evolver.get_history()[-10:]  # Last 10 attempts

        return {
            "stats": stats,
            "recent_attempts": [
                {
                    "strategy": a.strategy_name,
                    "metric": a.metric,
                    "baseline": round(a.baseline_value, 4),
                    "mutated": round(a.mutated_value, 4),
                    "accepted": a.accepted,
                    "reason": a.reason,
                    "timestamp": a.timestamp,
                }
                for a in history
            ],
            "status": "ok",
        }
    except Exception as exc:
        logger.error("evolution_status_failed: %s", exc)
        return {"error": str(exc), "status": "failed"}
