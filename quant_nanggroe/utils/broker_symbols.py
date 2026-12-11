"""Detect which broker symbol suffix this terminal actually uses.

## The problem

The same pair is a different string on every broker. `EURUSD` on one terminal,
`EURUSD.vx` on Valetax, `EURUSDm` on an ECN, `EURUSD.pro` on an MT5 prop firm.
A strategy written against `EURUSD` either silently trades nothing or silently
trades the wrong instrument, and both look identical in the log.

## Suffixes are not only letters

The unpunctuated-suffix rule has to recognise that brokers append digits too.
`XAUUSDm2`, `EURUSDm5`, names ending `c2` or `2c`, `mx`, `raw2` are all real,
and a letters-only rule leaves every one of them wrong in the same direction:
`canonical('XAUUSDm2')` returns `XAUUSDM2`, a string no terminal hosts. The
digits are the only part the letters-only rule cannot see, so the rule is
widened to a tail of lowercase letters and digits — with the pair still
required to be exactly six uppercase letters.

The tail must contain at least one lowercase letter. That is the line between
recognising `m2` and inventing things: the MetaQuotes demo terminal hosts the
genuine index `TECHDE30`, so a purely numeric tail is an index name rather than
a suffix, and splitting it would manufacture the nonexistent pair `TECHDE`.
Those stay UNRESOLVED.

## What already exists, and why this module is not a replacement

`connectors/mt5_broker.py::resolve_symbol` already resolves a canonical symbol
against the terminal's own symbol list, probing suffix variants and preferring
the highest `trade_mode`. That resolution is correct and this module does not
replace it — the broker's answer is always authoritative, because it is the only
thing that has actually spoken to the terminal.

What was missing is everything around it:

* **Visibility.** A wrong or absent suffix showed up only as "no fills". There
  was no way to ask "what does this terminal actually call EURUSD?".
* **Caching.** `_available_symbols` is rebuilt on every `connect()`. Between
  reconnects there was no snapshot to compare against, so a broker that
  *changed* its suffix mid-session was indistinguishable from one that never
  had it.
* **Per-pair reporting.** Resolution worked per call. There was no summary
  saying "11 of 12 pairs resolved, and here is the one that did not" — which is
  the form an operator can act on.

## Fail-closed

An unresolved symbol resolves to the canonical name and is reported as
UNRESOLVED, never quietly treated as resolved. A suffix guess that is wrong
produces orders against an instrument the operator did not intend, so this
module reports its confidence rather than asserting it.

The suffix table here is a fallback for building a probe list, not an answer.
The terminal's own symbol list always wins, and where the two disagree the
terminal is believed.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

logger = logging.getLogger(__name__)


#: Suffixes commonly appended by brokers. Used ONLY to build the candidate probe
#: list when the terminal has not yet reported its symbol list — never to decide
#: a resolution on its own. The terminal's own list is authoritative.
COMMON_SUFFIXES = (
    "",          # plain: EURUSD
    "m",         # ECN micro: EURUSDm
    "m2",        # digit-bearing micro tier: EURUSDm2
    "m5",        # digit-bearing micro tier: EURUSDm5
    ".m",        # MT5 style micro: EURUSD.m
    ".m2",       # prop-firm / MT5 micro with a tier digit: EURUSD.m2
    ".m5",       # common prop-firm micro tier: EURUSD.m5
    ".pro",      # prop firm: EURUSD.pro
    ".raw",      # raw spread account: EURUSD.raw
    ".vx",       # Valetax: EURUSD.vx
    ".vcx",      # Valetax cent/ECN tier: EURUSD.vcx
    ".c",        # Exness cent: EURUSD.c
    ".dm",       # Exness demo: EURUSD.dm
    ".ecn",      # some ECNs
    ".suf",      # suffix-marked variants
    "r",         # some MT5 brokers append r
    "_r",
)

#: A trailing run of lowercase letters — or of lowercase letters AND digits —
#: after a 6-letter pair belongs to the BROKER'S suffix, not to the pair.
#:
#: Letters alone are not the whole story. Brokers also append digit-bearing
#: suffixes (`m2`, `m5`, `c2`, `2c`, `raw2`, `mx`): under a letters-only rule
#: `XAUUSDm2` canonicalises to `XAUUSDM2` and `split_suffix` reports no suffix
#: at all. That is the identical failure mode as `EURUSDm` → `EURUSDM` — a
#: different, untradeable string, with a strategy written against `XAUUSD`
#: silently stopping resolution — just reached by a different route, because the
#: letters are still there and only the digits escape the rule.
#:
#: The tail must contain AT LEAST ONE lowercase letter, and the six uppercase
#: pair is required. Both halves earn their keep:
#:
#: * Six uppercase letters are what distinguish a pair from a suffix; relaxing
#:   that is how `US30` and `EURUSD` start merging.
#: * Requiring a letter keeps digit-only tails unresolved. They are genuinely
#:   ambiguous: the MetaQuotes demo terminal (login 113901763, server
#:   MetaQuotes-Demo, 12306 symbols) hosts the real index `TECHDE30`, and
#:   reading `30` as a suffix would invent the pair `TECHDE` — a pair that
#:   exists nowhere. A digit-only tail is left UNRESOLVED rather than guessed,
#:   which is what this module promises everywhere else.
#:
#: Note `USTECH100M` is untouched for the same reason: its tail is uppercase,
#: so neither this rule nor the old one claims it.
_TRAILING_SUFFIX = re.compile(r"^[A-Z]{6}[a-z0-9]*[a-z][a-z0-9]*$")

#: A canonical pair is exactly six uppercase letters.
_CANONICAL = re.compile(r"^[A-Z]{6}$")

#: ISO-style currency codes plus the precious metals MT5 brokers quote as FX.
#: Deliberately excludes crypto (BTC/ETH), indices (US30/NAS100) and energy.
FOREX_CURRENCIES = frozenset(
    {
        "AED", "ARS", "AUD", "BDT", "BGN", "BHD", "BRL", "CAD", "CHF",
        "CLP", "CNH", "CNY", "COP", "CZK", "DKK", "EGP", "EUR", "GBP",
        "GHS", "HKD", "HUF", "IDR", "ILS", "INR", "ISK", "JOD", "JPY",
        "KES", "KRW", "KWD", "LKR", "MAD", "MUR", "MXN", "MYR", "NGN",
        "NOK", "NZD", "OMR", "PEN", "PHP", "PKR", "PLN", "QAR", "RON",
        "RUB", "SAR", "SEK", "SGD", "THB", "TRY", "TWD", "UAH", "USD",
        "VND", "ZAR", "ZMW",
        # Precious metals quoted as FX pairs by MT5 brokers.
        "XAG", "XAU", "XPD", "XPT",
    }
)


def is_forex_pair(pair: str) -> bool:
    """True when ``pair`` is a six-letter FX or precious-metal pair.

    Crypto (``BTCUSD``), indices (``US30``) and malformed strings return
    ``False``. The check is pair-shape plus known currency/metal codes, not a
    whitelist of broker names.
    """
    value = str(pair or "").strip().upper()
    if not _CANONICAL.match(value):
        return False
    base, quote = value[:3], value[3:]
    return (
        base != quote
        and base in FOREX_CURRENCIES
        and quote in FOREX_CURRENCIES
    )


def forex_pair(pair: str) -> Optional[str]:
    """Return the canonical pair when it is in forex scope, else ``None``."""
    value = str(pair or "").strip().upper()
    return value if is_forex_pair(value) else None


def canonical(symbol: str) -> str:
    """The bare 6-letter pair.

    'EUR-USD.vx' -> 'EURUSD', 'EURUSD.vx' -> 'EURUSD', 'EURUSDm' -> 'EURUSD'.
    """
    base = symbol.replace("-", "").split(".", 1)[0]
    if _TRAILING_SUFFIX.match(base):
        return base[:6]
    return base.upper()


def split_suffix(symbol: str) -> tuple[str, str]:
    """('EURUSD', 'vx') for 'EURUSD.vx'; ('EURUSD', 'm') for 'EURUSDm'.

    Split on the LAST dot only, and keep the extension's case: Valetax uses
    lowercase `.vx` and `.upper()` there breaks `symbol_select`.
    """
    s = symbol.replace("-", "")
    if "." in s:
        base, ext = s.rsplit(".", 1)
        return base.upper(), ext
    # No dot: a trailing run of lowercase letters and digits after six
    # uppercase letters is still a suffix, just an unpunctuated one.
    if _TRAILING_SUFFIX.match(s):
        return s[:6], s[6:]
    return s.upper(), ""


def is_canonical(symbol: str) -> bool:
    """True when the string is already a bare 6-letter pair."""
    return bool(_CANONICAL.match(canonical(symbol)))


def discover_suffixes(available: Iterable[str]) -> dict[str, int]:
    """Suffix -> how many symbols use it, from the terminal's own symbol list.

    This is measurement, not inference: every count comes from a name the
    terminal reported. A suffix that appears on 40 symbols is this broker's
    convention; one that appears once is probably a single exotic instrument.
    """
    counts: dict[str, int] = {}
    for name in available:
        if not name or "." not in name:
            continue
        _, ext = split_suffix(name)
        if ext:
            counts[ext] = counts.get(ext, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def dominant_suffix(available: Iterable[str]) -> Optional[str]:
    """The suffix this broker uses most, or None when it uses none.

    Ties break alphabetically so the answer is stable across calls — a
    non-deterministic "dominant" suffix would make the reported value useless
    for spotting a change.
    """
    counts = discover_suffixes(available)
    if not counts:
        return None
    best = max(counts.values())
    winners = sorted(ext for ext, n in counts.items() if n == best)
    return winners[0]


@dataclass(frozen=True)
class SymbolResolution:
    """One pair's answer, with the evidence behind it."""

    canonical: str
    resolved: str
    suffix: str
    resolved_ok: bool
    source: str          # "terminal" | "fallback" | "unresolved"
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical": self.canonical,
            "resolved": self.resolved,
            "suffix": self.suffix,
            "resolved_ok": self.resolved_ok,
            "source": self.source,
            "detail": self.detail,
        }


