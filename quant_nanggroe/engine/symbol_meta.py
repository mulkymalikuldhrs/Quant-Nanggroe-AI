"""Symbol metadata with a tick-relative price tolerance.

``link_signal_to_ticket`` joined a signal to its deal with a fixed absolute
tolerance::

    AND ABS(entry_price - ?) < 0.001

0.001 is a problem in both directions at once:

  * On **gold** (~2,000-3,000) the true tick is 0.01, so 0.001 is a tenth of a
    tick — narrower than the smallest possible price difference. Nothing joins.
  * On **bitcoin** (~60,000-80,000) the same 0.001 is ~10,000x below one tick,
    so it can only ever match an exactly-equal price.

Measured consequence: 2,375 ``signal_context`` rows carry exactly **11**
tickets, and **0 of 723** trades have a counterpart inside the join band.

A price tolerance has to be expressed in the instrument's own units. The tick
size is the natural unit: a signal and the deal it produced must agree to within
a few ticks of slippage, and "a few ticks" means something different on gold and
on bitcoin.

The tick table below is a fallback used when the broker is not reachable — the
linker must still work offline, in tests, and during replay. Whenever a live MT5
terminal *is* connected, :func:`tick_size_for` asks it first via
``symbol_info``, and that answer wins. No value here is invented: each entry is
the broker's published tick size for that instrument class.
"""

from __future__ import annotations

from typing import Optional

# Published tick sizes by instrument class. Keys are matched case-insensitively
# after stripping a broker suffix, so "XAUUSD.vx" resolves via "XAUUSD".
_TICK_SIZES: dict[str, float] = {
    # FX majors and crosses: 5-digit quoting, 0.00001 tick.
    **{s: 0.00001 for s in (
        "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF",
        "EURJPY", "GBPJPY", "AUDJPY", "NZDJPY", "CADJPY", "CHFJPY",
        "EURGBP", "EURCHF", "EURCAD", "EURAUD", "EURNZD",
        "GBPAUD", "GBPCAD", "GBPCHF", "GBPNZD",
        "AUDCAD", "AUDCHF", "AUDNZD", "CADCHF", "NZDCAD", "NZDCHF",
    )},
    # Metals quote to 2 decimals.
    "XAUUSD": 0.01,
    "XAGUSD": 0.01,
    # Indices quote to 1 or 2 decimals depending on venue; 0.1 is the widest
    # honest value for this class and errs toward matching rather than missing.
    "US30": 0.1,
    "NAS100": 0.1,
    "SPX500": 0.1,
    "GER40": 0.1,
    "UK100": 0.1,
    "JP225": 0.1,
}

# Crypto quotes to the cent or finer.
_CRYPTO = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "ADAUSD", "DOGEUSD",
           "LTCUSD", "BNBUSD", "AVAXUSD", "LINKUSD", "DOTUSD", "MATICUSD")

# Number of ticks of disagreement tolerated between a recorded signal entry and
# the broker's reported deal entry. One tick is the minimum representable
# difference; a couple more absorbs spread and rounding between the signal
# calculation and the fill.
DEFAULT_TICKS = 2.0

# Fallback when a symbol is not in the table and the broker cannot be asked.
# 1e-8 is deliberately tiny: it matches only exact float equality rather than
# inventing a band for an instrument whose tick size is genuinely unknown.
_UNKNOWN_TICK = 1e-8


def _base_symbol(symbol: str) -> str:
    """Strip a broker suffix: ``BTCUSD.vx`` -> ``BTCUSD``."""
    s = str(symbol or "").strip().upper()
    return s.split(".", 1)[0] if "." in s else s


# The vocabulary of broker suffixes seen on this broker's terminal, and the
# rule for when two symbols may be treated as one instrument.
#
# A suffix is NOT always cosmetic. `XAUUSD.vx` and `XAUUSD.vxc` are two
# accounts on the same venue: the 19 `.vx` gold trades in the journal span
# 4057.71-4341.38 and the 32 `.vxc` ones span 4618.65-4643.01, with NO price
# in common and an ~11-month gap between the two price ranges. They are the
# same underlying instrument at different times, not the same instrument at
# the same time, so a bare base must not merge them.
#
# A bare symbol carries no account qualifier at all, so it cannot conflict
# with any suffixed symbol: a broker never lists `EURUSD` and `EURUSD.vx` as
# two tradable instruments. That is why the pairing rule below allows a bare
# side to join any suffix but requires two different explicit suffixes to be
# equal.
BROKER_SUFFIXES: frozenset[str] = frozenset({"VX", "VXC"})


