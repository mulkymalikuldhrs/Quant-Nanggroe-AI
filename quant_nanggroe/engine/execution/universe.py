"""Universe builder: live tradeable pair set + spread + fundamental mapping.

Constructed from an :class:`MT5Broker` (or lazily connecting one) and produces:
  * the set of broker-native, canonical-ised tradeable pairs (``trade_mode >= 2``)
  * a per-pair live spread map (in points) — the spread-aware sizing input
  * a per-account pair mapping (documents the single-terminal constraint)
  * per-pair :class:`FundamentalSnapshot` lookups via the economic calendar

Fail-closed: when the broker is unreachable every method returns an empty
container or an ``UNKNOWN`` snapshot rather than fabricating data.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from quant_nanggroe.connectors.broker_base import BrokerConnector
from quant_nanggroe.data.providers.fundamental_adapter import (
    FundamentalAdapter,
    FundamentalSnapshot,
)
from quant_nanggroe.engine.execution.account_discovery import DiscoveredAccount
from quant_nanggroe.engine.execution.symbol_profile import (
    SymbolProfile,
    build_symbol_profile,
    populate_symbol_profile,
)
from quant_nanggroe.engine.fundamental.calendar import EconomicCalendar
from quant_nanggroe.utils.broker_symbols import canonical, is_forex_pair

logger = logging.getLogger(__name__)

__all__ = [
    "UniverseBuilder",
    "Universe",
    "build_universe",
]

#: Minimum trade_mode for a symbol to be considered tradeable (short-only or
#: better).  SHORT_ONLY=2, CLOSE_ONLY=3, FULL=4.
_MIN_TRADEABLE_MODE = 2


class UniverseBuilder:
    """Build the tradeable pair universe from a live MT5 broker connection.

    Parameters
    ----------
    mt5_broker:
        An already-connected connector (MT5X or legacy MT5), or ``None`` to
        build a lazy connection on first use.
    """

    def __init__(self, mt5_broker: Optional[BrokerConnector] = None) -> None:
        self._broker: Optional[BrokerConnector] = mt5_broker
        self._calendar: EconomicCalendar = EconomicCalendar()
        self._adapter: FundamentalAdapter = self._calendar.adapter

    # ------------------------------------------------------------------
    # Broker access (lazy)
    # ------------------------------------------------------------------
    def _ensure_broker(self) -> Optional[BrokerConnector]:
        """Return a connected broker, connecting lazily if needed.

        Returns ``None`` when the terminal is unreachable (fail-closed).
        """
        if self._broker is not None and self._broker.connected:
            return self._broker

        if self._broker is not None:
            # Broker exists but not connected — try to connect.
            try:
                self._broker.connect()
                return self._broker
            except (RuntimeError, Exception) as exc:
                logger.warning("UniverseBuilder: lazy connect failed: %s", exc)
                return None

        # No broker provided — attempt a fresh connection.
        from quant_nanggroe.connectors.mt5x_broker import create_mt5_connector

        fresh = create_mt5_connector()
        try:
            fresh.connect()
            self._broker = fresh
            return fresh
        except (RuntimeError, Exception) as exc:
            logger.warning("UniverseBuilder: no MT5 terminal reachable: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def available_pairs(self) -> List[str]:
        """Return canonical pair names for all genuinely tradeable symbols.

        A symbol is tradeable when its ``trade_mode >= 2`` (SHORT_ONLY or
        FULL).  Symbols that are disabled (``trade_mode == 0``) or
        close-only (``trade_mode == 1`` / LONG_ONLY) are excluded.

        Returns ``[]`` when no terminal is unreachable (fail-closed).
        """
        broker = self._ensure_broker()
        if broker is None:
            return []

        # The broker's snapshot stores (name, trade_mode) tuples.
        pairs: List[str] = []
        seen: set[str] = set()
        for key, avail in broker._available_symbols.items():
            # _available_symbols stores (name, trade_mode) tuples from MT5Broker.connect
            if isinstance(avail, tuple):
                sym_name, trade_mode = avail[0], avail[1]
            else:
                sym_name = getattr(avail, "name", getattr(avail, "Name", ""))
                trade_mode = getattr(avail, "trade_mode", 0)
            if trade_mode >= _MIN_TRADEABLE_MODE:
                can_name = canonical(sym_name)
                if can_name and is_forex_pair(can_name) and can_name not in seen:
                    seen.add(can_name)
                    pairs.append(can_name)
        return sorted(pairs)

    def per_account_universe(
        self, accounts: List[DiscoveredAccount]
    ) -> Dict[int, List[str]]:
        """Map each account login to its tradeable pair list.

        Documents the **single-terminal constraint**: MT5 exposes one running
        terminal at a time.  All discovered accounts that share a terminal
        inherit the *same* symbol snapshot.  Therefore every login maps to
        the same universe returned by :meth:`available_pairs`.

        When no terminal is reachable the result is an empty dict (fail-closed).
        """
        broker = self._ensure_broker()
        if broker is None:
            return {}

        universe = self.available_pairs()
        # All discovered accounts share one terminal's symbol snapshot.
        return {int(acct.login): list(universe) for acct in accounts if acct.login}

    def spread_map(self, symbols: Optional[List[str]] = None) -> Dict[str, float]:
        """Canonical pair -> live spread in **points**.

        Reads ``symbol_info_tick`` for each tradeable symbol and normalises
        the bid-ask difference by ``point``.  Symbols whose tick is missing or
        whose ``point`` is zero are silently skipped (fail-closed — no
        fabricated spread).

        ``symbols`` optionally restricts the map to canonical or broker-native
        names. Without it every tradeable symbol is quoted; on the MT5X
        subprocess backend that is one process per symbol, so callers that only
        need a watchlist should pass it.

        Returns ``{}`` when no terminal is reachable.
        """
        broker = self._ensure_broker()
        if broker is None:
            return {}

        wanted: Optional[set] = None
        if symbols is not None:
            wanted = set()
            for symbol in symbols:
                wanted.add(str(symbol))
                can_name = canonical(symbol)
                if can_name:
                    wanted.add(can_name)

        result: Dict[str, float] = {}
        for key, avail in broker._available_symbols.items():
            # Both connectors store (name, trade_mode) tuples.
            if isinstance(avail, tuple):
                sym_name, trade_mode = avail[0], avail[1]
            else:
                sym_name = getattr(avail, "name", getattr(avail, "Name", ""))
                trade_mode = getattr(avail, "trade_mode", 0)
            if trade_mode < _MIN_TRADEABLE_MODE:
                continue

            can = canonical(sym_name)
            if not is_forex_pair(can):
                continue
            if wanted is not None and sym_name not in wanted and can not in wanted:
                continue

            try:
                tick = broker.symbol_info_tick(sym_name)
                info = broker.symbol_info(sym_name)
            except Exception as exc:  # noqa: BLE001 - one bad symbol must not blank the map
                logger.debug("UniverseBuilder: symbol read failed for %s: %s", sym_name, exc)
                continue
            if tick is None or info is None:
                continue

            point = getattr(info, "point", None)
            if point is None or float(point) <= 0:
                continue

            if isinstance(tick, (tuple, list)):
                bid, ask = tick[0], tick[1]
            else:
                bid = getattr(tick, "bid", None)
                ask = getattr(tick, "ask", None)
            if bid is None or ask is None:
                continue

            spread_points = (float(ask) - float(bid)) / float(point)
            if spread_points < 0:
                continue

            can = canonical(sym_name)
            if can:
                result[can] = spread_points

        return result

    def fundamental_for_pair(
        self, canonical_pair: str
    ) -> FundamentalSnapshot:
        """Return a :class:`FundamentalSnapshot` for a canonical pair.

        Delegates to the ``FundamentalAdapter`` for the economic indicators
        relevant to this pair's currency regions:

        * **USD** pairs -> Unemployment Rate (WB SL.UEM.TOTL.ZS)
        * **EUR** pairs -> CPI YoY (WB FP.CPI.TOTL.ZG)
        * **GBP** pairs -> Unemployment Rate
        * **JPY** pairs -> CPI YoY
        * Other majors -> CPI YoY

        When no mapping exists or the adapter cannot resolve a value the
        returned snapshot has ``state == "UNKNOWN"`` and carries the
        :data:`MISSING` sentinel (fail-closed — never a fabricated figure).
        """
        base_currency = self._base_currency(canonical_pair)
        indicator = _PAIR_INDICATOR_MAP.get(base_currency)

        if indicator is None:
            # Fall back to USD's indicator (Unemployment Rate).
            indicator = _PAIR_INDICATOR_MAP.get("USD", "Unemployment Rate")

        snap = self._adapter.get_macro_series(indicator, symbol=canonical_pair)
        return FundamentalSnapshot(
            symbol=canonical_pair,
            indicator=snap.indicator,
            value=snap.value,
            state=snap.state,
            source=snap.source,
            error=snap.error,
            timestamp=snap.timestamp,
            metadata={
                "pair": canonical_pair,
                "base_currency": base_currency,
                **self._sanitize_metadata(snap.metadata),
            },
        )

    # ------------------------------------------------------------------
    # Phase-5 Universe API (noun-convention compatibility)
    # ------------------------------------------------------------------
    def symbols(self) -> List[str]:
        """All tradeable canonical pair names (fail-closed: ``[]`` if down)."""
        return self.available_pairs()

    def tradeable_symbols(self) -> List[str]:
        """Alias for :meth:`symbols` — names of tradeable pairs."""
        return self.available_pairs()

    def profile(self, canonical_pair: str) -> "SymbolProfile":
        """Return the :class:`SymbolProfile` for a canonical pair.

        Builds the profile on demand from the live terminal.  When the broker
        is unreachable or the symbol is absent, the returned profile has
        ``is_valid=False`` (fail-closed).
        """
        broker = self._ensure_broker()
        if broker is None:
            return SymbolProfile(name=canonical_pair, is_valid=False)
        # Resolve the canonical pair to a broker-native name, then build the
        # profile through the selected connector (MT5X or legacy MT5).
        broker_name = broker.resolve_symbol(canonical_pair)
        if broker_name is None:
            return SymbolProfile(name=canonical_pair, is_valid=False)
        return build_symbol_profile(broker, broker_name)

    def filter_tradeable(self) -> "UniverseBuilder":
        """Return a new builder whose pairs are all tradeable."""
        # The available_pairs() gate already enforces trade_mode >= MIN.
        filtered = UniverseBuilder(mt5_broker=self._broker)
        filtered._calendar = self._calendar
        filtered._adapter = self._adapter
        return filtered

    def enrich_with_fundamentals(
        self, adapter: Optional[FundamentalAdapter] = None
    ) -> "UniverseBuilder":
        """Attach a fundamental adapter for :meth:`fundamental_for_pair`.

        When ``adapter`` is ``None`` the builder's existing adapter (backed by
        the :class:`EconomicCalendar`) is retained.  This method is a
        configuration hook so callers can swap in a mock adapter in tests.
        """
        if adapter is not None:
            self._adapter = adapter
        return self


    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _base_currency(canonical_pair: str) -> str:
        """Extract the base (first) currency from a 6-letter pair."""
        if len(canonical_pair) >= 6:
            return canonical_pair[:3].upper()
        return "USD"

    @staticmethod
    def _sanitize_metadata(md: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Flatten metadata to ensure it is JSON-safe."""
        if not md:
            return {}
        safe: Dict[str, Any] = {}
        for k, v in md.items():
            if isinstance(v, (str, int, float, bool, type(None))):
                safe[k] = v
            else:
                safe[k] = str(v)
        return safe