@dataclass
class BrokerSymbolMap:
    """What this terminal calls the pairs, and how sure we are.

    `available` is the terminal's own symbol list — the only ground truth here.
    `trade_modes` is optional per-symbol trade_mode, used to report whether a
    resolved symbol is actually tradable (a broker can host EURUSD.vx and
    disable it).
    """

    server: str = ""
    login: Optional[int] = None
    available: dict[str, str] = field(default_factory=dict)
    trade_modes: dict[str, int] = field(default_factory=dict)
    measured_at: str = ""

    @property
    def suffixes(self) -> dict[str, int]:
        return discover_suffixes(self.available.values())

    @property
    def dominant_suffix(self) -> Optional[str]:
        return dominant_suffix(self.available.values())

    def resolve(self, symbol: str) -> SymbolResolution:
        """Resolve one pair against this terminal's measured symbol list.

        Mirrors `MT5Broker.resolve_symbol`'s candidate order so the two cannot
        disagree: exact, dash-stripped, base, then base+suffix probes derived
        from what this terminal actually hosts. Prefers higher trade_mode,
        because a DISABLED symbol (0) is not a usable answer.
        """
        base = canonical(symbol)
        available = self.available
        suffixes = set(self.suffixes)

        candidates = [symbol, symbol.replace("-", ""), base]
        candidates.extend(base + "." + s for s in sorted(suffixes))
        candidates.extend(base + s for s in COMMON_SUFFIXES if s)
        candidates.append(base)

        best_full: Optional[str] = None
        best_any: Optional[str] = None
        for cand in candidates:
            hit = available.get(cand.lower())
            if hit is None:
                continue
            name = hit if isinstance(hit, str) else hit[0]
            # Look up by the LOWERCASED key. `trade_modes` is stored
            # lowercased; `name` is the terminal's original casing. Using
            # `name` here would always miss and fall to the default of 4,
            # silently promoting a DISABLED symbol to FULL.
            mode = self.trade_modes.get(name.lower(), 4)
            if mode == 0:
                continue  # DISABLED — never a resolution
            if mode >= 3 and best_full is None:
                best_full = name
            if best_any is None:
                best_any = name

        resolved = best_full or best_any
        if resolved:
            _, suffix = split_suffix(resolved)
            return SymbolResolution(
                canonical=base,
                resolved=resolved,
                suffix=suffix,
                resolved_ok=True,
                source="terminal",
                detail=(
                    f"{base} is hosted by this terminal as {resolved}"
                    + (f" (suffix .{suffix})" if suffix else " (no suffix)")
                ),
            )

        return SymbolResolution(
            canonical=base,
            resolved=base,
            suffix="",
            resolved_ok=False,
            source="unresolved",
            detail=(
                f"{base}: not present in this terminal's symbol list of "
                f"{len(available)} symbols. It will not trade — the suffix is "
                f"unknown, not guessed."
            ),
        )

    def resolve_all(self, symbols: Iterable[str]) -> list[SymbolResolution]:
        return [self.resolve(s) for s in symbols]

    def report(self, symbols: Iterable[str]) -> dict[str, Any]:
        """The actionable summary: how many resolved, and which did not."""
        resolutions = self.resolve_all(symbols)
        ok = [r for r in resolutions if r.resolved_ok]
        bad = [r for r in resolutions if not r.resolved_ok]
        return {
            "server": self.server,
            "login": self.login,
            "measured_at": self.measured_at,
            "available_symbol_count": len(self.available),
            "detected_suffixes": self.suffixes,
            "dominant_suffix": self.dominant_suffix,
            "total": len(resolutions),
            "resolved": len(ok),
            "unresolved": len(bad),
            "unresolved_pairs": [r.canonical for r in bad],
            "resolutions": [r.to_dict() for r in resolutions],
        }

    @classmethod
    def from_terminal(
        cls,
        names: Iterable[str],
        *,
        server: str = "",
        login: Optional[int] = None,
        trade_modes: Optional[dict[str, int]] = None,
        measured_at: str = "",
    ) -> "BrokerSymbolMap":
        """Build from a terminal-reported symbol list.

        `trade_modes` is optional. When absent, a symbol is assumed tradable —
        which is the same assumption the broker's own resolver makes, so the two
        agree rather than one silently second-guessing the other.

        Keys are lowercased here for the SAME reason `available` is. The lookup
        in `resolve()` is `trade_modes.get(name.lower())`; if this dict kept
        the terminal's original casing, a mode of 0 (DISABLED) would silently
        miss, fall through to the default of 4 (FULL), and the resolver would
        report a DISABLED symbol as tradable — an unmeasured value rendered as
        a measured one, which is the defect this module exists to avoid.
        """
        available: dict[str, str] = {}
        modes: dict[str, int] = {}
        for name in names or ():
            if not name:
                continue
            available[name.lower()] = name
        for key, value in (trade_modes or {}).items():
            modes[str(key).lower()] = int(value)
        return cls(
            server=server,
            login=login,
            available=available,
            trade_modes=modes,
            measured_at=measured_at,
        )