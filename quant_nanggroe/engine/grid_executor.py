"""Grid Executor — 0.05σ eigenvector grid execution (Klip 00:15-00:23).

Real-trade-ready: consumes manifold points + euclidean mispricing,
executes grid levels around P0 with fail-closed risk integration.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from quant_nanggroe.engine.euclidean_mispricing import MispricingSignal, build_p0, check_mispricing
from quant_nanggroe.engine.vector_manifold import Point, build_manifold

logger = logging.getLogger(__name__)

SIGMA = 0.05  # 5% box
GRID_LEVELS = 3  # P0 ± 1σ, ±2σ, ±3σ


@dataclass
class GridLevel:
    """Single grid level around P0."""
    label: str
    level: int  # -3, -2, -1, 0, +1, +2, +3
    price: float
    distance: float  # in σ units
    is_trigger: bool
    signal: MispricingSignal


@dataclass
class GridExecutionPlan:
    """Complete grid execution plan for a symbol."""
    symbol: str
    p0: np.ndarray
    p_current: np.ndarray
    base_price: float
    levels: List[GridLevel] = field(default_factory=list)
    active_level: Optional[int] = None
    mispricing: Optional[MispricingSignal] = None


def build_grid_from_mispricing(
    mispricing: MispricingSignal,
    base_price: float,
    sigma: float = SIGMA,
    grid_levels: int = GRID_LEVELS,
) -> GridExecutionPlan:
    """Build grid execution plan from mispricing signal.

    Grid levels: P0 ± n*σ where n = 1, 2, 3
    Price mapping: assumes log-scale coordinates, maps distance to price ratio.
    """
    if mispricing.p0 is None or mispricing.p_current is None:
        logger.warning("GridExecutor: missing P0 or P_current for %s", mispricing.label)
        return GridExecutionPlan(
            symbol=mispricing.label,
            p0=np.zeros(3),
            p_current=np.zeros(3),
            base_price=base_price,
        )

    # Project 3D distance onto price dimension (x-axis = log price)
    distance_sigma = mispricing.d / (sigma * np.sqrt(3))  # normalize by 3D sigma
    direction = 1.0 if mispricing.p_current[0] > mispricing.p0[0] else -1.0

    levels: List[GridLevel] = []

    # Center level (P0)
    center_signal = check_mispricing(mispricing.p0, mispricing.p0, sigma)
    center_signal.label = mispricing.label
    levels.append(GridLevel(
        label=mispricing.label,
        level=0,
        price=base_price,
        distance=0.0,
        is_trigger=False,
        signal=center_signal,
    ))

    # Build ± levels
    for n in range(1, grid_levels + 1):
        for sign in [1, -1]:
            level_n = sign * n
            # Price at this grid level
            price_ratio = np.exp(sign * n * sigma)
            level_price = base_price * price_ratio

            # Construct synthetic P at this level
            p_level = mispricing.p0.copy()
            p_level[0] = mispricing.p0[0] + sign * n * sigma  # shift log price

            sig = check_mispricing(p_level, mispricing.p0, sigma)
            sig.label = mispricing.label

            levels.append(GridLevel(
                label=mispricing.label,
                level=level_n,
                price=level_price,
                distance=float(level_n),
                is_trigger=sig.is_trigger,
                signal=sig,
            ))

    # Find active level (closest to current price with trigger)
    active = None
    for level in sorted(levels, key=lambda x: abs(x.level)):
        if level.is_trigger and level.level != 0:
            active = level.level
            break

    return GridExecutionPlan(
        symbol=mispricing.label,
        p0=mispricing.p0,
        p_current=mispricing.p_current,
        base_price=base_price,
        levels=levels,
        active_level=active,
        mispricing=mispricing,
    )


def build_grid_from_rates(
    rates: Dict[str, float],
    symbol: str,
    sigma: float = SIGMA,
) -> Optional[GridExecutionPlan]:
    """Build grid execution plan directly from live rates.

    1. Build manifold from rates
    2. Get point for symbol
    3. Build P0 as rolling mean (needs history - use current as P0 for now)
    4. Check mispricing
    5. Build grid
    """
    if symbol not in rates or rates[symbol] <= 0:
        return None

    manifold = build_manifold(rates)
    if symbol not in manifold:
        return None

    point = manifold[symbol]
    p_current = point.to_array()
    base_price = rates[symbol]

    # Use current as P0 (warming up) — in production, P0 comes from history
    p0 = p_current.copy()

    mispricing = check_mispricing(p_current, p0, sigma)
    mispricing.label = symbol

    return build_grid_from_mispricing(mispricing, base_price, sigma)


def scan_all_grids(
    manifold: Dict[str, Point],
    rates: Dict[str, float],
    p0_history: Dict[str, List[np.ndarray]],
    sigma: float = SIGMA,
) -> Dict[str, GridExecutionPlan]:
    """Scan all symbols and build grid execution plans.

    Args:
        manifold: Current manifold points
        rates: Live rates
        p0_history: History of manifold arrays for P0 calculation
        sigma: Grid sigma

    Returns:
        Dict of symbol -> GridExecutionPlan
    """
    p0_map = build_p0(p0_history)
    plans: Dict[str, GridExecutionPlan] = {}

    for label, point in manifold.items():
        if label not in rates:
            continue

        p_current = point.to_array()
        p0 = p0_map.get(label, p_current)
        base_price = rates[label]

        mispricing = check_mispricing(p_current, p0, sigma)
        mispricing.label = label

        plan = build_grid_from_mispricing(mispricing, base_price, sigma)
        plans[label] = plan

        if plan.active_level is not None:
            logger.info(
                "Grid %s: active level %d (price=%.5f, d=%.4f, trigger=%s)",
                label, plan.active_level, plan.levels[plan.active_level + GRID_LEVELS].price,
                mispricing.d, plan.active_level is not None
            )

    return plans


class GridExecutor:
    """Grid execution engine — integrates with risk manager for order placement."""

    def __init__(self, sigma: float = SIGMA, grid_levels: int = GRID_LEVELS):
        self.sigma = sigma
        self.grid_levels = grid_levels
        self._history: Dict[str, List[np.ndarray]] = {}

    def update_history(self, manifold: Dict[str, Point], max_history: int = 100) -> None:
        """Update rolling history for P0 calculation."""
        for label, point in manifold.items():
            arr = point.to_array()
            if label not in self._history:
                self._history[label] = []
            self._history[label].append(arr)
            if len(self._history[label]) > max_history:
                self._history[label].pop(0)

    def get_execution_plans(self, rates: Dict[str, float]) -> Dict[str, GridExecutionPlan]:
        """Get current grid execution plans for all symbols."""
        manifold = build_manifold(rates)
        self.update_history(manifold)
        return scan_all_grids(manifold, rates, self._history, self.sigma)

    def get_active_signals(self, plans: Dict[str, GridExecutionPlan]) -> List[Tuple[str, GridLevel]]:
        """Extract actionable grid signals (triggered levels)."""
        signals: List[Tuple[str, GridLevel]] = []
        for symbol, plan in plans.items():
            if plan.active_level is not None:
                active_level = next(l for l in plan.levels if l.level == plan.active_level)
                signals.append((symbol, active_level))
        return signals


def integrate_with_risk(
    plan: GridExecutionPlan,
    risk_config: Dict,
    current_equity: float,
) -> Optional[Dict]:
    """Integrate grid plan with risk config to produce execution order.

    Returns order dict if grid triggers and risk allows, else None.
    """
    if plan.active_level is None:
        return None

    active = next(l for l in plan.levels if l.level == plan.active_level)
    if not active.is_trigger:
        return None

    # Risk checks
    max_risk = risk_config.get("maxRiskPerTrade", 0.005)
    max_position = risk_config.get("maxPositionSize", 0.10)

    # Position size from Kelly / fixed risk
    risk_amount = current_equity * max_risk
    # Simplified: 1 lot per 100k equity at 0.5% risk
    position_size = risk_amount / (plan.base_price * 100000)  # approximate

    # Cap at max position
    max_notional = current_equity * max_position
    notional = position_size * plan.base_price * 100000
    if notional > max_notional:
        position_size = max_notional / (plan.base_price * 100000)

    if position_size <= 0:
        return None

    # Direction from grid level
    direction = "buy" if plan.active_level > 0 else "sell"

    return {
        "symbol": plan.symbol,
        "direction": direction,
        "volume": round(position_size, 2),
        "price": active.price,
        "grid_level": plan.active_level,
        "sigma_distance": abs(plan.active_level) * plan.sigma,
        "strategy": "grid_executor",
    }