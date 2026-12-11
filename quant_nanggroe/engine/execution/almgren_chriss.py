"""
Almgren-Chriss Optimal Execution Model
Implements the classic Almgren-Chriss framework for optimal trade execution
with linear market impact and temporary + permanent impact costs.

Reference: Almgren & Chriss (2001), "Optimal Execution of Portfolio Transactions"
Journal of Risk, 3(2), 5-39.

Extended with:
- Adaptive execution schedules (VWAP, TWAP, Implementation Shortfall)
- Volume profile integration
- Real-time market data updates
- Multi-asset execution
- Spread-aware position sizing (Phase 5)
- Tick-accurate SL/TP computation (Phase 5)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

__all__ = [
    "ExecutionParams",
    "TradeSchedule",
    "ExecutionResult",
    "AlmgrenChriss",
    "ExecutionSimulator",
    "FundamentalSizer",
    "ISResult",
    "TWAPStrategy",
    "VWAPStrategy",
    "AdaptiveStrategy",
    "DEFAULT_SPREAD_THRESHOLD",
    "spread_aware_size",
    "compute_sl_tp",
    "optimal_execution_schedule",
]

# =========================================================================
# Core dataclasses
# =========================================================================

@dataclass
class ExecutionParams:
    """Almgren-Chriss model parameters"""
    total_shares: float          # Total shares to execute
    shares_per_period: float     # Natural trading volume per period
    volatility: float            # Annualized volatility
    spread: float                # Bid-ask spread (as fraction)
    alpha: float                 # Drift (expected return)
    eta: float                   # Temporary impact coefficient (default: 2.5e-7)
    lambda_: float               # Risk aversion coefficient
    gamma: float                 # Permanent impact coefficient
    sigma: float                 # Daily volatility
    T: int                       # Number of trading periods
    start_price: float           # Current price

    @classmethod
    def from_market_data(cls, shares: float, avg_daily_volume: float,
                          price: float, volatility: float = 0.2,
                          spread: float = 0.001, risk_aversion: float = 1e-6,
                          days: int = 5, periods_per_day: int = 13,
                          symbol_profile=None) -> 'ExecutionParams':
        """Create params from market data.

        When ``symbol_profile`` (a :class:`SymbolProfile`) is supplied and
        carries a live ``spread_pct``, that value overrides the ``spread``
        argument so execution cost reflects the broker's real-time quoted
        spread.  Fail-closed: a profile without a usable spread leaves the
        supplied ``spread`` (or ``0.001`` default) untouched.
        """
        total_periods = days * periods_per_day
        period_vol = volatility / np.sqrt(252 * periods_per_day)

        # Impact coefficients (simplified)
        eta = 2.5e-7 * (shares / avg_daily_volume) ** 0.5
        gamma = 1e-7

        # Live spread override from SymbolProfile (Phase 5).
        live_spread = AlmgrenChriss.estimate_spread(symbol_profile) if symbol_profile is not None else None
        if live_spread is not None and live_spread > 0.0:
            spread = live_spread

        return cls(
            total_shares=shares,
            shares_per_period=avg_daily_volume / periods_per_day,
            volatility=period_vol,
            spread=spread,
            alpha=0.0,
            eta=eta,
            lambda_=risk_aversion,
            gamma=gamma,
            sigma=period_vol,
            T=total_periods,
            start_price=price,
        )


@dataclass
class TradeSchedule:
    """An execution schedule"""
    periods: List[int]            # Time periods (0 to T)
    holdings: np.ndarray          # Shares remaining at each period
    trade_sizes: np.ndarray       # Shares traded at each period
    prices: np.ndarray            # Expected execution prices
    costs: np.ndarray             # Execution costs
    total_cost: float             # Total implementation shortfall

    @property
    def avg_price(self) -> float:
        """Volume-weighted average execution price"""
        total_traded = np.sum(self.trade_sizes)
        if total_traded == 0:
            return 0.0
        return float(np.sum(self.trade_sizes * self.prices) / total_traded)

    @property
    def implementation_shortfall(self) -> float:
        """Implementation shortfall vs arrival price"""
        return float(self.total_cost)


@dataclass
class ExecutionResult:
    schedule: TradeSchedule
    params: ExecutionParams
    strategy: str
    total_cost: float
    avg_price: float
    market_impact: float           # Total market impact cost
    timing_risk: float             # Timing/price risk cost
    slippage: float                # Realized slippage
    metrics: Dict[str, float] = field(default_factory=dict)


# =========================================================================
# Phase-5 strategy wrappers (thin aliases for backward compatibility)
# =========================================================================

class TWAPStrategy:
    """Strategy handle naming TWAP execution."""

    name = "TWAP"

    def __init__(self, model: Optional['AlmgrenChriss'] = None) -> None:
        self._model = model or AlmgrenChriss()

    def execute(self, params: ExecutionParams) -> ExecutionResult:
        return self._model.twap(params)


class VWAPStrategy:
    """Strategy handle naming VWAP execution."""

    name = "VWAP"

    def __init__(self, model: Optional['AlmgrenChriss'] = None) -> None:
        self._model = model or AlmgrenChriss()

    def execute(self, params: ExecutionParams,
                volume_profile: Optional[np.ndarray] = None) -> ExecutionResult:
        return self._model.vwap(params, volume_profile)


class AdaptiveStrategy:
    """Strategy handle naming adaptive IS execution."""

    name = "Adaptive"

    def __init__(self, model: Optional['AlmgrenChriss'] = None) -> None:
        self._model = model or AlmgrenChriss()

    def execute(self, params: ExecutionParams,
                price_updates: Optional[np.ndarray] = None,
                volume_updates: Optional[np.ndarray] = None) -> ExecutionResult:
        return self._model.adaptive(params, price_updates, volume_updates)


@dataclass
class ISResult:
    """Result of an Implementation-Shortfall run, packaged for downstream use."""
    schedule: TradeSchedule
    params: ExecutionParams
    result: ExecutionResult

    @property
    def total_cost(self) -> float:
        return self.result.total_cost

    @property
    def avg_price(self) -> float:
        return self.result.avg_price

    @property
    def market_impact(self) -> float:
        return self.result.market_impact


# =========================================================================
# Phase-5: spread-aware position sizing and SL/TP computation
# =========================================================================

# Spread cost threshold above which we reduce position size, expressed as a
# fraction of the entry price.  When the live spread exceeds this the order
# is scaled down linearly; at 2x the threshold the size falls to zero.
# This is a defensive default — operators can override via config.
DEFAULT_SPREAD_THRESHOLD = 0.0005  # 0.05 % of price (5 pips on a 5-decimal pair)


def spread_aware_size(
    position_size_units: float,
    spread_points: float | None,
    point_value: float | None,
) -> float:
    """Reduce order size when the spread cost exceeds a defensive threshold.

    Parameters
    ----------
    position_size_units:
        Nominal order size (in contract units) before any spread adjustment.
    spread_points:
        Current bid-ask spread expressed in **points** (i.e. raw tick-quanta
        of the instrument's ``point``).  ``None`` means *unknown*.
    point_value:
        Monetary value of one point (in quote currency).  ``None`` means
        *unknown*.

    Returns
    -------
    float
        The shrink-adjusted order size.  When ``spread_points`` or
        ``point_value`` is ``None`` the function is fail-closed and returns
        ``0.0`` — we refuse to guess a size when the transaction cost is
        unmeasurable.

    Notes
    -----
    * ``spread_cost_usd = spread_points * point_value``
    * The size scales linearly from the nominal down to zero as
      ``spread_cost_usd`` goes from ``threshold`` to ``2 * threshold``.
    * A ``position_size_units <= 0`` returns ``0.0`` immediately.
    """
    if position_size_units <= 0:
        return 0.0

    # Fail-closed: never guess with missing data.
    if spread_points is None or point_value is None:
        logger.warning(
            "spread_aware_size: spread_points or point_value is None — "
            "refusing to size without spread data (fail-closed)"
        )
        return 0.0

    spread_cost_usd = spread_points * point_value
    threshold = DEFAULT_SPREAD_THRESHOLD

    if spread_cost_usd <= threshold:
        # Spread is acceptable — return full size.
        return float(position_size_units)

    # Linear taper from threshold -> 2*threshold, then zero.
    if spread_cost_usd >= 2 * threshold:
        logger.warning(
            "spread_aware_size: spread cost %.6f >= 2x threshold %.6f — "
            "returning 0.0 (too expensive to trade)",
            spread_cost_usd, 2 * threshold,
        )
        return 0.0

    scale = (2 * threshold - spread_cost_usd) / threshold
    adjusted = position_size_units * scale
    logger.info(
        "spread_aware_size: spread cost %.6f -> scale %.3f -> size %.4f",
        spread_cost_usd, scale, adjusted,
    )
    return float(adjusted)


def compute_sl_tp(
    entry_price: float,
    atr_or_vol: float | None,
    risk_fraction: float,
    digits: int,
    point: float,
) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
    """Compute tick-accurate SL and TP prices from entry + volatility.

    Parameters
    ----------
    entry_price:
        The intended fill price (or current market price if unfilled).
    atr_or_vol:
        Volatility estimate — typically the ATR in **price units** for this
        symbol.  ``None`` means *unknown*.
    risk_fraction:
        Fraction of the volatility to use as the stop distance (e.g. ``2.0``
        means 2 x ATR).  Must be positive.
    digits:
        Number of decimal places the symbol quotes to.
    point:
        The minimum price movement (1 pip = ``point`` x 10 on 5-digit,
        ``point`` on 3-digit, etc.).

    Returns
    -------
    tuple of (sl_price, tp_price, sl_points, tp_points)
    All four are ``None`` when ``atr_or_vol`` is ``None`` or ``atr_or_vol`` is
    zero/negative — fail-closed.  When computable, prices are clamped to
    ``digits`` precision and the *_points* values are expressed in whole ticks.
    """
    if atr_or_vol is None or atr_or_vol <= 0 or risk_fraction <= 0:
        logger.warning(
            "compute_sl_tp: atr_or_vol=%r risk_fraction=%r — cannot compute "
            "SL/TP (fail-closed)",
            atr_or_vol, risk_fraction,
        )
        return (None, None, None, None)

    stop_distance = atr_or_vol * risk_fraction
    if stop_distance <= 0:
        return (None, None, None, None)

    # TP = 1:1 reward-to-risk (conservative default; caller can scale).
    sl_price = entry_price - stop_distance
    tp_price = entry_price + stop_distance

    # Clamp to digits precision.
    sl_price = round(sl_price, digits)
    tp_price = round(tp_price, digits)

    # Express distances in whole points (tick-quanta).
    sl_points = round(stop_distance / point) if point > 0 else None
    tp_points = sl_points

    logger.info(
        "compute_sl_tp: entry=%.5f atr=%.5f -> SL=%.5f TP=%.5f (%s points)",
        entry_price, atr_or_vol, sl_price, tp_price, sl_points,
    )
    return (sl_price, tp_price, sl_points, tp_points)


# =========================================================================
# FundamentalSizer — macro-aware gate over raw size
# =========================================================================

class FundamentalSizer:
    """Apply a fundamental regime filter on top of a raw size estimate.

    The sizer consults the economic indicator registry for the pair's
    currency regions and returns a ``(size, reason)`` tuple.  When the macro
    state is unknown the sizer is fail-closed: it returns ``0.0`` so that no
    order is emitted on the basis of an unmeasured regime.
    """

    #: Per-currency-region set of indicator names to consult.
    #: Maps a currency prefix (e.g. ``USD``) to the list of FRED indicator
    #: friendly-names that are most relevant for that region.
    REGIONAL_INDICATORS: Dict[str, str] = {
        "USD": "US Fed Funds Rate",
        "EUR": "Global Risk Sentiment",
        "GBP": "US Unemployment Rate",
        "JPY": "US Fed Funds Rate",
        "AUD": "Global Risk Sentiment",
        "CAD": "Global Risk Sentiment",
        "CHF": "Global Risk Sentiment",
        "NZD": "Global Risk Sentiment",
    }

    DEFAULT_THRESHOLD = 5.0  # basis points of adverse regime shift

    def __init__(self, adapter: Any | None = None) -> None:
        self._adapter = adapter or self._default_adapter()
        self._cache: Dict[str, float] = {}

    @staticmethod
    def _default_adapter() -> Any:
        """Lazily construct a FundamentalAdapter for fail-closed gating."""
        from quant_nanggroe.data.providers.fundamental_adapter import (
            FundamentalDataAdapter,
        )
        return FundamentalDataAdapter()

    def gate_size(
        self,
        raw_size: float,
        currency: str,
        threshold_bps: float = DEFAULT_THRESHOLD,
    ) -> Tuple[float, str]:
        """Return ``(size, reason)`` — may reduce or zero the raw size."""
        if raw_size <= 0:
            return 0.0, "non-positive size"

        indicator = self.REGIONAL_INDICATORS.get(currency)
        if indicator is None:
            return 0.0, f"no indicator mapping for currency {currency!r} (fail-closed)"

        snap = self._adapter.get_macro_series(indicator)
        if snap is None:
            return 0.0, f"fundamental adapter returned None for {indicator!r} (fail-closed)"

        from quant_nanggroe.data.providers.fundamental_adapter import MISSING
        if snap.state != "LIVE" or snap.value is MISSING or snap.value is None:
            return 0.0, f"fundamental state={snap.state} for {indicator!r} (fail-closed)"

        # Cache the latest value for regime comparison on subsequent calls.
        cached = self._cache.get(indicator)
        if cached is not None and abs(snap.value - cached) > threshold_bps:
            logger.warning(
                "FundamentalSizer: %s shifted %.2f bps since last call — "
                "zeroing size",
                indicator, abs(snap.value - cached),
            )
            self._cache[indicator] = snap.value
            return 0.0, (
                f"fundamental regime shift detected for {indicator!r} "
                f"(delta={abs(snap.value - cached):.2f} bps)"
            )

        self._cache[indicator] = snap.value
        return float(raw_size), f"fundamental OK ({indicator!r} value={snap.value})"

    def size(
        self,
        symbol: str,
        nominal_size: float,
        snapshot,
    ) -> float:
        """Scale ``nominal_size`` by fundamental state (Phase-5 contract).

        * ``snapshot.state == "UNKNOWN"`` -> returns ``0.0`` (deny).
        * ``snapshot.state == "LIVE"``   -> returns a ``(size, reason)``
          via :meth:`gate_size` using the snapshot's base currency.

        When ``snapshot`` is ``None`` the call is fail-closed and returns
        ``0.0`` — an unevaluated regime must not size a position.
        """
        if snapshot is None:
            return 0.0
        if nominal_size <= 0:
            return 0.0
        state = getattr(snapshot, "state", "UNKNOWN")
        if state != "LIVE":
            return 0.0
        # Derive the ISO base currency from the pair symbol (e.g. "EURUSD" -> "EUR").
        base = symbol[:3].upper() if len(symbol) >= 3 else "USD"
        scaled, _reason = self.gate_size(nominal_size, base)
        return float(scaled)


class AlmgrenChriss:
    """
    Full Almgren-Chriss optimal execution implementation.

    Strategies:
    - TWAP: Time-Weighted Average Price (uniform execution)
    - VWAP: Volume-Weighted Average Price (volume profile)
    - IS: Implementation Shortfall (Almgren-Chriss optimal)
    - Adaptive: Real-time adaptive schedule
    """

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}

    @staticmethod
    def estimate_spread(symbol_profile) -> float:
        """One-way spread as a fraction of price from a :class:`SymbolProfile`.

        Reads ``spread_pct`` when available; otherwise derives it from
        ``spread`` (points) * ``point`` / mid-price.  Fail-closed: returns
        ``0.0`` for a ``None`` profile or one without a usable spread.
        """
        if symbol_profile is None:
            return 0.0
        sp = getattr(symbol_profile, "spread_pct", None)
        if sp is not None and isinstance(sp, float) and sp > 0.0:
            return float(sp)
        spread_pts = getattr(symbol_profile, "spread", None)
        point = getattr(symbol_profile, "point", None)
        tick = getattr(symbol_profile, "tick", None)
        if tick is None:
            tick = getattr(symbol_profile, "_raw_tick", None)
        if (
            spread_pts is not None
            and point is not None
            and point > 0
            and tick is not None
            and len(tick) >= 2
        ):
            bid, ask = tick[0], tick[1]
            if bid is not None and ask is not None and ask > bid > 0:
                mid = (bid + ask) / 2.0
                return float(spread_pts * point / mid)
        return 0.0

    @staticmethod
    def spread_aware_size(
        position_size_units: float,
        spread_points: Optional[float],
        point_value: Optional[float],
        threshold: float = DEFAULT_SPREAD_THRESHOLD,
    ) -> float:
        """Reduce order size when the spread cost exceeds a defensive threshold.

        Wraps the module-level :func:`spread_aware_size` so callers can use
        ``AlmgrenChriss.spread_aware_size(...)`` directly.  Fail-closed:
        when ``spread_points`` or ``point_value`` is ``None`` returns ``0.0``.
        """
        return spread_aware_size(
            position_size_units=position_size_units,
            spread_points=spread_points,
            point_value=point_value,
        )

    @staticmethod
    def compute_sl_tp(
        entry_price: float,
        atr_or_vol: Optional[float],
        risk_fraction: float,
        digits: int,
        point: float,
    ) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
        """Tick-accurate SL/TP from entry + volatility (delegates to module fn).

        See :func:`compute_sl_tp` for the full contract.  Fail-closed:
        ``None`` ATR yields all-``None`` outputs.
        """
        return compute_sl_tp(
            entry_price=entry_price,
            atr_or_vol=atr_or_vol,
            risk_fraction=risk_fraction,
            digits=digits,
            point=point,
        )

    def twap(self, params: ExecutionParams) -> ExecutionResult:
        """TWAP: Uniform execution across all periods"""
        trade_size = params.total_shares / params.T
        holdings = params.total_shares - np.cumsum(np.full(params.T, trade_size))
        holdings = np.insert(holdings, 0, params.total_shares)[:-1]

        return self._compute_schedule(
            params=params,
            trade_sizes=np.full(params.T, trade_size),
            holdings=holdings,
            strategy="TWAP",
        )

    def vwap(self, params: ExecutionParams,
              volume_profile: Optional[np.ndarray] = None) -> ExecutionResult:
        """VWAP: Execution proportional to expected volume"""
        if volume_profile is None:
            volume_profile = np.ones(params.T) / params.T
        else:
            volume_profile = np.asarray(volume_profile, dtype=float)
            volume_profile = volume_profile / np.sum(volume_profile)

        trade_sizes = params.total_shares * volume_profile
        holdings = params.total_shares - np.cumsum(trade_sizes)
        holdings = np.insert(holdings, 0, params.total_shares)[:params.T]

        return self._compute_schedule(
            params=params,
            trade_sizes=trade_sizes,
            holdings=holdings,
            strategy="VWAP",
        )

    def implementation_shortfall(self, params: ExecutionParams) -> ExecutionResult:
        """Almgren-Chriss optimal Implementation Shortfall execution"""
        T, X = params.T, params.total_shares
        eta, lam, sigma, gamma = params.eta, params.lambda_, params.sigma, params.gamma
        spread = params.spread

        # Optimal trajectory
        kappa = np.sqrt(lam * sigma ** 2 / eta)

        if kappa * T < 1e-10:
            # Zero risk aversion -> TWAP
            return self.twap(params)

        # Almgren-Chriss optimal holdings trajectory
        t = np.arange(T + 1)
        numerator = np.sinh(kappa * (T - t))
        denominator = np.sinh(kappa * T)
        holdings = X * numerator / denominator

        trade_sizes = -np.diff(holdings)
        holdings = holdings[:-1]

        return self._compute_schedule(
            params=params,
            trade_sizes=trade_sizes,
            holdings=holdings,
            strategy="IS",
        )

    def adaptive(self, params: ExecutionParams,
                  price_updates: Optional[np.ndarray] = None,
                  volume_updates: Optional[np.ndarray] = None) -> ExecutionResult:
        """Adaptive execution schedule that re-optimizes"""
        if price_updates is not None:
            # Adjust schedule based on observed prices
            # Simplified: recompute IS with remaining shares
            remaining_shares = params.total_shares
            remaining_periods = params.T
            total_shares_executed = 0
            trade_sizes = np.zeros(params.T)

            for i in range(params.T):
                if remaining_periods <= 1:
                    trade_sizes[i] = remaining_shares
                else:
                    # Re-optimize for remaining
                    adj_params = ExecutionParams(
                        total_shares=remaining_shares,
                        shares_per_period=params.shares_per_period,
                        volatility=params.volatility,
                        spread=params.spread,
                        alpha=params.alpha,
                        eta=params.eta,
                        lambda_=params.lambda_,
                        gamma=params.gamma,
                        sigma=params.sigma,
                        T=remaining_periods,
                        start_price=price_updates[i] if i < len(price_updates) else params.start_price,
                    )
                    kappa = np.sqrt(params.lambda_ * params.sigma ** 2 / params.eta)
                    t = 1
                    trade_size = adj_params.total_shares * (
                        1 - np.sinh(kappa * (remaining_periods - 1)) / np.sinh(kappa * remaining_periods)
                    )
                    trade_sizes[i] = max(0, trade_size)

                total_shares_executed += trade_sizes[i]
                remaining_shares -= trade_sizes[i]
                remaining_periods -= 1

            holdings = params.total_shares - np.cumsum(trade_sizes)
            holdings = np.insert(holdings, 0, params.total_shares)[:params.T]

            return self._compute_schedule(
                params=params,
                trade_sizes=trade_sizes,
                holdings=holdings,
                strategy="Adaptive",
            )

        return self.implementation_shortfall(params)

    def _compute_schedule(self, params: ExecutionParams,
                           trade_sizes: np.ndarray,
                           holdings: np.ndarray,
                           strategy: str) -> ExecutionResult:
        """Compute execution costs for a given trade schedule"""
        T = len(trade_sizes)
        S0 = params.start_price
        sigma = params.sigma
        eta = params.eta
        gamma = params.gamma
        alpha = params.alpha

        prices = np.zeros(T)
        costs = np.zeros(T)

        for i in range(T):
            # Permanent impact from all trades so far
            perm_impact = gamma * (params.total_shares - holdings[i] if i < len(holdings) else 0)

            # Temporary impact from current trade
            trade_rate = trade_sizes[i] / params.shares_per_period
            temp_impact = eta * trade_sizes[i] * trade_rate

            # Expected price with drift and impact
            drift = alpha * i * S0
            prices[i] = S0 + drift + perm_impact - temp_impact

            # Cost = shares * (price impact + spread)
            costs[i] = trade_sizes[i] * (temp_impact + params.spread * S0)

        total_cost = float(np.sum(costs))

        # Market impact cost (permanent + temporary)
        market_impact = float(np.sum(trade_sizes * (eta * trade_sizes / params.shares_per_period + gamma * holdings)))

        # Timing risk (volatility cost)
        timing_risk = float(alpha * S0 * np.sum(trade_sizes * np.arange(T)))

        # Slippage
        slippage = float(np.sum(trade_sizes) * S0 - np.sum(trade_sizes * prices))

        schedule = TradeSchedule(
            periods=list(range(T)),
            holdings=holdings,
            trade_sizes=trade_sizes,
            prices=prices,
            costs=costs,
            total_cost=total_cost,
        )

        return ExecutionResult(
            schedule=schedule,
            params=params,
            strategy=strategy,
            total_cost=total_cost,
            avg_price=schedule.avg_price,
            market_impact=market_impact,
            timing_risk=timing_risk,
            slippage=slippage,
            metrics={
                "total_shares": params.total_shares,
                "avg_price": schedule.avg_price,
                "total_cost": total_cost,
                "cost_per_share": total_cost / max(params.total_shares, 1),
                "bps_cost": total_cost / (params.total_shares * S0) * 10000,
                "market_impact_bps": market_impact / (params.total_shares * S0) * 10000,
                "timing_risk_bps": timing_risk / (params.total_shares * S0) * 10000,
            },
        )

    def compare_strategies(self, params: ExecutionParams,
                            volume_profile: Optional[np.ndarray] = None) -> Dict[str, ExecutionResult]:
        """Compare all execution strategies"""
        return {
            "TWAP": self.twap(params),
            "VWAP": self.vwap(params, volume_profile),
            "IS": self.implementation_shortfall(params),
        }


class ExecutionSimulator:
    """
    Simulates execution of trade schedules with random price paths.
    Used to test robustness of execution strategies.
    """

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.rng = np.random.default_rng(self.config.get("seed", 42))

    def simulate(self, schedule: TradeSchedule, params: ExecutionParams,
                   n_simulations: int = 1000) -> Dict[str, Any]:
        """Simulate execution with random price paths"""
        S0 = params.start_price
        sigma = params.sigma

        final_costs = []
        final_prices = []

        for _ in range(n_simulations):
            price_path = S0 * np.exp(np.cumsum(self.rng.normal(0, sigma, len(schedule.trade_sizes))))

            sim_cost = np.sum(schedule.trade_sizes * (price_path - S0))
            final_costs.append(sim_cost)
            final_prices.append(price_path[-1])

        final_costs = np.array(final_costs)

        return {
            "expected_cost": float(np.mean(final_costs)),
            "cost_std": float(np.std(final_costs)),
            "var_95": float(np.percentile(final_costs, 5)),
            "var_99": float(np.percentile(final_costs, 1)),
            "max_cost": float(np.max(final_costs)),
            "min_cost": float(np.min(final_costs)),
            "expected_final_price": float(np.mean(final_prices)),
        }


# Convenience function
def optimal_execution_schedule(shares: float, price: float,
                                 avg_daily_volume: float, days: int = 5,
                                 risk_aversion: float = 1e-6,
                                 strategy: str = "IS") -> TradeSchedule:
    """One-liner to get optimal execution schedule"""
    params = ExecutionParams.from_market_data(
        shares=shares, avg_daily_volume=avg_daily_volume,
        price=price, days=days, risk_aversion=risk_aversion,
    )
    model = AlmgrenChriss()

    strategies = {
        "TWAP": model.twap,
        "VWAP": model.vwap,
        "IS": model.implementation_shortfall,
        "Adaptive": model.adaptive,
    }

    executor = strategies.get(strategy, model.implementation_shortfall)
    result = executor(params)
    return result.schedule
