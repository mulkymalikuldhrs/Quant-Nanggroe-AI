"""Portfolio API routes."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.api.schemas import (
    PortfolioRiskResponse,
    PortfolioSummaryResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _journal_daily_returns(
    current_equity: float, lookback_days: int = 252, db_path: Any = None,
) -> list[float]:
    """Derive daily returns from the trade journal (data/trade_history.db).

    Sums closed-trade PnL per UTC day, rebuilds the equity curve backwards
    from current equity, and returns per-day simple returns oldest-first.
    Empty list when the journal is missing/empty — callers keep VaR at 0.0
    (honest "no data") rather than fabricating history.
    """
    try:
        import sqlite3
        from pathlib import Path

        db = Path(db_path) if db_path else Path(__file__).resolve().parents[3] / "data" / "trade_history.db"
        if not db.exists():
            return []
        with sqlite3.connect(str(db)) as conn:
            rows = conn.execute(
                "SELECT date(timestamp) AS day, SUM(pnl) AS pnl "
                "FROM trade_events WHERE traded = 1 "
                "GROUP BY day ORDER BY day ASC LIMIT ?",
                (lookback_days,),
            ).fetchall()
        if not rows:
            return []
        day_pnls = [(r[0], float(r[1] or 0.0)) for r in rows]
        total = sum(p for _, p in day_pnls)
        equity = float(current_equity) - total  # walk backwards from today
        out: list[float] = []
        for _, pnl in day_pnls:
            if equity > 0:
                out.append(pnl / equity)
            equity += pnl
        return out
    except Exception:
        logger.debug("journal_daily_returns_failed", exc_info=True)
        return []


def _get_exchange_manager(http_request: Request):
    """Retrieve the singleton ExchangeManager from services."""
    from quant_nanggroe.services import get_exchange_manager
    return get_exchange_manager(http_request.app)


def _mt5_account() -> dict[str, Any]:
    """Live broker account straight from the MT5 terminal (REAL-ONLY).

    Returns {} when the terminal is unreachable — callers must fail
    closed, never fabricate balance/equity.
    """
    try:
        import MetaTrader5 as mt5
        if not mt5.initialize():
            return {}
        info = mt5.account_info()
        out: dict[str, Any] = {}
        if info is not None:
            out = {
                "login": info.login,
                "server": info.server,
                "balance": float(info.balance),
                "equity": float(info.equity),
                "profit": float(info.profit),
                "margin": float(info.margin),
                "currency": info.currency,
            }
        mt5.shutdown()
        return out
    except Exception:
        logger.debug("mt5_account_failed", exc_info=True)
        return {}


@router.get("/broker-account")
async def get_broker_account() -> dict[str, Any]:
    """Live MT5 terminal account: balance/equity/floating (REAL broker truth).

    404-style empty dict when terminal unreachable — never fabricated.
    """
    acct = _mt5_account()
    if not acct:
        return {"connected": False, "source": "mt5"}
    acct["connected"] = True
    acct["source"] = "mt5"
    return acct


# ---------------------------------------------------------------------------
# Historical stress-test scenarios (percentage returns for a single day)
# ---------------------------------------------------------------------------
STRESS_SCENARIOS: dict[str, dict[str, float]] = {
    "2008_financial_crisis": {
        "description": "Lehman Brothers collapse (Sep 15, 2008)",
        "equity_shock": -0.047,   # S&P 500 single-day drop
        "vol_shock": 0.80,        # VIX spike
        "credit_spread_widen": 0.03,
        "liquidity_dry_up": 0.70,
    },
    "2020_covid_crash": {
        "description": "COVID-19 market crash (Mar 2020)",
        "equity_shock": -0.12,    # S&P 500 multi-day crash
        "vol_shock": 0.85,
        "credit_spread_widen": 0.04,
        "liquidity_dry_up": 0.60,
    },
    "flash_crash_2010": {
        "description": "Flash Crash (May 6, 2010)",
        "equity_shock": -0.09,    # Intraday drop
        "vol_shock": 0.65,
        "credit_spread_widen": 0.01,
        "liquidity_dry_up": 0.90,
    },
    "taper_tantrum_2013": {
        "description": "Taper Tantrum (May-Jun 2013)",
        "equity_shock": -0.06,
        "vol_shock": 0.45,
        "credit_spread_widen": 0.05,
        "liquidity_dry_up": 0.40,
    },
    "rate_shock_100bps": {
        "description": "Sudden 100bps rate hike",
        "equity_shock": -0.05,
        "vol_shock": 0.35,
        "credit_spread_widen": 0.02,
        "liquidity_dry_up": 0.25,
    },
    "crypto_winter_2022": {
        "description": "Crypto Winter / LUNA collapse (May 2022)",
        "equity_shock": -0.03,
        "vol_shock": 0.55,
        "credit_spread_widen": 0.015,
        "liquidity_dry_up": 0.50,
    },
}


@router.get("/summary", response_model=PortfolioSummaryResponse)
async def get_portfolio_summary(http_request: Request) -> PortfolioSummaryResponse:
    """Get portfolio summary.

    Returns current portfolio value, positions, and PnL by querying
    the ExchangeManager's aggregated portfolio.

    Args:
        http_request: HTTP request for accessing app state.

    Returns:
        PortfolioSummaryResponse with portfolio data.
    """
    try:
        from quant_nanggroe.api.schemas import PositionResponse
        from quant_nanggroe.services import get_risk_manager

        rm = get_risk_manager(http_request.app)
        status = rm.status()

        # Attempt to get real positions from ExchangeManager
        positions = []
        cash_balance = 0.0
        total_value = status.get("current_equity", 0.0)
        unrealized_pnl = 0.0

        try:
            em = _get_exchange_manager(http_request)
            portfolio = await em.get_aggregated_portfolio()
            total_value = portfolio.total_value
            cash_balance = portfolio.cash
            unrealized_pnl = portfolio.total_unrealized_pnl

            for symbol, pos in portfolio.positions.items():
                positions.append(
                    PositionResponse(
                        ticker=symbol,
                        amount=pos.quantity,
                        avg_price=pos.entry_price,
                        current_price=pos.current_price,
                        pnl=pos.market_value - pos.cost_basis if pos.cost_basis > 0 else 0.0,
                    )
                )
        except Exception:
            logger.exception("exchange_manager_portfolio_failed: ExchangeManager may not have connected exchanges")

        return PortfolioSummaryResponse(
            total_value=total_value,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=status.get("daily_pnl", 0.0),
            positions=positions,
            position_count=len(positions),
            cash_balance=cash_balance,
        )
    except Exception as exc:
        # A broker outage rendered as total_value=0.0, positions=[], pnl=0.0
        # with HTTP 200 — a flat $0 book, which is the exact lie /risk and
        # /stress-test in this same file were already hardened against. Live
        # exposure must never render as an empty account.
        logger.exception("portfolio_summary_failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Portfolio summary unavailable — broker read failed: {exc}",
        )


@router.get("/performance")
async def get_portfolio_performance(http_request: Request) -> dict[str, Any]:
    """Portfolio performance metrics computed from closed trade history via PnLEvaluator."""
    try:
        from quant_nanggroe.engine.analytics.pnl_evaluator import PnLEvaluator

        evaluator = PnLEvaluator(stats_dir="data/strategy_stats")
        # Aggregate across all strategies
        all_pnls: list[float] = []
        total_wins = 0
        total_trades = 0
        for strategy_name, trades in evaluator._trade_history.items():
            for t in trades:
                if t.is_closed():
                    pnl = t.realized_pnl()
                    all_pnls.append(pnl)
                    total_trades += 1
                    if pnl > 0:
                        total_wins += 1

        if not all_pnls:
            return {
                "total_return": 0.0,
                "cagr": 0.0,
                "sharpe_ratio": 0.0,
                "sortino_ratio": 0.0,
                "max_drawdown": 0.0,
                "win_rate": 0.0,
                "total_trades": 0,
                "status": "no_trades",
                "timestamp": datetime.now().isoformat(),
            }

        pnl_arr = np.array(all_pnls)
        total_return = float(np.sum(pnl_arr))
        win_rate = total_wins / total_trades if total_trades > 0 else 0.0

        # Sharpe ratio (annualized, assuming daily trades)
        if len(pnl_arr) > 1 and np.std(pnl_arr) > 0:
            sharpe = float(np.mean(pnl_arr) / np.std(pnl_arr) * np.sqrt(252))
        else:
            sharpe = 0.0

        # Sortino ratio (downside deviation only)
        downside = pnl_arr[pnl_arr < 0]
        if len(downside) > 0 and np.std(downside) > 0:
            sortino = float(np.mean(pnl_arr) / np.std(downside) * np.sqrt(252))
        else:
            sortino = 0.0

        # Max drawdown from cumulative PnL
        cum_pnl = np.cumsum(pnl_arr)
        running_max = np.maximum.accumulate(cum_pnl)
        drawdowns = running_max - cum_pnl
        max_dd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0

        return {
            "total_return": round(total_return, 6),
            "cagr": round(total_return, 6),  # simplified; real CAGR needs time span
            "sharpe_ratio": round(sharpe, 4),
            "sortino_ratio": round(sortino, 4),
            "max_drawdown": round(max_dd, 6),
            "win_rate": round(win_rate, 4),
            "total_trades": total_trades,
            "status": "live",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception:
        logger.exception("portfolio_performance_failed")
        return {
            "total_return": 0.0,
            "cagr": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "max_drawdown": 0.0,
            "win_rate": 0.0,
            "total_trades": 0,
            "status": "error",
            "timestamp": datetime.now().isoformat(),
        }


@router.get("/risk", response_model=PortfolioRiskResponse)
async def get_portfolio_risk(http_request: Request) -> PortfolioRiskResponse:
    """Get portfolio risk metrics.

    Returns VaR, CVaR, drawdown, and other risk metrics computed
    from the RiskManager's state.

    Args:
        http_request: HTTP request for accessing app state.

    Returns:
        PortfolioRiskResponse with risk metrics.
    """
    try:
        from quant_nanggroe.services import get_risk_manager

        rm = get_risk_manager(http_request.app)
        status = rm.status()

        dd_info = status.get("drawdown", {})

        risk_status = "OK"
        if status.get("overall_status") == "TRADING_HALT":
            risk_status = "HALT"

        # Compute VaR/CVaR if we have daily return history
        var_95 = 0.0
        cvar_95 = 0.0
        try:
            daily_returns = status.get("daily_returns", [])
            portfolio_value = status.get("current_equity", 10000.0)
            if not daily_returns:
                # RiskManager never provides daily_returns — derive from journal.
                daily_returns = _journal_daily_returns(float(portfolio_value))
            if daily_returns and len(daily_returns) >= 10:
                from quant_nanggroe.engine.risk.var import VaRCalculator

                var_calc = VaRCalculator(default_confidence=0.95)
                returns_arr = np.array(daily_returns, dtype=np.float64)
                var_result = var_calc.calculate(
                    returns=returns_arr,
                    confidence_level=0.95,
                    method="auto",
                    portfolio_value=portfolio_value,
                )
                var_95 = round(var_result.var_value, 4)
                cvar_95 = round(var_result.cvar_value, 4)
        except Exception:
            logger.exception("var_calculation_failed: could not compute VaR/CVaR")

        daily_pnl_pct = 0.0
        raw_daily = status.get("daily_loss_pct", "0")
        if isinstance(raw_daily, str) and "%" in raw_daily:
            daily_pnl_pct = float(raw_daily.rstrip("%")) / 100
        elif isinstance(raw_daily, (int, float)):
            daily_pnl_pct = float(raw_daily)

        # DrawdownMonitor.get_status() (engine/risk/drawdown.py:140-147) emits
        # "max_drawdown_observed", NOT "max_drawdown". The old
        # .get("max_drawdown", 0.0) therefore missed on every call and
        # reported 0.0 during a real breach — the dashboard's historical
        # max-drawdown was structurally incapable of being non-zero.
        #
        # A missing key is UNKNOWN, not zero. Defaulting to 0.0 here would
        # report a healthy account to an operator staring at a constitutional
        # drawdown halt, so an absent key raises and surfaces as 503.
        if "max_drawdown_observed" not in dd_info:
            raise KeyError("max_drawdown_observed missing from drawdown status")
        if "current_drawdown" not in dd_info:
            raise KeyError("current_drawdown missing from drawdown status")

        return PortfolioRiskResponse(
            var_95=var_95,
            cvar_95=cvar_95,
            max_drawdown=float(dd_info["max_drawdown_observed"]),
            current_drawdown=float(dd_info["current_drawdown"]),
            daily_pnl_pct=daily_pnl_pct,
            risk_status=risk_status,
        )
    except Exception as exc:
        # Returning PortfolioRiskResponse() here used to produce
        # risk_status="OK" with zero drawdown and zero VaR (schemas.py:323),
        # so a RiskManager crash was indistinguishable from a healthy account
        # with no drawdown. A 503 lets the existing client error handling show
        # the failure instead of fabricated zeros.
        logger.exception("portfolio_risk_unavailable")
        raise HTTPException(
            status_code=503,
            detail=f"risk metrics unavailable: {type(exc).__name__}: {exc}",
        )


@router.get("/stress-test")
async def run_stress_test(http_request: Request) -> dict[str, Any]:
    """Run portfolio stress test.

    Applies historical-like scenarios to estimate portfolio performance
    under adverse conditions. Uses the current portfolio equity and
    applies scenario-specific shocks (equity drawdown, volatility spike,
    credit spread widening, liquidity dry-up) to compute estimated losses.

    If a VaR model is available from the RiskManager, the stress test
    also uses Monte Carlo simulation to project scenario-adjusted losses.

    Args:
        http_request: HTTP request for accessing app state.

    Returns:
        Dict with stress test results per scenario.
    """
    try:
        from fastapi import HTTPException as _HTTPException

        from quant_nanggroe.services import get_risk_manager

        rm = get_risk_manager(http_request.app)
        status = rm.status()
        portfolio_value = status.get("current_equity", 100000.0)
    except Exception:
        # Fail-closed: no risk manager, no fabricated $100k portfolio.
        raise _HTTPException(
            status_code=503, detail="Risk manager unavailable — stress test refused"
        )

    # Get current portfolio positions to compute position-aware shocks
    positions: dict[str, float] = {}
    try:
        em = _get_exchange_manager(http_request)
        portfolio = await em.get_aggregated_portfolio()
        for symbol, pos in portfolio.positions.items():
            positions[symbol] = pos.market_value
    except Exception as exc:
        # A broker read that failed does not mean the book is all cash.
        # Substituting {"EQUITY": portfolio_value} invented a real-looking
        # holding that never existed, and then computed stress losses against
        # it — so a total broker outage produced a confident, plausible
        # stress report describing an account nobody has. Refuse instead.
        logger.warning("portfolio_stress_positions_failed: %s", exc)
        raise _HTTPException(
            status_code=503,
            detail=(
                "Stress test refused: positions could not be read from the "
                "broker. Assuming a cash-only portfolio would fabricate a "
                "holding that may not exist."
            ),
        )

    total_position_value = sum(positions.values()) or portfolio_value

    scenario_results: dict[str, Any] = {}

    for scenario_name, scenario in STRESS_SCENARIOS.items():
        equity_shock = scenario["equity_shock"]
        vol_shock = scenario["vol_shock"]
        credit_shock = scenario.get("credit_spread_widen", 0.0)
        liquidity_shock = scenario.get("liquidity_dry_up", 0.0)

        # Apply shock to each position proportionally
        estimated_loss = 0.0
        position_impacts: dict[str, Any] = {}

        for symbol, value in positions.items():
            # Base loss from equity shock
            position_loss = value * equity_shock

            # Additional loss from volatility (convexity effect)
            position_loss -= value * (vol_shock * 0.005)

            # Credit spread impact (for fixed-income-like positions)
            position_loss -= value * (credit_shock * 0.5)

            # Liquidity discount on the remaining value
            remaining_value = value + position_loss
            liquidity_cost = abs(remaining_value) * liquidity_shock * 0.02
            position_loss -= liquidity_cost

            estimated_loss += position_loss
            position_impacts[symbol] = {
                "pre_shock_value": round(value, 2),
                "estimated_loss": round(position_loss, 2),
                "post_shock_value": round(value + position_loss, 2),
                "loss_pct": round(position_loss / value, 4) if value > 0 else 0.0,
            }

        post_shock_value = total_position_value + estimated_loss
        loss_pct = estimated_loss / total_position_value if total_position_value > 0 else 0.0

        # Monte Carlo refinement: generate 1000 scenario-adjusted returns
        # to estimate tail risk under this scenario
        mc_losses = []
        try:
            mean_shock = equity_shock
            std_shock = abs(equity_shock) * vol_shock * 0.5
            simulated = np.random.normal(mean_shock, max(std_shock, 0.001), size=1000)
            for sim_return in simulated:
                mc_losses.append(total_position_value * sim_return)
            p95_loss = float(np.percentile(mc_losses, 5))
            p99_loss = float(np.percentile(mc_losses, 1))
        except Exception:
            p95_loss = estimated_loss
            p99_loss = estimated_loss * 1.5

        scenario_results[scenario_name] = {
            "description": scenario["description"],
            "portfolio_value_pre": round(total_position_value, 2),
            "estimated_loss": round(estimated_loss, 2),
            "loss_pct": round(loss_pct, 4),
            "portfolio_value_post": round(post_shock_value, 2),
            "p95_loss": round(p95_loss, 2),
            "p99_loss": round(p99_loss, 2),
            "position_impacts": position_impacts,
        }

    # Overall summary
    worst_scenario = max(
        scenario_results.items(),
        key=lambda x: abs(x[1]["loss_pct"]),
        default=(None, {}),
    )

    return {
        "scenarios": scenario_results,
        "summary": {
            "portfolio_value": round(total_position_value, 2),
            "worst_scenario": worst_scenario[0] if worst_scenario[0] else "N/A",
            "worst_case_loss_pct": worst_scenario[1].get("loss_pct", 0.0) if worst_scenario[1] else 0.0,
            "total_scenarios": len(scenario_results),
        },
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/equity-curve")
async def equity_curve() -> dict[str, Any]:
    """Cumulative PnL over time from the trade journal (REAL MT5 data).

    Returns time-series of cumulative profit after each closed trade.

    Rows whose exit was never observed carry `pnl IS NULL`. They are counted
    and returned as `unresolved_exits`; they are never folded into the curve
    as a flat 0.0 step, which would render "we did not observe the exit" as
    "the trade closed flat".
    """
    import sqlite3

    from quant_nanggroe.engine.journal_sync import JOURNAL_DB

    # Was a hand-rolled `parents[2]/"data"/...` -- the repo-root copy, which
    # holds 0 trades. This endpoint could therefore report a permanently flat
    # equity curve while the canonical journal held hundreds of trades.
    db = JOURNAL_DB
    if not db.exists():
        return {
            "points": [], "total_pnl": 0, "total_trades": 0,
            "unresolved_exits": None,
            "journal": str(db), "journal_missing": True,
        }

    con = sqlite3.connect(str(db))
    try:
        rows = con.execute(
            """SELECT close_time, pnl, outcome, strategy, symbol
               FROM trades
               WHERE close_time IS NOT NULL AND pnl IS NOT NULL
               ORDER BY close_time ASC, ticket ASC"""
        ).fetchall()
        unresolved = int(con.execute(
            "SELECT COUNT(*) FROM trades"
            " WHERE close_time IS NOT NULL AND pnl IS NULL"
        ).fetchone()[0])
    finally:
        con.close()

    points: list[dict] = []
    cumulative = 0.0
    for close_ts, pnl, outcome, strat, sym in rows:
        # `pnl` is non-NULL in this query, so `or 0` is not merely
        # redundant: it would also swallow a genuine 0.0 into the same code
        # path and hide a NaN. Read the float directly.
        trade_pnl = float(pnl)
        cumulative += trade_pnl
        ts = datetime.fromtimestamp(float(close_ts)).isoformat()[:16]
        points.append({
            "date": ts,
            "value": round(cumulative, 2),
            "trade_pnl": round(trade_pnl, 2),
            "strategy": strat,
            "symbol": sym,
            "outcome": outcome,
        })

    return {
        "points": points,
        "total_pnl": round(cumulative, 2),
        "total_trades": len(points),
        # Named, never implied: the count of exits excluded from the curve
        # because the broker never reported them.
        "unresolved_exits": unresolved,
        "journal": str(db),
        "journal_missing": False,
        # ponytail: baseline anchored to LIVE broker equity, not a hardcoded
        # 10000. start = current equity - journal cumulative. Falls back only
        # when the terminal is unreachable (source flag tells the truth).
        **_equity_baseline(cumulative),
    }


def _equity_baseline(cumulative: float) -> dict[str, Any]:
    """Anchor the equity curve to live MT5 equity (REAL broker truth)."""
    acct = _mt5_account()
    if acct:
        equity = float(acct["equity"])
        return {
            "start_equity": round(equity - cumulative, 2),
            "current_equity": round(equity, 2),
            "broker": acct,
            "source": "mt5",
        }
    return {
        "start_equity": None,
        "current_equity": None,
        "broker": {"connected": False},
        "source": "mt5-unreachable",
    }
