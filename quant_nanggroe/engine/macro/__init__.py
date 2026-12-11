"""
QNA Macro Engine — Economic calendar, FRED data, Macro Surprise Index, FedWatch.

Provides:
  - EconomicCalendarProvider: Track scheduled economic releases
  - MacroSurpriseIndex: MSI = (Actual - Consensus) / HistoricalStd via FRED API
  - FedWatchCalculator/Provider: CME FedWatch Fed Funds futures probability tree

Usage:
    from quant_nanggroe.engine.macro import MacroSurpriseIndex, FedWatchCalculator
    msi = MacroSurpriseIndex(api_key="YOUR_FRED_KEY")
    result = msi.evaluate_all()
    snap = FedWatchCalculator().calculate({"2026-10": 96.5})
"""

from quant_nanggroe.engine.macro.economic_calendar import EconomicCalendarProvider
from quant_nanggroe.engine.macro.fedwatch import (
    DEFAULT_MEETINGS,
    FOMC_2026,
    FedWatchCalculator,
    FedWatchProvider,
    FedWatchSnapshot,
    MeetingOutcome,
    get_fedwatch_summary,
    get_fomc_events,
    get_snapshot,
    get_symbol_impact,
    probs_from_delta,
)
from quant_nanggroe.engine.macro.macro_surprise_index import (
    ECONOMIC_INDICATORS,
    MacroSurpriseIndex,
    MSIResult,
)

__all__ = [
    "EconomicCalendarProvider",
    "FedWatchCalculator",
    "FedWatchProvider",
    "FedWatchSnapshot",
    "MeetingOutcome",
    "MacroSurpriseIndex",
    "DEFAULT_MEETINGS",
    "ECONOMIC_INDICATORS",
    "FOMC_2026",
    "MSIResult",
    "get_fedwatch_summary",
    "get_fomc_events",
    "get_snapshot",
    "get_symbol_impact",
    "probs_from_delta",
]
