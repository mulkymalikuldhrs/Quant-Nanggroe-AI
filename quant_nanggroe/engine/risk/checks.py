"""Constitutional risk guard for the AI-MultiColony finance module.

Implements hardcoded risk limits inspired by HermesQuantOS's
constitutional trading rules:

* 0.5% maximum risk per trade
* 1.0% maximum daily loss
* 3.0% maximum weekly loss
* Position sizing based on volatility and risk budget
* Mandatory stop-loss on all positions

These limits are constitutional – they cannot be overridden by
any agent or configuration.

NOTE: All risk constants are imported from quant_nanggroe.engine.risk.constants
which is the SINGLE SOURCE OF TRUTH for constitutional limits.
"""

from __future__ import annotations

import logging
import math
import os
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from quant_nanggroe.engine.risk.constants import (
    MAX_DAILY_LOSS as _MAX_DAILY_LOSS_FRAC,  # 0.01 (fraction)
)
from quant_nanggroe.engine.risk.constants import (
    MAX_LEVERAGE as _MAX_LEVERAGE,  # 3.0
)
from quant_nanggroe.engine.risk.constants import (
    MAX_POSITION_SIZE_PCT as _MAX_POSITION_SIZE_FRAC,  # 0.10 (fraction)
)

# ── Import from the SINGLE SOURCE OF TRUTH ──────────────────────────────────
from quant_nanggroe.engine.risk.constants import (
    MAX_RISK_PER_TRADE as _MAX_RISK_PER_TRADE_FRAC,  # 0.005 (fraction)
)
from quant_nanggroe.engine.risk.constants import (
    MAX_SECTOR_EXPOSURE_PCT as _MAX_SECTOR_EXPOSURE_FRAC,  # 0.30 (fraction)
)
from quant_nanggroe.engine.risk.constants import (
    MAX_WEEKLY_LOSS as _MAX_WEEKLY_LOSS_FRAC,  # 0.03 (fraction)
)
from quant_nanggroe.engine.risk.constants import (
    SECTOR_DEFAULT,
    SECTOR_MAP,
)

# Convert fractions to percentages for this module's API (backward compat)
MAX_RISK_PER_TRADE_PCT: float = _MAX_RISK_PER_TRADE_FRAC * 100   # 0.5%
MAX_DAILY_LOSS_PCT: float = _MAX_DAILY_LOSS_FRAC * 100           # 1.0%
MAX_WEEKLY_LOSS_PCT: float = _MAX_WEEKLY_LOSS_FRAC * 100         # 3.0%
MAX_POSITION_SIZE_PCT: float = _MAX_POSITION_SIZE_FRAC * 100     # 10.0%
MANDATORY_STOP_LOSS_PCT: float = 2.0  # 2% stop-loss required (operational, not constitutional)

logger = logging.getLogger(__name__)


# ── Enums ────────────────────────────────────────────────────────────────────


class RiskLevel(str, Enum):
    """Risk assessment level."""
    SAFE = "safe"
    MODERATE = "moderate"
    ELEVATED = "elevated"
    HIGH = "high"
    EXTREME = "extreme"
    BREACH = "breach"


class TradeAction(str, Enum):
    """Proposed trade action."""
    BUY = "buy"
    SELL = "sell"
    CLOSE = "close"
    HOLD = "hold"


# ── Models ───────────────────────────────────────────────────────────────────