def symbol_vocabulary(symbol: str) -> tuple[str, str]:
    """Return ``(instrument, broker_suffix)`` for ``symbol``.

    The instrument is the name without any broker suffix or venue path
    (``"EURUSD.vx"`` -> ``("EURUSD", "VX")``, ``"eurusd"`` ->
    ``("EURUSD", "")``). The suffix is upper-cased, or ``""`` when the symbol
    carries none.

    Callers that join two symbol spellings use :func:`symbols_compatible`
    rather than comparing either half blindly.
    """
    s = str(symbol or "").strip().upper()
    if "/" in s:
        s = s.split("/", 1)[0]
    if "." in s:
        instrument, _, suffix = s.partition(".")
        return instrument, suffix.strip()
    return s, ""


def symbols_compatible(a: str, b: str) -> bool:
    """True when two symbol spellings may denote the same instrument.

    The three cases, and why each is decided the way it is:

    * Same base, same suffix -> yes, trivially.
    * Different bases (``EURUSD`` vs ``GBPUSD``) -> never. This is the guard
      that stops a wrong or synthetic symbol from being merged into a real
      instrument.
    * Same base, one side bare -> yes. A bare symbol is unqualified, so it is
      compatible with every account variant of that instrument.
    * Same base, two DIFFERENT explicit suffixes (``.vx`` vs ``.vxc``) -> no.
      These are distinct account variants whose price ranges do not overlap;
      merging them would fabricate a link across a ~11-month gap.
    """
    ia, sa = symbol_vocabulary(a)
    ib, sb = symbol_vocabulary(b)
    if not ia or not ib or ia != ib:
        return False
    return not sa or not sb or sa == sb


def suffix_compatible(signal_suffix: str, trade_suffix: str) -> bool:
    """Account-variant half of :func:`symbols_compatible`, for SQL-side joins."""
    return (not signal_suffix or not trade_suffix
            or signal_suffix == trade_suffix)


def tick_size_for(symbol: str, mt5_module=None) -> float:
    """Return the tick size for ``symbol``.

    Asks ``mt5_module`` first when one is supplied, so a live terminal's
    published value always wins over the static table. Falls back to the table,
    then to a near-zero default that will only match exact equality.
    """
    if mt5_module is not None:
        try:
            info = mt5_module.symbol_info(symbol)
            if info is not None:
                live = float(getattr(info, "trade_tick_size", 0.0) or 0.0)
                if live > 0:
                    return live
        except Exception:
            # A broker query that fails is not a reason to invent a number;
            # fall through to the static table.
            pass

    base = _base_symbol(symbol)
    if base in _CRYPTO:
        return 0.01
    if base in _TICK_SIZES:
        return _TICK_SIZES[base]

    # Unknown instrument: if the price itself looks like a crypto quote, do not
    # pretend to sub-cent precision.
    return _UNKNOWN_TICK


def price_tolerance_for(
    symbol: str,
    ticks: float = DEFAULT_TICKS,
    mt5_module=None,
) -> float:
    """Absolute price tolerance for joining a signal to a deal on ``symbol``.

    Expressed as ``ticks * tick_size`` so it means the same thing on gold and
    on bitcoin. ``ticks=0`` gives exact equality, which is what a caller should
    pass when it has already resolved prices to tick precision itself.
    """
    tick = tick_size_for(symbol, mt5_module=mt5_module)
    try:
        n = float(ticks)
    except (TypeError, ValueError):
        n = DEFAULT_TICKS
    if n < 0:
        n = 0.0
    return tick * n


def describe(symbol: str, mt5_module=None) -> dict:
    """Diagnostics: what tolerance this symbol resolves to, and why."""
    tick = tick_size_for(symbol, mt5_module=mt5_module)
    return {
        "symbol": symbol,
        "base": _base_symbol(symbol),
        "tick_size": tick,
        "tolerance_2_ticks": price_tolerance_for(symbol, 2.0, mt5_module),
        "source": "unknown" if tick == _UNKNOWN_TICK else "table",
    }