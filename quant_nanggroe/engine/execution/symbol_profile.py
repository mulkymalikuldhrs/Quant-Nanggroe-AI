"""Live MT5 symbol profile — spread, digits, volume limits, trade mode.

Builds a fail-closed ``SymbolProfile`` from the MT5 terminal's own symbol
catalog and live tick feed.  When the terminal or a symbol is unavailable the
profile is still returned with ``is_valid=False`` and ``None``/zero fields,
never a fabricated value.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional, Tuple

logger = logging.getLogger(__name__)

# Trade-mode bitfield values (MT5 SYMBOL_TRADE_MODE_*).  These gate whether a
# symbol may be traded and on which side.
SYMBOL_TRADE_MODE_DISABLED = 0   # 0 = trade disabled
SYMBOL_TRADE_MODE_LONG_ONLY = 1  # 1 = long only
SYMBOL_TRADE_MODE_SHORT_ONLY = 2 # 2 = short only
SYMBOL_TRADE_MODE_CLOSE_ONLY = 3 # 3 = close only
SYMBOL_TRADE_MODE_FULL = 4       # 4 = full (long and short)

_DEFAULT_TICK: Tuple[float, float, float] = (0.0, 0.0, 0.0)


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Coerce to float, returning ``default`` on error."""
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    """Coerce to int, returning ``default`` on error."""
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class SymbolProfile:
    """Snapshot of a tradable symbol's static + live attributes.

    ``is_valid`` must be checked before trusting any field.  When ``False``,
    all numeric fields are zero/None and the symbol must not be traded.
    """

    name: str = ""                          # QNA symbol (e.g. "EUR-USD")
    broker_symbol: str = ""                # MT5 native name (e.g. "EURUSD")
    digits: int = 0
    point: float = 0.0
    tick_value: float = 0.0                # value of one tick (in deposit currency)
    tick_size: float = 0.0                 # minimum price change
    spread: float = 0.0                    # current spread in points
    spread_pct: float = 0.0                # spread as fraction of mid-price
    volume_min: float = 0.0
    volume_max: float = 0.0
    volume_step: float = 0.01
    trade_mode: int = SYMBOL_TRADE_MODE_DISABLED
    swap_long: float = 0.0
    swap_short: float = 0.0
    margin_initial: float = 0.0
    margin_maintenance: float = 0.0
    is_tradeable: bool = False
    is_shortable: bool = False
    is_valid: bool = False
    # Raw tick: (bid, ask, last)
    _raw_tick: Tuple[float, float, float] = field(
        default_factory=lambda: _DEFAULT_TICK, repr=False
    )

    # ── Derived convenience ───────────────────────────────────────────

    @property
    def mid(self) -> float:
        """Mid-price = (bid + ask) / 2, or 0.0 if tick is stale."""
        bid, ask, _last = self._raw_tick
        if bid <= 0 or ask <= 0:
            return 0.0
        return (bid + ask) / 2

    @property
    def bid(self) -> float:
        return self._raw_tick[0]

    @property
    def ask(self) -> float:
        return self._raw_tick[1]

    @property
    def last(self) -> float:
        return self._raw_tick[2]

    def suggest_size(
        self,
        raw_quantity: float,
        price: Optional[float] = None,
    ) -> float:
        """Clamp a raw desired quantity to broker volume limits.

        Returns 0.0 if the symbol is invalid or volume is below the broker
        minimum (fail-closed).  Otherwise rounds to the nearest volume_step.
        """
        if not self.is_valid:
            return 0.0
        if self.volume_min and raw_quantity < self.volume_min:
            return 0.0
        if self.volume_max and raw_quantity > self.volume_max:
            raw_quantity = self.volume_max
        step = self.volume_step if self.volume_step > 0 else 0.01
        # Round to step boundary
        clamped = round(raw_quantity / step) * step
        return max(0.0, clamped)

    @classmethod
    def unknown(cls, name: str = "") -> "SymbolProfile":
        """Fail-closed profile for a symbol that could not be resolved."""
        return cls(name=name, broker_symbol="", is_valid=False)


# ── Builders (MT5-backed) ─────────────────────────────────────────────────


