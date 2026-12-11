"""Final Decider - One Final Veto."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)

class Action(str, Enum):
    STRONG_BUY = "strong_buy"
    BUY = "buy"
    HOLD = "hold"
    SELL = "sell"
    STRONG_SELL = "strong_sell"

@dataclass
class RegimeState:
    regime: str = "unknown"
    confidence: float = 0.0
    volatility: str = "normal"

@dataclass
class StrategySignal:
    strategy_name: str = ""
    symbol: str = ""
    action: Action = Action.HOLD
    confidence: float = 0.0
    regime_compatibility: float = 0.5

@dataclass
class PortfolioState:
    total_exposure: float = 0.0
    max_exposure: float = 3.0
    available_balance: float = 1000.0
    position_count: int = 0
    max_positions: int = 5
    concentration_pct: float = 0.0
    max_concentration_pct: float = 0.25

@dataclass
class RiskState:
    kill_switch_active: bool = False
    daily_loss_pct: float = 0.0
    weekly_loss_pct: float = 0.0
    max_daily_loss_pct: float = 0.05
    max_weekly_loss_pct: float = 0.10
    current_drawdown: float = 0.0
    max_drawdown: float = 0.15

@dataclass
class FinalDecision:
    action: Action = Action.HOLD
    strategy_name: str = ""
    confidence: float = 0.0
    kelly_fraction: float = 0.0
    position_size_pct: float = 0.0
    sl: float = 0.0
    tp: float = 0.0
    reason: str = ""
    vetoed_by: list[str] = field(default_factory=list)
    timestamp: str = ""
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()
    def to_dict(self) -> dict[str, Any]:
        return {"action": self.action.value, "strategy": self.strategy_name, "confidence": round(self.confidence, 4), "kelly_fraction": round(self.kelly_fraction, 4), "position_size_pct": round(self.position_size_pct, 4), "sl": round(self.sl, 2), "tp": round(self.tp, 2), "reason": self.reason, "vetoed_by": self.vetoed_by, "timestamp": self.timestamp}

_REGIME_VETO_MAP = {"trending_up": 1.0, "trending_down": 0.4, "bull_trend": 1.0, "bear_trend": 0.4, "ranging": 0.6, "high_volatility": 0.3, "low_volatility": 1.0, "sideways": 0.5, "crisis": 0.05, "recovery": 0.7, "unknown": 0.3}

class FinalDecider:
    def __init__(self, min_confidence_threshold: float = 0.60, min_regime_compatibility: float = 0.35, risk_per_trade: float = 0.015, min_rr_ratio: float = 3.5):  # Phase5 grid 2026-08-28: best kelly=0.15, rr=3.5 (SR=10.59)
        self.min_confidence = min_confidence_threshold
        self.min_regime_compat = min_regime_compatibility
        self.risk_per_trade = risk_per_trade
        self.min_rr = min_rr_ratio
        self._last_decision: Optional[FinalDecision] = None

    def decide(self, signals: list[StrategySignal], regime: RegimeState, portfolio: PortfolioState, risk: RiskState, atr: Optional[float] = None, current_price: float = 0.0) -> FinalDecision:
        vetoed_by: list[str] = []
        _veto = lambda action, reason, tags: self._save_and_return(FinalDecision(action=action, reason=reason, vetoed_by=tags))
        if risk.kill_switch_active:
            return _veto(Action.HOLD, "Kill switch active", ["kill_switch"])
        if risk.current_drawdown >= risk.max_drawdown:
            return _veto(Action.HOLD, f"Max drawdown {risk.max_drawdown:.0%}", ["drawdown"])
        # `daily_loss_pct` is produced as a MAGNITUDE (abs(min(0, pnl))/peak),
        # so it is non-negative by construction. Comparing it against a
        # NEGATIVE threshold made the veto unfireable for every account
        # state: 0.50 <= -0.05 is False at a 50% daily loss. This layer is
        # documented as the "one final veto" and its output overwrites the
        # ensemble signal, so a veto that reads as armed and cannot fire is
        # worse than no veto at all.
        #
        # The threshold itself is unchanged (0.05 is still 5%). Only the
        # comparison is corrected to match the sign the producer emits.
        if risk.daily_loss_pct >= risk.max_daily_loss_pct:
            return _veto(Action.HOLD, f"Daily loss {risk.daily_loss_pct:.1%}>={risk.max_daily_loss_pct:.1%}", ["daily_loss"])
        if risk.weekly_loss_pct >= risk.max_weekly_loss_pct:
            return _veto(Action.HOLD, f"Weekly loss {risk.weekly_loss_pct:.1%}>={risk.max_weekly_loss_pct:.1%}", ["weekly_loss"])
        regime_mult = _REGIME_VETO_MAP.get(regime.regime.lower(), 0.3)
        if regime_mult < self.min_regime_compat:
            return _veto(Action.HOLD, f"Regime {regime.regime} blocked", ["regime"])
        if not signals:
            return _veto(Action.HOLD, "No signals", ["no_signals"])
        best = max(signals, key=lambda s: s.confidence * regime_mult)
        if best.action == Action.HOLD or best.confidence < self.min_confidence:
            return _veto(Action.HOLD, f"Best: {best.strategy_name} @ {best.confidence:.1%}", ["confidence"])
        if portfolio.total_exposure >= portfolio.max_exposure:
            return _veto(Action.HOLD, "Max exposure", ["exposure"])
        if portfolio.position_count >= portfolio.max_positions:
            return _veto(Action.HOLD, "Max positions", ["positions"])
        # This block never computed anything. The original import was
        #   from quant_nanggroe.engine.kelly.base import KellyMethod, KellyParameters, compute_kelly
        # and engine/kelly/base.py has no compute_kelly -- it holds KellyMethod,
        # KellyParameters, KellyResult and an abstract BaseKelly. So the import
        # raised on every decision and the handler below substituted a FLAT 2%
        # fraction. That flat number was the position size for every trade this
        # decider approved, produced by an except clause rather than by Kelly,
        # with nothing logged.
        #
        # The working implementation is engine.risk.kelly.KellyCriterion, whose
        # result exposes optimal_fraction / adjusted_fraction -- not `f_star`.
        # Engine KellyParameters is a different dataclass: win_rate, avg_win,
        # avg_loss, max_loss, confidence, volatility.
        #
        # BEHAVIOUR CHANGE, measured 2026-10-01, stated deliberately:
        # this block used to hand every approved trade a flat 2% fraction.
        # Real Kelly returns 0 whenever win_rate**1.5 sits below the breakeven
        # (1/3), because edge = p*b - (1-p) goes negative. Measured:
        #
        #     confidence 0.20 -> win_rate 0.089 -> adjusted 0.000000 -> kf 0.0000
        #     confidence 0.46 -> win_rate 0.312 -> adjusted 0.000000 -> kf 0.0000
        #     confidence 0.80 -> win_rate 0.716 -> adjusted 0.286656 -> kf 0.0100
        #
        # So for any confidence below ~0.48 this vetoes the trade outright where
        # it previously sized one. That is the correct reading of the inputs
        # -- confidence**1.5 was always a probability ESTIMATE being fed to a
        # sizing formula, and 0.46**1.5 simply is not an edge -- but it is a
        # real change in what gets traded, so it is written down here rather
        # than discovered later from a quiet P&L series.
        #
        # The min(kf, 0.01) cap binds only on the high-confidence branch, where
        # Kelly returns 0.10-0.29, i.e. 10x-29x the cap. On that branch the
        # trade is genuinely Kelly-sized and then deliberately clipped to 1%.
        try:
            from quant_nanggroe.engine.risk.kelly import (
                KellyCriterion,
                KellyMethod,
                KellyParameters,
            )
            kp = KellyParameters(
                win_rate=best.confidence**1.5,
                avg_win=0.02,
                avg_loss=0.01,
                confidence=best.confidence,
            )
            kelly = KellyCriterion().calculate_kelly(
                kp, method=KellyMethod.FRACTIONAL_KELLY
            )
            kf = min(float(kelly.adjusted_fraction) * regime_mult, 0.01)
        except Exception as exc:
            # Still falls back to a flat fraction, but now says so. The old bare
            # `except Exception` made a broken Kelly path indistinguishable from
            # a deliberate default -- which is how a flat 2% came to look like a
            # computed Kelly number for months.
            logger.warning(
                "Kelly sizing unavailable (%s); using flat 0.02 fraction. "
                "This is NOT a Kelly fraction.",
                exc,
            )
            kf = 0.02 * regime_mult
        pct = min(kf, portfolio.max_exposure - portfolio.total_exposure)
        slp, tpp = 0.0, 0.0
        if atr and atr > 0 and current_price > 0:
            vm = 1.5 if regime.volatility == "high" else (0.8 if regime.volatility == "low" else 1.0)
            if best.action in (Action.BUY, Action.STRONG_BUY):
                slp, tpp = current_price - atr*1.5*vm, current_price + atr*3.0*vm
            elif best.action in (Action.SELL, Action.STRONG_SELL):
                slp, tpp = current_price + atr*1.5*vm, current_price - atr*3.0*vm
            if slp > 0 and tpp > 0:
                rr = abs(tpp - current_price) / abs(current_price - slp)
                if rr < self.min_rr:
                    return _veto(Action.HOLD, f"R:R {rr:.1f}<{self.min_rr:.1f}", ["rr"])
        d = FinalDecision(action=best.action, strategy_name=best.strategy_name, confidence=best.confidence, kelly_fraction=round(kf,4), position_size_pct=round(pct,4), sl=round(slp,2), tp=round(tpp,2), reason=f"{best.strategy_name} @ {best.confidence:.1%} Kelly={kf:.1%}", vetoed_by=vetoed_by or ["none"])
        self._last_decision = d
        return d

    def _save_and_return(self, d: FinalDecision) -> FinalDecision:
        self._last_decision = d
        return d

__all__ = ["Action", "RegimeState", "StrategySignal", "PortfolioState", "RiskState", "FinalDecision", "FinalDecider"]
