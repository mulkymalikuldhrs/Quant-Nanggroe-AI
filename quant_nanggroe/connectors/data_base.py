"""Base class for free market data connectors.

All connectors in this module require NO API key / credential. They hit public
HTTP endpoints only. Fail-closed: on any network or parse error they return an
empty list with a reason, never fabricated prices.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class Candle:
    """One OHLCV bar, timezone-normalised to UTC."""

    symbol: str
    ts: datetime  # UTC, aware
    open: float
    high: float
    low: float
    close: float
    volume: float
    source: str  # connector name that produced this row


@dataclass(slots=True)
class FetchResult:
    symbol: str
    source: str
    candles: list[Candle]
    ok: bool
    reason: str = ""
    http_status: int | None = None


class DataConnector(ABC):
    """Every free data connector subclasses this."""

    name: str = "base"
    rate_limit_rps: float = 1.0

    @abstractmethod
    def fetch_candles(
        self,
        symbol: str,
        interval: str = "1d",
        limit: int = 300,
    ) -> FetchResult:
        """Return up to `limit` candles for `symbol` at `interval`.

        Implementations must not raise on network failure — return
        FetchResult(ok=False, reason=...) instead.
        """
        ...

    def health(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": True, "reason": ""}