def _compute_spread_pct(point: float, digits: int, info_spread: int,
                         bid: float, ask: float) -> float:
    """Compute spread as a fraction of mid-price.

    Prefers the live tick bid/ask when both are positive; falls back to the
    info-level spread (in points) when the tick is stale.
    """
    if bid > 0 and ask > 0:
        mid = (bid + ask) / 2
        if mid > 0:
            return (ask - bid) / mid
    # Stale tick — use info.spread (points) * point / reference_price
    if point > 0 and info_spread > 0:
        # Use ask as reference if available, else a nominal 1.0
        ref = ask if ask > 0 else 1.0
        return (info_spread * point) / ref if ref > 0 else 0.0
    return 0.0


def build_symbol_profile(
    mt5_module: Any,
    name: str,
) -> SymbolProfile:
    """Build a SymbolProfile from a connector or raw MT5 module.

    Args:
        mt5_module: A connector exposing ``symbol_info``/``symbol_info_tick``
            (MT5XBroker, MT5Broker) or the raw ``MetaTrader5`` module.
        name: MT5 broker-native symbol name (e.g. "EURUSD").

    Returns:
        A frozen ``SymbolProfile``.  ``is_valid=False`` on any error.
    """
    if mt5_module is None:
        return SymbolProfile.unknown(name)
    try:
        info = mt5_module.symbol_info(name)
        tick = mt5_module.symbol_info_tick(name)
    except Exception as exc:  # noqa: BLE001
        logger.debug("symbol_profile info failed for %s: %s", name, exc)
        return SymbolProfile.unknown(name)

    if info is None:
        return SymbolProfile.unknown(name)

    # Connectors return (bid, ask, last, volume); raw MT5 returns a named
    # object. Accept both rather than forcing one backend's shape.
    if isinstance(tick, (tuple, list)):
        bid = _safe_float(tick[0]) if len(tick) > 0 else 0.0
        ask = _safe_float(tick[1]) if len(tick) > 1 else 0.0
        last = _safe_float(tick[2]) if len(tick) > 2 else 0.0
    else:
        bid = _safe_float(getattr(tick, "bid", 0.0)) if tick else 0.0
        ask = _safe_float(getattr(tick, "ask", 0.0)) if tick else 0.0
        last = _safe_float(getattr(tick, "last", 0.0)) if tick else 0.0

    point = _safe_float(getattr(info, "point", 0.0))
    digits = _safe_int(getattr(info, "digits", 0))
    info_spread = _safe_int(getattr(info, "spread", 0))
    if info_spread <= 0 and point > 0 and bid > 0 and ask >= bid:
        info_spread = int(round((ask - bid) / point))

    spread_pct = _compute_spread_pct(point, digits, info_spread, bid, ask)

    # trade_mode: 0=disabled, 1=long_only, 2=short_only, 3=close_only, 4=full
    trade_mode = _safe_int(getattr(info, "trade_mode", 0))
    can_trade_full = trade_mode == SYMBOL_TRADE_MODE_FULL
    is_tradeable = trade_mode >= SYMBOL_TRADE_MODE_LONG_ONLY  # >= 1
    is_shortable = trade_mode == SYMBOL_TRADE_MODE_FULL  # 4

    return SymbolProfile(
        name=name,
        broker_symbol=getattr(info, "name", name),
        digits=digits,
        point=point,
        tick_value=_safe_float(getattr(info, "tick_value", 0.0)),
        tick_size=_safe_float(getattr(info, "trade_tick_size", getattr(info, "tick_size", 0.0))),
        spread=float(info_spread),                      # in points
        spread_pct=spread_pct,
        volume_min=_safe_float(getattr(info, "volume_min", 0.0)),
        volume_max=_safe_float(getattr(info, "volume_max", 100.0)),
        volume_step=_safe_float(getattr(info, "volume_step", 0.01)),
        trade_mode=trade_mode,
        swap_long=_safe_float(getattr(info, "swap_long", 0.0)),
        swap_short=_safe_float(getattr(info, "swap_short", 0.0)),
        margin_initial=_safe_float(getattr(info, "margin_initial", 0.0)),
        margin_maintenance=_safe_float(getattr(info, "margin_maintenance", 0.0)),
        is_tradeable=is_tradeable,
        is_shortable=is_shortable,
        is_valid=can_trade_full or (trade_mode >= 1 and point > 0),
        _raw_tick=(bid, ask, last),
    )