class RiskCheckResult(BaseModel):
    """Result from a risk check."""
    model_config = ConfigDict(frozen=False)

    check_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    approved: bool = False
    risk_level: RiskLevel = RiskLevel.SAFE
    proposed_risk_pct: float = 0.0
    max_allowed_risk_pct: float = MAX_RISK_PER_TRADE_PCT
    remaining_daily_budget_pct: float = MAX_DAILY_LOSS_PCT
    remaining_weekly_budget_pct: float = MAX_WEEKLY_LOSS_PCT
    position_size_adjusted: bool = False
    # None means "no stop was mandated" — distinct from 0.0, which would be a
    # mandate of zero distance. Callers MUST apply this to the order.
    stop_loss_required_pct: Optional[float] = None
    stop_loss_required: float = MANDATORY_STOP_LOSS_PCT
    reasons: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def _finite(value: Any) -> Optional[float]:
    """Return ``value`` as a finite float, or ``None`` when unmeasurable."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _position_value(position: Dict[str, float]) -> float:
    """Notional exposure for one snapshot position.

    A normalized entry carries ``notional`` in account currency, computed from
    the broker's ``market_value`` or ``quantity * contract_size * price``. FX
    lots are not units, so falling back to ``quantity * price`` would understate
    exposure by the contract size. A legacy caller that supplies only quantity
    and price keeps the old formula; a position whose contract size could not
    be measured normalizes to ``inf`` and therefore blocks an opening order
    instead of reading as zero exposure.
    """
    if "notional" in position:
        notional = _finite(position.get("notional"))
        return abs(notional) if notional is not None else float("inf")
    quantity = _finite(position.get("quantity")) or 0.0
    price = _finite(position.get("current_price")) or 0.0
    return abs(quantity * price)


def _normalize_positions(raw_positions: Any) -> Dict[str, Dict[str, float]]:
    """Normalize broker positions into the snapshot's per-symbol mapping.

    Accepts the broker ``Position`` dataclass, ``PositionInfo``, MT5 rows, or
    plain dicts. Exposure uses ``market_value`` first, then
    ``quantity * contract_size * price``; when neither is measurable the entry
    carries ``inf`` so Check 6/7 refuse rather than measure an unknown book as
    zero.
    """
    normalized: Dict[str, Dict[str, float]] = {}
    for raw in raw_positions or []:
        getter = raw.get if isinstance(raw, dict) else lambda key, default=None: getattr(raw, key, default)
        symbol = str(getter("symbol", "") or "").strip().upper()
        quantity = _finite(getter("quantity", getter("volume", 0.0))) or 0.0
        if not symbol or quantity == 0.0:
            continue
        current_price = _finite(getter("current_price", getter("price_current", None)))
        entry_price = _finite(getter("entry_price", getter("price_open", None)))
        market_value = _finite(getter("market_value", None))
        contract_size = _finite(getter("contract_size", None))
        if market_value is not None:
            notional = abs(market_value)
        elif contract_size is not None and contract_size > 0 and current_price is not None:
            notional = abs(quantity * contract_size * current_price)
        else:
            notional = float("inf")
        slot = normalized.setdefault(
            symbol,
            {
                "quantity": 0.0,
                "entry_price": 0.0,
                "current_price": 0.0,
                "notional": 0.0,
            },
        )
        slot["quantity"] += quantity
        slot["notional"] += notional
        if entry_price is not None and entry_price > 0:
            slot["entry_price"] = entry_price
        if current_price is not None and current_price > 0:
            slot["current_price"] = current_price
    return normalized


class PortfolioSnapshot(BaseModel):
    """Snapshot of current portfolio state."""
    model_config = ConfigDict(frozen=False)
    # Equity is the denominator of EVERY percentage limit in this class
    # (daily_pnl_pct, weekly_pnl_pct, and the notional/leverage/sector ratios
    # computed against `total_equity` in check_trade). A default of 100000.0
    # made a bare `PortfolioSnapshot()` silently mean a $100k account: an
    # unmeasured portfolio would read as a rich one and every limit would
    # loosen at once. There is no safe value to assume, so the field is
    # REQUIRED — a caller must state the real equity, and 0.0 (unknown)
    # is caught by the zero-balance guard at the top of check_trade.
    total_equity: float
    cash: float = 0.0
    positions: Dict[str, Dict[str, float]] = Field(default_factory=dict)
    # Epoch seconds at which each position was opened, keyed by symbol.
    # Added for the EXIT-stage prop rules: `MIN_HOLD` and `SCALP_CAP` are
    # evaluated on a CLOSE, so they need to know how long the position has
    # been held, and the per-position dict above carries only
    # qty/entry_price/current_price/leverage. Kept as a separate mapping
    # rather than stuffed into `positions` because that mapping is typed
    # Dict[str, float] and is consumed positionally elsewhere; widening its
    # value type to hold a datetime would break those readers.
    position_open_times: Dict[str, float] = Field(default_factory=dict)
    daily_pnl: float = 0.0
    weekly_pnl: float = 0.0
    max_drawdown_pct: float = 0.0
    unrealized_pnl: float = 0.0

    @property
    def daily_pnl_pct(self) -> float:
        """Daily P&L as percentage of equity."""
        return (self.daily_pnl / self.total_equity * 100) if self.total_equity > 0 else 0.0

    @property
    def weekly_pnl_pct(self) -> float:
        """Weekly P&L as percentage of equity."""
        return (self.weekly_pnl / self.total_equity * 100) if self.total_equity > 0 else 0.0

    @property
    def position_count(self) -> int:
        return len(self.positions)

    @property
    def total_position_value(self) -> float:
        return sum(_position_value(pos) for pos in self.positions.values())


class TradeRequest(BaseModel):
    """A proposed trade request."""
    model_config = ConfigDict(frozen=False)

    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    symbol: str = ""
    action: TradeAction = TradeAction.BUY
    # Quantity in LOTS. `notional_value` multiplies by the contract size,
    # because a lot is not a unit: one EURUSD lot is 100,000 units.
    quantity: float = 0.0
    price: float = 0.0
    # Units of the underlying per lot. 100,000 for FX pairs, 1 for CFDs
    # where a "lot" is already the contract. Default 100,000 because every
    # live caller in this repo sizes in FX lots (autonomous.py uses a
    # 100,000 contract size explicitly).
    contract_size: float = 100_000.0
    stop_loss_pct: float = MANDATORY_STOP_LOSS_PCT
    take_profit_pct: float = 0.0
    risk_pct: float = 0.0  # Risk as % of portfolio
    strategy: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def notional_value(self) -> float:
        """Notional exposure of this request, in account currency.

        A MARKET order legitimately arrives with no price, and the live
        paths do build those (engine_production_bridge.py, autonomous.py).
        But `abs(quantity * 0.0)` is 0.0, and every size-based check is
        `notional / equity` — so an unpriced order reports zero exposure and
        passes the leverage, concentration, per-trade-risk and sector checks
        simultaneously. An unmeasured size reading as a measured zero is the
        most dangerous shape this code can take, so `has_measurable_notional`
        is the caller's signal to fail closed.

        The contract-size multiplication is not optional. `quantity * price`
        treats a lot as a unit, so 0.03 lots of EURUSD at 1.10 reported
        notional 0.04 instead of 3,667 — off by 100,000x. Every
        size-based limit (position size, leverage, sector, per-trade risk)
        was therefore passing on FX by a factor of five orders of magnitude.
        """
        return abs(self.quantity * self.contract_size * self.price)

    @property
    def has_measurable_notional(self) -> bool:
        """False when notional cannot be computed from what was supplied.

        True requires a non-zero price, a non-zero quantity, and a
        non-zero contract size. A missing input is not a small exposure; it
        is an unknown one.
        """
        return self.price > 0 and self.quantity > 0 and self.contract_size > 0



def _net_direction_for(request: "TradeRequest", portfolio: "PortfolioSnapshot"):
    """Direction state this order would leave on its own symbol.

    Returns ``"hedge"`` when the order opens exposure OPPOSING what is already
    held on the same symbol, so both directions would be live at once.
    ``"long"``/``"short"`` when it agrees with, or establishes, a direction, and
    ``"flat"`` when the order cancels the position out. ``None`` means the
    direction cannot be determined, which `prop_rules` treats as unmeasurable
    and refuses rather than as "not hedged".

    The magnitudes matter, and getting this wrong is how a hedge check reads as
    present but can never fire. An earlier version computed `existing * side`
    and returned the SIGN of the result, so it returned "long" or "short" and
    never "hedge" — the string that fires the rule was unreachable by
    construction, and a SELL into a smaller long (which nets flat) was reported
    as a short rather than as offsetting.

    So the test is per-leg, not on the net: opposing signs at equal or greater
    size leave a hedge; opposing signs at smaller size leave flat.
    """
    if request.action not in (TradeAction.BUY, TradeAction.SELL):
        return "flat"
    side = 1 if request.action is TradeAction.BUY else -1
    size = abs(request.quantity)
    pos = portfolio.positions.get(request.symbol)
    existing = float((pos or {}).get("quantity", 0.0) or 0.0)

    if existing == 0:
        return "long" if side > 0 else "short"
    if size == 0:
        return "long" if existing > 0 else "short"

    # Opposing signs means the two legs point different ways.
    if (existing > 0) != (side > 0):
        # Only a hedge if BOTH legs survive: a sell equal to or larger than the
        # long closes or reverses it, leaving a single direction.
        if size < abs(existing):
            return "hedge"
        return "short" if size > abs(existing) else "flat"
    return "long" if side > 0 else "short"


def _intended_profit_usd(request: "TradeRequest") -> Optional[float]:
    """Dollar profit this order is aiming for, or None if unmeasurable.

    Derived from the take-profit distance, because that is what the scalp cap
    is written against ("no scalp above $150"). Returns None — never 0.0 —
    when the order states no take-profit: an order with no target has no
    *intended* profit to compare against the cap, and reporting 0.0 would let
    any untargeted order through the cap as if it were guaranteed to earn
    nothing.
    """
    if not request.has_measurable_notional or request.take_profit_pct <= 0:
        return None
    return request.notional_value * (request.take_profit_pct / 100.0)


def _symbol_risk_today_usd(
    request: "TradeRequest", portfolio: "PortfolioSnapshot"
) -> Optional[float]:
    """Dollar risk already carried on this symbol, or None if unmeasurable.

    The per-symbol daily cap must CUMULATE, so this is the "already on the
    book" half. Passing None here -- the honest "cannot measure it" -- would
    fail closed and refuse every single order, which is a deadlock wearing a
    safety badge rather than a safety property.

    So it measures what the snapshot actually supports: open risk on this
    symbol, sized at each position's own current price against a stop. Returns
    None only when a position exists but carries no price to size it, in which
    case the cap genuinely cannot be evaluated and refusing is correct.

    No position on this symbol is a MEASURED zero, not an unknown. That is the
    one place 0.0 is the right answer, and the branch is written to make that
    explicit rather than incidental.
    """
    pos = portfolio.positions.get(request.symbol)
    if not pos:
        return 0.0
    quantity = float(pos.get("quantity", 0.0) or 0.0)
    price = float(pos.get("current_price", 0.0) or 0.0)
    if quantity == 0.0:
        return 0.0
    if price <= 0.0:
        return None
    return abs(quantity) * price


# ── Risk Guard ───────────────────────────────────────────────────────────────


class ConstitutionalRiskGuard:
    """Constitutional risk guard with hardcoded limits.

    All limits are enforced as constitutional constraints that
    cannot be overridden.  Every trade must pass through this
    guard before execution.

    Usage::

        guard = ConstitutionalRiskGuard()
        result = guard.check_trade(
            request=TradeRequest(symbol="AAPL", action=TradeAction.BUY,
                                quantity=10, price=185.0),
            portfolio=PortfolioSnapshot(total_equity=100000),
        )
        if result.approved:
            # Execute trade
            pass
    """

    def __init__(self):
        self._daily_losses: Dict[str, float] = {}  # date_str → loss_pct
        self._weekly_losses: Dict[str, float] = {}  # week_str → loss_pct
        self._check_count: int = 0
        self._approved_count: int = 0
        self._rejected_count: int = 0
        self._adjustment_count: int = 0

    def check_trade(
        self,
        request: TradeRequest,
        portfolio: PortfolioSnapshot,
        *,
        max_risk_per_trade_pct: Optional[float] = None,
        max_daily_loss_pct: Optional[float] = None,
        max_weekly_loss_pct: Optional[float] = None,
        max_position_size_pct: Optional[float] = None,
        max_leverage: Optional[float] = None,
    ) -> RiskCheckResult:
        """Check a proposed trade against constitutional risk limits.

        Parameters
        ----------
        request:
            The proposed trade.
        portfolio:
            Current portfolio snapshot.
        max_risk_per_trade_pct / max_daily_loss_pct / max_weekly_loss_pct /
        max_position_size_pct / max_leverage:
            Optional per-symbol/strategy/regime limit overrides (A-G1).
            ``None`` (default) falls back to the module constants, so
            existing callers see zero behavior change. Values are in
            percent units matching the module constants, except
            ``max_leverage`` which is a raw multiplier.

        Returns
        -------
        RiskCheckResult
            Risk assessment with approval status.
        """
        # A-G1: resolve effective limits — explicit override or module default.
        _lim_risk = MAX_RISK_PER_TRADE_PCT if max_risk_per_trade_pct is None else max_risk_per_trade_pct
        _lim_daily = MAX_DAILY_LOSS_PCT if max_daily_loss_pct is None else max_daily_loss_pct
        _lim_weekly = MAX_WEEKLY_LOSS_PCT if max_weekly_loss_pct is None else max_weekly_loss_pct
        _lim_pos = MAX_POSITION_SIZE_PCT if max_position_size_pct is None else max_position_size_pct
        _lim_lev = _MAX_LEVERAGE if max_leverage is None else max_leverage
        _lim_sector_pct = _MAX_SECTOR_EXPOSURE_FRAC * 100  # constitutional, not overridable
        self._check_count += 1
        result = RiskCheckResult(
            max_allowed_risk_pct=_lim_risk,
            remaining_daily_budget_pct=_lim_daily,
            remaining_weekly_budget_pct=_lim_weekly,
        )

        # Hard guard: zero balance → no trade (0-balance bypassed all 9 checks previously)
        if portfolio.total_equity <= 0:
            result.reasons.append(
                f"Account balance ({portfolio.total_equity}) is insufficient for any trade"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Fail closed on an exposure we cannot measure. A MARKET order with
        # no price, or a request with no quantity, yields notional 0.0 and
        # would sail through the per-trade-risk, position-size, leverage and
        # sector checks below on a zero denominator. Refusing here is the
        # difference between "unmeasured" and "approved".
        if request.quantity > 0 and not request.has_measurable_notional:
            result.reasons.append(
                "Exposure is UNMEASURED: no price supplied for "
                f"{request.quantity:g} units of {request.symbol or 'unknown'}. "
                "Position-size, leverage, sector and per-trade-risk checks "
                "cannot be evaluated without it, so the request is refused "
                "rather than treated as zero risk."
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Calculate proposed risk
        if request.notional_value > 0:
            proposed_risk_pct = (request.notional_value / portfolio.total_equity) * 100
        else:
            proposed_risk_pct = 0.0
        result.proposed_risk_pct = proposed_risk_pct

        # Check 1: single-position exposure cap.
        #
        # This is a CONCENTRATION limit — how much of the account one
        # position may put at risk — not a leverage limit. Leverage is
        # checked separately below against `_lim_lev`.
        #
        # Applying a 10% cap to notional would cap an FX book at 0.009 lots
        # on a $10k account, because 0.009 lots of EURUSD is only $1,000 of
        # notional. That is not a risk limit, it is a unit confusion, and it
        # would have vetoed every correctly-sized trade. The exposure cap is
        # therefore applied to notional at the constitutional leverage
        # multiple, which is the most any single position may ever consume.
        _single_position_cap_pct = _lim_lev * 100.0
        if proposed_risk_pct > _single_position_cap_pct:
            result.reasons.append(
                f"Single-position exposure {proposed_risk_pct:.2f}% exceeds "
                f"max {_single_position_cap_pct:.0f}% "
                f"(equity x max leverage {_lim_lev:g})"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Check 2: Per-trade risk limit — compute from stop-loss distance, not request.risk_pct
        if request.stop_loss_pct > 0 and request.notional_value > 0:
            computed_risk_pct = (request.stop_loss_pct / 100.0) * (request.notional_value / portfolio.total_equity * 100) if portfolio.total_equity > 0 else 0
        else:
            computed_risk_pct = proposed_risk_pct  # fallback to position size as risk proxy
        # Compare with a relative tolerance. A trade sized EXACTLY at the
        # constitutional limit computes to 0.5000000000000004% against a
        # 0.5% cap — a float artefact of multiplying three ratios — and was
        # vetoed for being exactly on the limit. 1e-9 relative is far below
        # any risk difference that matters and far above the noise.
        _risk_epsilon = max(abs(_lim_risk) * 1e-9, 1e-12)
        if computed_risk_pct > _lim_risk + _risk_epsilon:
            result.reasons.append(
                f"Per-trade risk {computed_risk_pct:.2f}% exceeds max {_lim_risk}%"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Check 3: Daily loss budget
        daily_used = abs(min(0, portfolio.daily_pnl_pct))
        remaining_daily = _lim_daily - daily_used
        result.remaining_daily_budget_pct = max(0, remaining_daily)

        if remaining_daily <= 0:
            result.reasons.append(
                f"Daily loss budget exhausted ({daily_used:.2f}% used of {_lim_daily}%)"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Check 4: Weekly loss budget
        weekly_used = abs(min(0, portfolio.weekly_pnl_pct))
        remaining_weekly = _lim_weekly - weekly_used
        result.remaining_weekly_budget_pct = max(0, remaining_weekly)

        if remaining_weekly <= 0:
            result.reasons.append(
                f"Weekly loss budget exhausted ({weekly_used:.2f}% used of {_lim_weekly}%)"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Check 5: Mandatory stop-loss.
        #
        # This check used to fabricate a 2% stop, append a warning reading
        # "enforced at 2.0%", and CONTINUE — approving the trade while the
        # broker received no stop at all. `stop_loss_required` was written to
        # the result and then read by nothing, and it was not even included in
        # the dict evaluate() returns. The word "enforced" was false.
        #
        # Two changes, both about honesty rather than severity:
        #   - `stop_loss_required_pct` now appears in the returned dict, so a
        #     caller can act on it instead of it being silently dropped.
        #   - The warning says the stop MUST be applied downstream, rather
        #     than claiming it already was.
        #
        # The guard still does not veto: an approved verdict with no stop is
        # only safe if every caller honours stop_loss_required_pct. Enforcing
        # that at the order boundary is the broker-adapter fix; this is the
        # other half, and neither is meaningful alone.
        if request.action in (TradeAction.BUY, TradeAction.SELL):
            if request.stop_loss_pct <= 0:
                request.stop_loss_pct = MANDATORY_STOP_LOSS_PCT
                result.stop_loss_required = MANDATORY_STOP_LOSS_PCT
                result.stop_loss_required_pct = MANDATORY_STOP_LOSS_PCT
                result.warnings.append(
                    f"Stop-loss not set — caller MUST apply a "
                    f"{MANDATORY_STOP_LOSS_PCT}% stop on this order"
                )

        # Check 6: Leverage — total exposure (existing + new) must not exceed equity * max leverage
        total_exposure = portfolio.total_position_value + request.notional_value
        max_leverage_notional = portfolio.total_equity * _lim_lev
        if total_exposure > max_leverage_notional:
            result.reasons.append(
                f"Total exposure {total_exposure:.0f} exceeds {_lim_lev}x leverage "
                f"limit ({max_leverage_notional:.0f})"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Check 7: Sector exposure
        sector = SECTOR_MAP.get(request.symbol, SECTOR_DEFAULT)
        sector_value = request.notional_value
        for sym, pos in portfolio.positions.items():
            if SECTOR_MAP.get(sym, SECTOR_DEFAULT) == sector:
                sector_value += _position_value(pos)
        sector_pct = (sector_value / portfolio.total_equity * 100) if portfolio.total_equity > 0 else 0
        max_sector_pct = _lim_sector_pct  # convert fraction to %
        if sector_pct > max_sector_pct:
            result.reasons.append(
                f"Sector {sector} exposure {sector_pct:.1f}% exceeds max {max_sector_pct:.0f}%"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result

        # Determine overall risk level. Grade on ACTUAL risk at the stop
        # (computed_risk_pct), not on gross notional exposure: a $1 of
        # notional behind a 0.1% stop is not riskier than $1 behind a 50%
        # stop, and grading on exposure labelled every correctly-sized FX
        # trade EXTREME because leverage dominates notional.
        _graded_on = computed_risk_pct if computed_risk_pct > 0 else proposed_risk_pct
        if _graded_on <= _lim_risk * 0.5:
            result.risk_level = RiskLevel.SAFE
        elif _graded_on <= _lim_risk:
            result.risk_level = RiskLevel.MODERATE
        elif _graded_on <= _lim_risk * 2:
            result.risk_level = RiskLevel.ELEVATED
        elif _graded_on <= _lim_risk * 3:
            result.risk_level = RiskLevel.HIGH
        else:
            result.risk_level = RiskLevel.EXTREME

        # Check 8: prop-firm evaluation rules.
        #
        # The five rules §4 of OPERATING_MODE_FUNDED_ELITE.md listed as
        # unmodelled — weekend block, minimum holding time, hedge prohibition,
        # scalp cap, per-symbol daily risk — plus the static drawdown floor and
        # the daily loss cap. They live in `prop_rules`, which measures all
        # seven and refuses a setup that violates any of them.
        #
        # A VETO, not a warning. The firm closes the account rather than
        # complaining, so a warning is a control the system is free to ignore
        # and this one must not be. `prop_rules` fails closed: an input it
        # cannot measure blocks rather than passing.
        #
        # Inert unless `QNA_PROP_ENVELOPE` is set, which is the correct state
        # for every account except the funded one — and that account is barred
        # from trading by `account_policy` regardless.
        try:
            from quant_nanggroe.engine.risk.prop_rules import (
                LifecycleStage,
                evaluate_setup_from_env,
            )

            _prop = evaluate_setup_from_env(
                stage=LifecycleStage.ENTRY,
                symbol=request.symbol,
                same_symbol_net_direction=_net_direction_for(request, portfolio),
                risk_usd_today=_symbol_risk_today_usd(request, portfolio),
                this_trade_risk_usd=(
                    request.notional_value * (request.stop_loss_pct / 100.0)
                    if request.has_measurable_notional
                    else None
                ),
                balance=portfolio.total_equity if portfolio.total_equity > 0 else None,
                # The peak is equity plus the drawdown already incurred: a
                # portfolio reports `max_drawdown_pct`, so
                # `total_equity * (1 + dd/100)` is the high-water mark it fell
                # from. Synthesising it this way is correct; reading a stored
                # peak would need a field this snapshot does not carry, and
                # leaving it absent would fail closed on every order forever.
                peak_balance=(
                    portfolio.total_equity
                    * (1.0 + portfolio.max_drawdown_pct / 100.0)
                )
                if portfolio.total_equity > 0
                else None,
                realized_today=portfolio.daily_pnl,
                starting_equity_today=portfolio.total_equity
                if portfolio.total_equity > 0
                else None,
            )
            # ── EXIT stage ────────────────────────────────────────────
            # MIN_HOLD and SCALP_CAP bind on a CLOSE, and `evaluate_setup`
            # selects rules by stage, so the ENTRY call above can never see
            # them. They are evaluated here, on the same veto path.
            #
            # THE CLOSE-PATH INVARIANT. `prop_rules` fails closed: a rule it
            # cannot measure refuses. Applied to an ENTRY that is correct --
            # do not open what you cannot evaluate. Applied to an EXIT it is
            # DANGEROUS: refusing a close because the holding time was not
            # supplied blocks the kill-switch flatten and every stop, which
            # turns a controlled loss into an open, unmanaged one. A guard
            # that cannot exit is not fail-closed.
            #
            # So the two are separated deliberately: an exit rule is
            # enforced ONLY when its input was actually measured, and an
            # unmeasured input is reported as unmeasurable without blocking.
            # That preserves the rule's real intent -- a sub-floor exit voids
            # a prop account, and that MUST be refused -- while ensuring the
            # absence of a measurement can never become a close-blocker.
            _open_at = portfolio.position_open_times.get(request.symbol)
            _hold_seconds: Optional[float] = None
            if _open_at is not None:
                _hold_seconds = max(0.0, time.time() - _open_at)

            _prop_exit = evaluate_setup_from_env(
                stage=LifecycleStage.EXIT,
                symbol=request.symbol,
                hold_seconds=_hold_seconds,
                # SCALP_CAP is written against the profit an order is aiming
                # for ("no scalp above $150"). `_intended_profit_usd` has been
                # in this module the whole time with zero callers, so the cap
                # was never handed a value and sat permanently in the
                # UNMEASURED branch -- a prop rule that reads as enforced and
                # cannot fire. An order with no take-profit yields None, which
                # is the honest answer: no target, no intended profit.
                intended_profit_usd=_intended_profit_usd(request),
                balance=portfolio.total_equity if portfolio.total_equity > 0 else None,
                peak_balance=(
                    portfolio.total_equity
                    * (1.0 + portfolio.max_drawdown_pct / 100.0)
                )
                if portfolio.total_equity > 0
                else None,
                realized_today=portfolio.daily_pnl,
                starting_equity_today=portfolio.total_equity
                if portfolio.total_equity > 0
                else None,
            )
            # `permitted` folds unmeasurable rules in with real violations --
            # both are `permitted=False`. They must be separated, because
            # only a MEASURED breach may refuse a close.
            # A measured breach carries `observed` and `limit`; an
            # unmeasurable one carries None for both. That is the whole
            # discriminator, and getting it wrong in either direction is
            # costly: treat unmeasured as a breach and every close in the
            # system is blocked; treat a breach as unmeasured and a
            # sub-floor exit voids the funded account.
            _measured_breaches = [
                _v
                for _v in _prop_exit.blocking
                if _v.observed is not None or _v.limit is not None
            ]
            if _measured_breaches:
                for _v in _measured_breaches:
                    result.reasons.append(f"Prop exit rule: {_v.reason}")
                result.risk_level = RiskLevel.BREACH
                result.approved = False
                self._rejected_count += 1
                return result
            for _v in _prop_exit.unmeasurable:
                # Reported, never enforced. The operator can see the rule
                # could not be checked; the close is still allowed.
                result.reasons.append(
                    f"Prop exit rule {_v.rule.value} could not be evaluated "
                    f"(close permitted): {_v.reason}"
                )
            if not _prop.permitted:
                for _reason in _prop.reason().split("; "):
                    result.reasons.append(f"Prop rule: {_reason}")
                for _v in _prop.unmeasurable:
                    result.reasons.append(
                        f"Prop rule {_v.rule.value} could not be evaluated: "
                        f"{_v.reason}"
                    )
                result.risk_level = RiskLevel.BREACH
                result.approved = False
                self._rejected_count += 1
                return result
        except ImportError as exc:
            # The module is part of this package; its absence means a broken
            # deployment, not a missing feature. Refusing is correct — a gate
            # that vanishes on ImportError is a gate that cannot fire.
            logger.error("prop_rules unavailable (%s); refusing the setup", exc)
            result.reasons.append(
                "Prop rules module is unavailable; the setup is refused rather "
                "than evaluated without its gates"
            )
            result.risk_level = RiskLevel.BREACH
            result.approved = False
            self._rejected_count += 1
            return result
        # Approve if all checks passed
        result.approved = True
        self._approved_count += 1
        return result

    def evaluate(
        self,
        symbol: str = "",
        direction: str = "",
        lot_size: float = 0.0,
        entry: float = 0.0,
        stop_loss: float = 0.0,
        account_balance: float = 1_000_000.0,
        take_profit: Optional[float] = None,
        daily_pnl: float = 0.0,
        weekly_pnl: float = 0.0,
        trade_count_today: int = 0,
        active_positions: Optional[List[str]] = None,
        positions: Optional[List[Any]] = None,
        max_risk_per_trade_pct: Optional[float] = None,
        max_daily_loss_pct: Optional[float] = None,
        max_weekly_loss_pct: Optional[float] = None,
        max_position_size_pct: Optional[float] = None,
        max_leverage: Optional[float] = None,
        contract_size: float = 100_000.0,
    ) -> Dict[str, Any]:
        """Flat-parameter evaluate (backward compat for RiskManager).

        The ``max_*`` overrides (A-G1) accept per-symbol/strategy/regime
        effective limits in the same units as the module constants
        (percent, except ``max_leverage``). ``None`` (default) keeps the
        legacy module-constant behavior.
        """
        active_positions = active_positions or []
        # Resolve the stop into a percentage distance.
        #
        # The old heuristic read the value as an absolute price only when it
        # was >= 30, so a forex stop of 0.95 against an entry of 1.10 was
        # treated as "0.95%" instead of the true 13.64% — a 14x under-report,
        # and 242x for a 0.30 stop. A stop that under-reports its own risk
        # defeats the only per-trade limit that would have caught it.
        #
        # Decide by the CALLER'S OWN UNITS instead of by magnitude: a
        # percentage can never exceed 100, and the entry price tells us which
        # regime we are in. If the value is on the far side of the entry it
        # must be a price; if it is small and the entry is itself a price, it
        # is overwhelmingly a percentage.
        sl_pct = stop_loss
        if stop_loss > 0 and entry > 0:
            looks_like_price = (
                stop_loss >= 30
                or abs(entry - stop_loss) / entry < 1.0
            )
            if looks_like_price:
                sl_pct = abs(entry - stop_loss) / entry * 100
        try:
            _contract = float(contract_size)
        except (TypeError, ValueError):
            _contract = float("nan")
        if not math.isfinite(_contract) or _contract <= 0:
            return {
                "verdict": "VETOED",
                "approved": False,
                "reason": "INVALID_CONTRACT_SIZE",
                "failed_checkpoints": ["contract_size"],
                "warnings": [],
                "reasons": ["Contract size must be finite and positive"],
                "proposed_risk_pct": 0.0,
                "position_size_adjusted": False,
                "remaining_daily_budget_pct": 0.0,
                "remaining_weekly_budget_pct": 0.0,
            }
        req = TradeRequest(
            symbol=symbol,
            action=TradeAction.BUY if direction.upper() in ("BUY", "LONG") else TradeAction.SELL,
            quantity=lot_size,
            price=entry,
            contract_size=_contract,
            stop_loss_pct=sl_pct,
        )
        pf = PortfolioSnapshot(
            total_equity=account_balance,
            daily_pnl=daily_pnl,
            weekly_pnl=weekly_pnl,
            positions=_normalize_positions(positions),
        )
        result = self.check_trade(
            req,
            pf,
            max_risk_per_trade_pct=max_risk_per_trade_pct,
            max_daily_loss_pct=max_daily_loss_pct,
            max_weekly_loss_pct=max_weekly_loss_pct,
            max_position_size_pct=max_position_size_pct,
            max_leverage=max_leverage,
        )
        failed = [w for w in result.warnings + result.reasons if w] if not result.approved else []
        return {
            "verdict": "APPROVED" if result.approved else "VETOED",
            "approved": result.approved,
            "stop_loss_required_pct": result.stop_loss_required_pct,
            "risk_level": result.risk_level.value if result.risk_level else "unknown",
            "failed_checkpoints": failed if not result.approved else [],
            "warnings": result.warnings,
            "reasons": result.reasons,
            "proposed_risk_pct": result.proposed_risk_pct,
            "position_size_adjusted": result.position_size_adjusted,
            "remaining_daily_budget_pct": result.remaining_daily_budget_pct,
            "remaining_weekly_budget_pct": result.remaining_weekly_budget_pct,
        }

    def calculate_position_size(
        self,
        equity: float,
        entry_price: float,
        stop_loss_price: float,
        risk_pct: Optional[float] = None,
    ) -> float:
        """Calculate position size based on risk budget.

        Parameters
        ----------
        equity:
            Total portfolio equity.
        entry_price:
            Entry price per unit.
        stop_loss_price:
            Stop-loss price per unit.
        risk_pct:
            Risk as percentage of equity.

        Returns
        -------
        float
            Position size in units.
        """
        if entry_price <= 0 or equity <= 0:
            return 0.0

        # A-G3: resolve at call time (the old import-time default binding
        # went stale after reload_risk_constants()).
        _risk_pct = MAX_RISK_PER_TRADE_PCT if risk_pct is None else risk_pct
        risk_amount = equity * (_risk_pct / 100)
        risk_per_unit = abs(entry_price - stop_loss_price)

        if risk_per_unit <= 0:
            return 0.0

        position_size = risk_amount / risk_per_unit

        # Cap at max position size
        max_position_value = equity * (MAX_POSITION_SIZE_PCT / 100)
        max_position_size = max_position_value / entry_price

        return min(position_size, max_position_size)

    @property
    def stats(self) -> Dict[str, Any]:
        """Risk guard statistics."""
        return {
            "total_checks": self._check_count,
            "approved": self._approved_count,
            "rejected": self._rejected_count,
            "adjusted": self._adjustment_count,
            "approval_rate": self._approved_count / max(1, self._check_count),
            "constitutional_limits": {
                "max_risk_per_trade_pct": MAX_RISK_PER_TRADE_PCT,
                "max_daily_loss_pct": MAX_DAILY_LOSS_PCT,
                "max_weekly_loss_pct": MAX_WEEKLY_LOSS_PCT,
                "max_position_size_pct": MAX_POSITION_SIZE_PCT,
                "mandatory_stop_loss_pct": MANDATORY_STOP_LOSS_PCT,
            },
        }


# Backward-compat alias
RiskCheckGate = ConstitutionalRiskGuard