#: Mapping from base currency to the economic indicator name (matches
#: ECONOMIC_INDICATORS_REGISTRY names that have no-key World Bank proxies
#: in FRED_TO_WORLDBANK).
_PAIR_INDICATOR_MAP: Dict[str, str] = {
    "USD": "Unemployment Rate",
    "EUR": "CPI YoY",
    "GBP": "Unemployment Rate",
    "JPY": "CPI YoY",
    "AUD": "CPI YoY",
    "CAD": "CPI YoY",
    "CHF": "CPI YoY",
    "NZD": "CPI YoY",
}


class _TickStub:
    """Minimal wrapper so the fallback path returns an object with .bid/.ask."""
    __slots__ = ("bid", "ask", "last", "volume")

    def __init__(self, bid, ask, last, volume):
        self.bid = bid
        self.ask = ask
        self.last = last
        self.volume = volume


# -- Compatibility aliases -------------------------------------------------------------

def build_universe(mt5_broker: Optional[BrokerConnector] = None) -> UniverseBuilder:
    """One-shot factory: build a :class:`UniverseBuilder` and return it."""
    return UniverseBuilder(mt5_broker)


# ``Universe`` is a thin alias retained for callers that use the
# noun-form naming convention (mirrors the ``execution/__init__.py`` contract).
Universe = UniverseBuilder