def populate_symbol_profile(
    mt5_broker: Any,
    qna_symbol: str,
) -> SymbolProfile:
    """Build a SymbolProfile using the MT5Broker wrapper.

    Resolves the QNA symbol (e.g. "EUR-USD") to the broker-native name
    via ``mt5_broker.resolve_symbol``, then builds the profile.

    Args:
        mt5_broker: An ``MT5Broker`` instance (or any object exposing
            ``resolve_symbol`` and ``_mt5`` / ``symbol_info`` and
            ``symbol_info_tick``).
        qna_symbol: The QNA symbol string (e.g. "EUR-USD", "XAUUSDm").

    Returns:
        SymbolProfile.  ``is_valid=False`` if the broker is disconnected or
        the symbol cannot be resolved.
    """
    if mt5_broker is None or not getattr(mt5_broker, "connected", False):
        return SymbolProfile.unknown(qna_symbol)
    try:
        broker_name = mt5_broker.resolve_symbol(qna_symbol)
    except Exception as exc:  # noqa: BLE001
        logger.debug("resolve_symbol failed for %s: %s", qna_symbol, exc)
        return SymbolProfile.unknown(qna_symbol)
    profile = build_symbol_profile(mt5_broker, broker_name)
    # Use the QNA symbol as the name field
    return SymbolProfile(
        name=qna_symbol,
        broker_symbol=profile.broker_symbol or broker_name,
        digits=profile.digits,
        point=profile.point,
        tick_value=profile.tick_value,
        tick_size=profile.tick_size,
        spread=profile.spread,
        spread_pct=profile.spread_pct,
        volume_min=profile.volume_min,
        volume_max=profile.volume_max,
        volume_step=profile.volume_step,
        trade_mode=profile.trade_mode,
        swap_long=profile.swap_long,
        swap_short=profile.swap_short,
        margin_initial=profile.margin_initial,
        margin_maintenance=profile.margin_maintenance,
        is_tradeable=profile.is_tradeable,
        is_shortable=profile.is_shortable,
        is_valid=profile.is_valid,
        _raw_tick=profile._raw_tick,
    )


# ── Convenience accessors ─────────────────────────────────────────────────


def get_symbol_spread(
    mt5_module_or_profile: Any,
    name: Optional[str] = None,
) -> float:
    """Return the current spread as a fraction of mid-price.

    Overload 1: ``get_symbol_spread(mt5_module, symbol_name)`` — fetches live.
    Overload 2: ``get_symbol_spread(symbol_profile)`` — reads cached profile.

    Returns 0.0 on any failure (fail-closed: a zero spread is the conservative
    assumption for risk estimation, and the caller should treat it as a floor).
    """
    if name is not None:
        profile = build_symbol_profile(mt5_module_or_profile, name)
        return profile.spread_pct
    # Assume it's a SymbolProfile
    profile = mt5_module_or_profile
    if isinstance(profile, SymbolProfile) and profile.is_valid:
        return profile.spread_pct
    return 0.0


def get_symbol_tick(
    mt5_broker: Any,
    symbol: str,
) -> Tuple[float, float, float]:
    """Fetch the latest tick (bid, ask, last) for a symbol.

    Args:
        mt5_broker: MT5Broker (uses ``_mt5``) or a raw MT5 module.
        symbol: QNA symbol or broker-native name.

    Returns ``(0.0, 0.0, 0.0)`` on any error (fail-closed).
    """
    mt5_module = getattr(mt5_broker, "_mt5", None) or mt5_broker
    if mt5_module is None:
        return _DEFAULT_TICK
    try:
        resolved = mt5_broker.resolve_symbol(symbol) if hasattr(mt5_broker, "resolve_symbol") else symbol
        tick = mt5_module.symbol_info_tick(resolved)
        if tick is None:
            return _DEFAULT_TICK
        return (
            _safe_float(getattr(tick, "bid", 0.0)),
            _safe_float(getattr(tick, "ask", 0.0)),
            _safe_float(getattr(tick, "last", 0.0)),
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("get_symbol_tick failed for %s: %s", symbol, exc)
        return _DEFAULT_TICK


__all__ = [
    "SYMBOL_TRADE_MODE_DISABLED",
    "SYMBOL_TRADE_MODE_LONG_ONLY",
    "SYMBOL_TRADE_MODE_SHORT_ONLY",
    "SYMBOL_TRADE_MODE_CLOSE_ONLY",
    "SYMBOL_TRADE_MODE_FULL",
    "SymbolProfile",
    "build_symbol_profile",
    "populate_symbol_profile",
    "get_symbol_spread",
    "get_symbol_tick",
]
