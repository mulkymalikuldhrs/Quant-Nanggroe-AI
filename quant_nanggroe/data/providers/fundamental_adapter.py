"""Fail-closed fundamental/macro data adapter.

Aggregates verified-reachable free no-key sources:
  - World Bank API  — macro fundamentals (GDP, CPI, unemployment, ...).
  - Yahoo Finance   — equity/ETF fundamentals (earnings, valuations) via yfinance.
  - OECD.Stat       — optional tertiary fallback for select indicators.

FRED is intentionally NOT used here.  The existing ``MacroProvider`` handles
FRED series and requires an API key (``QNAI_FRED_API_KEY``).  Per the
fail-closed design, any source requiring an API key is excluded; if no
no-key World Bank proxy exists for a given FRED series, the adapter returns
an ``UNKNOWN`` snapshot rather than failing open.

Any fetch failure — network error, malformed response, missing data —
yields a typed ``UNKNOWN`` sentinel ``FundamentalSnapshot`` with
``value=MISSING`` and a populated ``error`` field.  Neutral/empty values
are never returned.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

import httpx

from quant_nanggroe.data.providers.base import DataProvider
from quant_nanggroe.engine.macro.economic_calendar import (
    ECONOMIC_INDICATORS_REGISTRY,
)
from quant_nanggroe.types.market import OHLCV, OrderBook, Ticker, TimeFrame

logger = logging.getLogger(__name__)

# Sentinels
FundamentalState = Literal["LIVE", "STALE", "UNKNOWN"]
MISSING: Any = object()


@dataclass
class FundamentalSnapshot:
    """A single fundamental indicator reading.

    state is LIVE (fresh from source), STALE (cached/old), or
    UNKNOWN (no reachable value, value is MISSING).
    """
    symbol: str
    indicator: str
    value: float | object
    state: FundamentalState
    source: str
    timestamp: datetime | None
    error: str | None
    metadata: Dict[str, Any] = field(default_factory=dict)


# FRED to World Bank indicator mapping
FRED_TO_WORLDBANK: Dict[str, Optional[str]] = {
    "CPIAUCSL": "FP.CPI.TOTL.ZG",     # CPI (all items) to World Bank CPI inflation (%)
    "CPIAUCNS": "FP.CPI.TOTL.ZG",     # CPI MoM to same WB proxy
    "CPILFESL": None,                 # Core CPI — no direct no-key proxy
    "GDP": "NY.GDP.MKTP.CD",          # Nominal GDP — World Bank GDP (current US$)
    "GDPC1": "NY.GDP.MKTP.CD",        # Real GDP — same WB code
    "GDPPOT": None,                   # Real GDP (potential) — no direct proxy
    "UNRATE": "SL.UEM.TOTL.ZS",       # Unemployment rate — WB unemployment (% labor force)
    "PAYEMS": None,                   # Nonfarm payrolls — no no-key World Bank proxy
    "FEDFUNDS": None,                 # Fed Funds Rate — no proxy without API key
    "GBFS": None,                     # Gross billing rate — no proxy
    "DGS10": None,                    # 10Y Treasury — no no-key proxy
    "DGS30": None,                    # 30Y Treasury — no no-key proxy
    "DGS1MO": None,                   # 1M Treasury — no no-key proxy
    "DGS3MO": None,                   # 3M Treasury — no no-key proxy
    "DGS1": None,                     # 1Y Treasury — no no-key proxy
    "DGS2": None,                     # 2Y Treasury — no no-key proxy
    "DGS5": None,                     # 5Y Treasury — no no-key proxy
    "DGS7": None,                     # 7Y Treasury — no no-key proxy
    "DGS20": None,                    # 20Y Treasury — no no-key proxy
    "M2SL": None,                     # M2 Money Supply — no proxy
    "INDPRO": None,                   # Industrial Production — no proxy
    "RSAFS": None,                    # Retail Sales — no proxy
    "UMCSENT": None,                  # Consumer Sentiment — no proxy
    "ICSA": None,                     # Initial Jobless Claims — no proxy
    "PPIACO": None,                   # Producer Price Index — no proxy
}


# World Bank provider (sync helper)

class WorldBankProvider:
    """Synchronous helper for World Bank development indicators.

    Uses httpx to fetch macroeconomic data for the USA.  All methods
    fail-closed: network or parsing errors return None.
    """
    BASE_URL = "https://api.worldbank.org/v2/country/USA/indicator/"

    def fetch_indicator(self, indicator_code: str, per_page: int = 1) -> Optional[Dict[str, Any]]:
        """Fetch a World Bank indicator page (returns parsed JSON or None).

        GET {BASE_URL}{code}?format=json&per_page={per_page} with a
        12-second timeout. Returns the data list [metadata, records]
        or None on any error.
        """
        url = f"{self.BASE_URL}{indicator_code}?format=json&per_page={per_page}"
        try:
            with httpx.Client(timeout=12.0) as client:
                response = client.get(url)
                response.raise_for_status()
                data = response.json()
                if isinstance(data, list) and len(data) >= 2:
                    return data
                logger.warning("Unexpected World Bank response shape for %s", indicator_code)
                return None
        except Exception as exc:
            logger.debug("World Bank fetch failed for %s: %s", indicator_code, exc)
            return None

    def get_latest_value(self, indicator_code: str) -> Optional[float]:
        """Return the most recent non-null value for a World Bank indicator.

        Parses the JSON list [metadata, [ {date, value}... ]] and
        returns the newest non-null value as float, or None.
        """
        data = self.fetch_indicator(indicator_code)
        if not data or not isinstance(data, list) or len(data) < 2:
            return None
        records = data[1]
        if not isinstance(records, list):
            return None
        for rec in records:
            val = rec.get("value")
            if val is not None:
                try:
                    return float(val)
                except (TypeError, ValueError):
                    return None
        return None


# FundamentalAdapter

class FundamentalAdapter(DataProvider):
    """Fail-closed adapter providing fundamental and macro data.

    Aggregates verified-reachable free no-key sources (World Bank API for
    macro, Yahoo Finance via yfinance for equity fundamentals).  The
    ABC-required methods (get_ohlcv, get_ticker, get_orderbook) return
    empty/None stubs so this provider can be registered in the
    DataProviderManager.  The real surface is get_macro_series and
    get_equity_fundamentals.

    Priority: 5 (moderate — used for fundamental lookups, not primary
    market data).
    """

    def __init__(self, **kwargs):
        super().__init__(name="fundamentals", priority=5, **kwargs)
        self._wb_provider = WorldBankProvider()
        self._yahoo_provider: Optional[Any] = None

    @staticmethod
    def _unknown(symbol: str, indicator: str, source: str, error: str) -> FundamentalSnapshot:
        """Build a fail-closed UNKNOWN snapshot with value=MISSING."""
        return FundamentalSnapshot(
            symbol=symbol,
            indicator=indicator,
            value=MISSING,
            state="UNKNOWN",
            source=source,
            timestamp=None,
            error=error,
        )

    def _resolve_wb_code(self, indicator_name: str) -> Optional[str]:
        """Resolve an indicator name or FRED id to a World Bank code.

        Looks up by name field in ECONOMIC_INDICATORS_REGISTRY first,
        then by direct FRED id match.  Returns None if no WB proxy exists.
        """
        for indicator in ECONOMIC_INDICATORS_REGISTRY:
            if indicator.name == indicator_name:
                return FRED_TO_WORLDBANK.get(indicator.fred_series_id)
        return FRED_TO_WORLDBANK.get(indicator_name)

    def get_macro_series(
        self, indicator_name: str, symbol: str = ""
    ) -> FundamentalSnapshot:
        """Fetch the latest value for a macroeconomic indicator.

        Resolves the indicator (by name or FRED id) to a World Bank code
        and retrieves the latest value.  Returns a LIVE snapshot with
        the value, or an UNKNOWN snapshot with MISSING if no no-key
        source is available or the fetch fails.

        The ``symbol`` argument is accepted for caller-signature
        compatibility with Phase-5 callers that pass a pair symbol; it
        is intentionally ignored because macro indicators are region-level,
        not pair-level.
        """
        sym = symbol if symbol else indicator_name
        try:
            wb_code = self._resolve_wb_code(indicator_name)
            if wb_code is None:
                return self._unknown(
                    sym, indicator_name, "WorldBank",
                    "No no-key World Bank proxy for this FRED series",
                )
            value = self._wb_provider.get_latest_value(wb_code)
            if value is None:
                return self._unknown(
                    sym, indicator_name, "WorldBank",
                    "World Bank returned no non-null value",
                )
            self.mark_success()
            return FundamentalSnapshot(
                symbol=sym, indicator=indicator_name, value=value,
                state="LIVE", source="WorldBank", timestamp=None, error=None,
            )
        except Exception as exc:
            self.mark_error(str(exc))
            logger.warning("get_macro_series failed for %s: %s", indicator_name, exc)
            return self._unknown(sym, indicator_name, "fail", str(exc))

    def get_equity_fundamentals(self, symbol: str) -> FundamentalSnapshot:
        """Fetch fundamental data for an equity/ETF from Yahoo Finance.

        Delegates to YahooFinanceProvider.get_info. Returns LIVE with
        trailingPE, or UNKNOWN with MISSING if unavailable.
        """
        try:
            yahoo = self._get_yahoo_provider()
            info = asyncio.run(yahoo.get_info(symbol))
            if not info or not isinstance(info, dict):
                return self._unknown(symbol, "equity_fundamentals", "YahooFinance",
                                       "Empty or falsy info dict returned")
            value = info.get("trailingPE")
            if value is None:
                value = info.get("marketCap")
            if value is not None:
                self.mark_success()
                return FundamentalSnapshot(
                    symbol=symbol, indicator="equity_fundamentals",
                    value=float(value), state="LIVE", source="YahooFinance",
                    timestamp=None, error=None,
                )
            return self._unknown(symbol, "equity_fundamentals", "YahooFinance",
                                 "No trailingPE or marketCap in info dict")
        except Exception as exc:
            self.mark_error(str(exc))
            logger.warning("get_equity_fundamentals failed for %s: %s", symbol, exc)
            return self._unknown(symbol, "equity_fundamentals", "YahooFinance", str(exc))

    def _get_yahoo_provider(self) -> Any:
        """Lazily import and instantiate YahooFinanceProvider (reuse)."""
        if self._yahoo_provider is None:
            from quant_nanggroe.data.providers.yahoo import YahooFinanceProvider
            self._yahoo_provider = YahooFinanceProvider()
        return self._yahoo_provider

    # ── ABC stubs (fail-closed for market-data methods) ─────────────────

    async def get_ohlcv(
        self, symbol: str, timeframe = None, start = None, end = None, limit: int = 500
    ) -> List[Any]:
        """Not supported — fundamental adapter. Returns empty list."""
        return []

    async def get_ticker(self, symbol: str) -> Optional[Any]:
        """Not supported — fundamental adapter. Returns None."""
        return None

    async def get_orderbook(self, symbol: str, limit: int = 20) -> Optional[Any]:
        """Not supported — fundamental adapter. Returns None."""
        return None

    async def health_check(self) -> bool:
        """Check World Bank reachability via GDP indicator fetch."""
        try:
            value = self._wb_provider.get_latest_value("NY.GDP.MKTP.CD")
            self._is_available = value is not None
            if self._is_available:
                self.mark_success()
                return True
            self.mark_error("World Bank health check returned None")
            return False
        except Exception as exc:
            self._is_available = False
            self._last_error = str(exc)
            self.mark_error(str(exc))
            return False
# Backward-compat alias: canonical callers that import ``FundamentalDataAdapter``
# continue to work, but both names refer to the same class.
FundamentalDataAdapter = FundamentalAdapter


__all__ = [
    "FundamentalState",
    "MISSING",
    "FundamentalSnapshot",
    "FRED_TO_WORLDBANK",
    "WorldBankProvider",
    "FundamentalAdapter",
    "FundamentalDataAdapter",
]
