"""Canonical forex symbol normalization shared by evidence and risk gates.

Suffix stripping is delegated to :mod:`quant_nanggroe.utils.broker_symbols` so
the live connectors, the evidence layer and the risk gates share one grammar.
That grammar understands both dotted suffixes (``.vx``, ``.vcx``, ``.c``,
``.dm``) and unpunctuated ones (``m``, ``m2``, ``c``), with case preserved.
"""

from __future__ import annotations

from quant_nanggroe.engine.execution.broker_profiles import is_forex_pair
from quant_nanggroe.utils.broker_symbols import split_suffix


def normalize_fx_symbol(symbol: str) -> str:
    """Return the canonical ``BASE/QUOTE`` form for a forex symbol.

    Accepts the formats used by the data vendor, the live MT5 bridge, and
    QNA's own configuration: ``EURUSD=X``, ``EURUSD.vx``, ``EURUSDm``,
    ``EURUSD.c``, ``EUR/USD``, and lowercase variants.

    Crypto and index symbols are out of scope and raise ``ValueError`` rather
    than entering the forex runner under a misleading pair label.
    """
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("forex symbol must be a non-empty string")

    raw = symbol.strip()
    if raw.upper().endswith("=X"):
        raw = raw[:-2]

    separated = raw.replace("_", "/").replace("-", "/")
    if "/" in separated:
        parts = [part for part in separated.split("/") if part]
        if len(parts) != 2:
            raise ValueError(f"invalid forex symbol: {symbol!r}")
        base, quote = parts
        pair = f"{base.upper()}{quote.upper()}"
    else:
        stripped, _suffix = split_suffix(raw)
        letters = "".join(ch for ch in stripped if ch.isalpha()).upper()
        if len(letters) != 6:
            raise ValueError(f"invalid forex symbol: {symbol!r}")
        pair = letters

    if not is_forex_pair(pair):
        raise ValueError(f"invalid forex symbol: {symbol!r}")

    return f"{pair[:3]}/{pair[3:]}"
