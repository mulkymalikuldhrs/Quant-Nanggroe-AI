"""Macro Graph — Orchestrates macro signals for the QNA master pipeline.

Integrates:
- FedWatch (CME probability tree)
- Macro Surprise Index (MSI from FRED)
- Economic Calendar events
- Risk regime classification

Outputs macro bias + confidence for strategy selection.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from quant_nanggroe.engine.macro import (
    FedWatchCalculator,
    FedWatchProvider,
    FedWatchSnapshot,
    MacroSurpriseIndex,
    MSIResult,
    get_fedwatch_summary,
    get_fomc_events,
    get_snapshot,
    get_symbol_impact,
)

logger = logging.getLogger(__name__)


@dataclass
class MacroBias:
    """Aggregated macro bias signal."""
    timestamp: str
    # FedWatch
    fedwatch_bias: str  # "hawkish", "dovish", "neutral"
    fedwatch_strength: float  # 0-1
    fedwatch_evidence: str
    # Macro Surprise Index
    msi_signals: Dict[str, Dict[str, Any]]  # by event type
    msi_significant_count: int
    msi_bias: str  # "risk_on", "risk_off", "neutral"
    msi_strength: float  # 0-1
    # Economic Calendar
    upcoming_events: List[Dict[str, Any]]
    event_risk: str  # "high", "medium", "low"
    # Aggregated
    overall_bias: str  # "risk_on", "risk_off", "neutral"
    overall_confidence: float  # 0-1
    regime: str  # "pre_fomc", "post_fomc", "quiet", "data_heavy"
    # Per-symbol adjustments
    symbol_biases: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class MacroGraphConfig:
    """Configuration for macro graph."""
    fred_api_key: Optional[str] = None
    msi_threshold: float = 1.5
    fedwatch_weight: float = 0.4
    msi_weight: float = 0.4
    calendar_weight: float = 0.2
    fomc_lookback_days: int = 7
    fomc_lookahead_days: int = 7


class MacroGraph:
    """Macro signal orchestrator for QNA master pipeline.

    This is the FASE 1 (Causal & Macro Surprise Engine) macro component.
    Produces aggregated macro bias used by:
    - Strategy selection (Phase 2)
    - Risk sizing (Phase 3)
    - Execution timing (Phase 4)
    """

    def __init__(self, config: Optional[MacroGraphConfig] = None):
        self.config = config or MacroGraphConfig()
        self._msi: Optional[MacroSurpriseIndex] = None
        self._fedwatch_calc = FedWatchCalculator()
        self._fedwatch_provider = FedWatchProvider()
        self._last_bias: Optional[MacroBias] = None
        self._last_update: Optional[datetime] = None

    @property
    def msi(self) -> MacroSurpriseIndex:
        """Lazy-initialized MSI engine."""
        if self._msi is None:
            self._msi = MacroSurpriseIndex(
                api_key=self.config.fred_api_key,
                surprise_threshold=self.config.msi_threshold,
            )
        return self._msi

    def evaluate(self, symbols: Optional[List[str]] = None) -> MacroBias:
        """Full macro evaluation — runs all sub-engines.

        Args:
            symbols: Optional list of symbols for per-symbol FedWatch impact.

        Returns:
            MacroBias with aggregated signals.
        """
        now = datetime.now(timezone.utc)

        # 1. FedWatch evaluation
        fedwatch_bias, fedwatch_strength, fedwatch_evidence = self._eval_fedwatch(symbols)

        # 2. Macro Surprise Index
        msi_signals, msi_significant_count, msi_bias, msi_strength = self._eval_msi()

        # 3. Economic Calendar
        upcoming_events, event_risk = self._eval_calendar()

        # 4. Regime classification
        regime = self._classify_regime(upcoming_events)

        # 5. Aggregate
        overall_bias, overall_confidence = self._aggregate(
            fedwatch_bias, fedwatch_strength,
            msi_bias, msi_strength,
            event_risk,
        )

        # 6. Per-symbol
        symbol_biases = {}
        if symbols:
            for sym in symbols:
                symbol_biases[sym] = self._symbol_bias(sym)

        bias = MacroBias(
            timestamp=now.isoformat(),
            fedwatch_bias=fedwatch_bias,
            fedwatch_strength=fedwatch_strength,
            fedwatch_evidence=fedwatch_evidence,
            msi_signals=msi_signals,
            msi_significant_count=msi_significant_count,
            msi_bias=msi_bias,
            msi_strength=msi_strength,
            upcoming_events=upcoming_events,
            event_risk=event_risk,
            overall_bias=overall_bias,
            overall_confidence=overall_confidence,
            regime=regime,
            symbol_biases=symbol_biases,
        )

        self._last_bias = bias
        self._last_update = now
        logger.info(
            "MacroGraph evaluated: bias=%s conf=%.2f regime=%s fomc=%s msi_sig=%d",
            overall_bias, overall_confidence, regime, fedwatch_bias, msi_significant_count,
        )
        return bias

    def _eval_fedwatch(
        self,
        symbols: Optional[List[str]],
    ) -> tuple[str, float, str]:
        """Evaluate FedWatch bias."""
        # Global snapshot
        summary = get_fedwatch_summary()
        if summary is None:
            return "neutral", 0.0, "FedWatch unavailable (fail-closed)"

        nm = summary.get("next_meeting")
        if nm is None:
            return "neutral", 0.0, "No upcoming FOMC meeting"

        modal_bp = nm.get("modal_bp", 0)
        modal_prob = nm.get("modal_prob", 0)

        if modal_bp > 0:
            bias = "hawkish"
        elif modal_bp < 0:
            bias = "dovish"
        else:
            bias = "neutral"

        strength = float(modal_prob)
        evidence = summary.get("evidence", f"FOMC modal {modal_bp:+d}bp @ {modal_prob:.0%}")

        # Per-symbol adjustments (stored in bias.symbol_biases later)
        return bias, strength, evidence

    def _eval_msi(self) -> tuple[Dict, int, str, float]:
        """Evaluate Macro Surprise Index."""
        try:
            results = self.msi.evaluate_all()
            event_signals = self.msi.get_event_signals()
            n_significant = sum(1 for e in event_signals.values() if e["is_significant"])

            # Aggregate bias
            if not event_signals:
                return {}, 0, "neutral", 0.0

            avg_bias = sum(e["bias_direction"] for e in event_signals.values())
            avg_strength = sum(abs(e["avg_msi"]) for e in event_signals.values()) / len(event_signals)

            if avg_bias > 0.5:
                bias = "risk_on"
            elif avg_bias < -0.5:
                bias = "risk_off"
            else:
                bias = "neutral"

            strength = min(1.0, avg_strength / 3.0)  # normalize

            return event_signals, n_significant, bias, strength

        except Exception as e:
            logger.warning("MSI evaluation failed: %s", e)
            return {}, 0, "neutral", 0.0

    def _eval_calendar(self) -> tuple[List[Dict], str]:
        """Evaluate economic calendar risk."""
        events = get_fomc_events()
        today = date.today()

        # Filter to upcoming events in window
        upcoming = []
        for ev in events:
            if ev["is_future"] and ev["days_until"] is not None:
                if 0 <= ev["days_until"] <= 30:
                    upcoming.append(ev)

        # Risk classification
        if not upcoming:
            event_risk = "low"
        else:
            # High risk if FOMC within lookahead or multiple events
            fomc_soon = any(e["days_until"] <= self.config.fomc_lookahead_days for e in upcoming)
            if fomc_soon:
                event_risk = "high"
            elif len(upcoming) >= 3:
                event_risk = "medium"
            else:
                event_risk = "low"

        return upcoming, event_risk

    def _classify_regime(self, upcoming_events: List[Dict]) -> str:
        """Classify macro regime."""
        today = date.today()

        # Check for FOMC proximity
        fomc_near = any(
            e["is_future"] and e["days_until"] is not None
            and e["days_until"] <= self.config.fomc_lookahead_days
            for e in upcoming_events
        )

        fomc_recent = any(
            not e["is_future"] and e["days_until"] is not None
            and abs(e["days_until"]) <= self.config.fomc_lookback_days
            for e in upcoming_events
        )

        if fomc_near:
            return "pre_fomc"
        elif fomc_recent:
            return "post_fomc"
        elif len(upcoming_events) >= 5:
            return "data_heavy"
        else:
            return "quiet"

    def _aggregate(
        self,
        fedwatch_bias: str,
        fedwatch_strength: float,
        msi_bias: str,
        msi_strength: float,
        event_risk: str,
    ) -> tuple[str, float]:
        """Aggregate all macro signals into overall bias."""
        # Convert to numeric scores
        fw_score = {"hawkish": 1.0, "dovish": -1.0, "neutral": 0.0}.get(fedwatch_bias, 0.0)
        msi_score = {"risk_on": 1.0, "risk_off": -1.0, "neutral": 0.0}.get(msi_bias, 0.0)

        # Event risk adjusts confidence down
        risk_penalty = {"high": 0.3, "medium": 0.15, "low": 0.0}.get(event_risk, 0.0)

        # Weighted combination
        combined = (
            self.config.fedwatch_weight * fw_score * fedwatch_strength +
            self.config.msi_weight * msi_score * msi_strength
        )

        # Normalize to 0-1 confidence
        max_possible = self.config.fedwatch_weight + self.config.msi_weight
        confidence = abs(combined) / max_possible if max_possible > 0 else 0.0
        confidence = max(0.0, confidence - risk_penalty)

        # Overall bias
        if combined > 0.2:
            overall = "risk_on"
        elif combined < -0.2:
            overall = "risk_off"
        else:
            overall = "neutral"

        return overall, confidence

    def _symbol_bias(self, symbol: str) -> Dict[str, Any]:
        """Get per-symbol macro bias from FedWatch."""
        impact = get_symbol_impact(symbol)
        if impact is None:
            return {"bias": "neutral", "strength": 0.0, "evidence": "FedWatch unavailable"}
        return {
            "bias": impact.get("bias", "neutral"),
            "strength": {"strong": 1.0, "moderate": 0.6, "weak": 0.3, "hold": 0.0}.get(
                impact.get("strength", "hold"), 0.0
            ),
            "evidence": impact.get("evidence", ""),
            "asset_class": impact.get("asset_class", "other"),
        }

    def get_bias(self) -> Optional[MacroBias]:
        """Get last computed bias."""
        return self._last_bias

    def get_regime(self) -> str:
        """Get current macro regime."""
        if self._last_bias:
            return self._last_bias.regime
        return "unknown"


# Convenience function for external callers
def evaluate_macro_graph(
    symbols: Optional[List[str]] = None,
    fred_api_key: Optional[str] = None,
) -> MacroBias:
    """Evaluate full macro graph."""
    config = MacroGraphConfig(fred_api_key=fred_api_key)
    graph = MacroGraph(config)
    return graph.evaluate(symbols)


def macro_bias_to_dict(bias: MacroBias) -> dict:
    """Convert MacroBias to dict for API/serialization."""
    return {
        "timestamp": bias.timestamp,
        "fedwatch": {
            "bias": bias.fedwatch_bias,
            "strength": bias.fedwatch_strength,
            "evidence": bias.fedwatch_evidence,
        },
        "msi": {
            "signals": bias.msi_signals,
            "significant_count": bias.msi_significant_count,
            "bias": bias.msi_bias,
            "strength": bias.msi_strength,
        },
        "calendar": {
            "upcoming_events": bias.upcoming_events,
            "event_risk": bias.event_risk,
        },
        "aggregated": {
            "overall_bias": bias.overall_bias,
            "overall_confidence": bias.overall_confidence,
            "regime": bias.regime,
        },
        "symbol_biases": bias.symbol_biases,
    }