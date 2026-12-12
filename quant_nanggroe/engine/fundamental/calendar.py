"""Fundamental calendar lookup shim.

Thin compatibility layer exposing :class:`EconomicCalendar` with
``get_indicator_value`` returning a dict-shaped snapshot, so downstream
position sizing can consume fundamental state without depending on the
adapter directly.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from quant_nanggroe.data.providers.fundamental_adapter import (
    MISSING,
    FundamentalAdapter,
)
from quant_nanggroe.engine.macro.economic_calendar import (
    ECONOMIC_INDICATORS_REGISTRY,
    EconomicCalendarProvider,
)

logger = logging.getLogger(__name__)

__all__ = ["EconomicCalendar"]


def _MISSING_SENTINEL():
    # Re-exported so tests can compare identity with the real MISSING.
    return MISSING


class EconomicCalendar:
    """Facade over :class:`EconomicCalendarProvider` + :class:`FundamentalAdapter`."""

    def __init__(
        self,
        provider: EconomicCalendarProvider | None = None,
        adapter: FundamentalAdapter | None = None,
    ) -> None:
        self.provider = provider or EconomicCalendarProvider()
        self.adapter = adapter or FundamentalAdapter()

    @property
    def registry(self):
        return ECONOMIC_INDICATORS_REGISTRY

    def get_indicator_value(self, name: str) -> Dict[str, object]:
        """Return ``{state, value, source, error}`` for a named indicator.

        Fail-closed: an unavailable indicator yields ``state == "UNKNOWN"``
        with ``value`` equal to the :data:`MISSING` sentinel.
        """
        snap = self.adapter.get_macro_series(name)
        return {
            "state": snap.state,
            "value": snap.value,
            "source": snap.source,
            "error": snap.error,
        }

    # ------------------------------------------------------------------
    # Preserved from the original canonical calendar
    # ------------------------------------------------------------------
    def get_today_events(self) -> List[Dict[str, Any]]:
        """Return economic events scheduled for today (fail-closed: ``[]``)."""
        return self.provider.get_upcoming(days_ahead=1)

    def get_high_impact_events(
        self, days_ahead: int = 3
    ) -> List[Dict[str, Any]]:
        """Return high-importance upcoming economic events (fail-closed: ``[]``)."""
        upcoming = self.provider.get_upcoming(days_ahead=days_ahead)
        return [e for e in upcoming if e.get("importance") == "high"]
