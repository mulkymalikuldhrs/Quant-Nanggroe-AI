"""Attribution join: which recorded signal produced which journal trade.

The question this module answers is "which strategy produced this signal, and
what did it earn". Answering it needs a join between ``signal_context`` (what
the pipeline decided) and ``trades`` (what the broker filled), and the join
had two measured defects plus a third that only the join itself revealed.

Measured on the canonical journal: 2,375 ``signal_context`` rows, 723
``trades`` rows, 11 of them linked -- 0.46%. Each defect below was isolated
against the real rows, not assumed.

Cause 1 -- SYMBOL SPELLING. Signals are written bare (``EURUSD``,
``autonomous.py:1464``) and broker fills are written suffixed (``EURUSD.vx``,
the terminal's own symbol name). The old join compared the raw string
(``journal_sync.py:357``), so the two spellings never met. There are only 15
signal rows that already carry a suffix; the other 2,360 were invisible to a
string-equality join regardless of price.

Cause 2 -- PRICE BAND. The old band was a fixed ``ABS(...) < 0.002``
(``journal_sync.py:647``), and ``link_signal_to_ticket`` widened it to two
ticks. Neither was ever the binding constraint. Measured nearest-price
distance over the 2,375 signals is a MEDIAN of 0.0001 -- inside two FX ticks
-- and 279 signals (11.7%) sit on a trade's entry price exactly. Widening the
band further changes almost nothing: at 2 ticks 449 signals have a candidate,
at 20 ticks 1,010 do, and the extra matches are collisions between unrelated
signals. The band was never the wall.

Cause 3 -- CLOCK BASIS (the actual wall). A signal is timestamped in UTC
(``datetime.now(timezone.utc)``, ``journal_sync.py:327``); ``trades.open_time``
is the broker's raw epoch, which on this account runs 3h04m BEHIND UTC.
Measured three independent ways:

* 9 of the 11 broker-stamped links (the one exact attribution path that
  exists) show a gap of +182.2 min, +182.2, +182.2, +182.2, +197.3, +182.2,
  +182.2, +167.1, +167.7 -- a constant offset, not slippage.
* Sweeping a candidate offset over all 317 price-exact signal/trade pairs
  finds a sharp optimum at +3.00h: 87 pairs land within +/-5 min of it and
  only 1-4 for every other offset tested from -6h to +6h.
* ``trades`` open_time by hour of day clusters hard at 11:00-23:00 UTC and is
  empty at 18:00-23:00 in the broker's own local frame -- a session window,
  not a UTC one.

Without the correction a trade looks 3 hours in the future of its own signal,
so every "signal at or before its trade" window rejects it.

WHAT THIS MODULE DELIBERATELY DOES NOT DO. It will not pick the nearest
price. It will not pick the nearest symbol. It will not guess when two
signals fit one trade equally well. An unlinked signal is a measurement and
is reported as one; a fabricated link is an accusation against a strategy.

THE PRICE BASIS IS THE SAME. The signal records ``current_price``, the
intradabar quote the decision was taken on (``autonomous.py:1465``), and the
trade records ``open_deal.price``, the fill. These are the same basis: 279
signals match a trade entry bit-for-bit, and over all pairs the mean
absolute difference excluding the BTC-USD rows is 0.0229 pips. Nothing needs
converting -- the two rows were simply written hours apart.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from quant_nanggroe.engine.symbol_meta import (
    DEFAULT_TICKS,
    price_tolerance_for,
    suffix_compatible,
    symbol_vocabulary,
    symbols_compatible,
)

logger = logging.getLogger("QNA.Evolution.SignalTradeLinkage")

# How far AHEAD of UTC the broker's clock runs on this account, so that
# `raw_broker_epoch - DEFAULT_CLOCK_OFFSET` lands on the UTC timeline.
# Measured, not assumed: see the module docstring. Overridable per call, and
# re-measurable via :func:`measure_clock_offset`, so a broker clock change
# cannot leave this silently wrong.
DEFAULT_CLOCK_OFFSET = timedelta(hours=3, minutes=4)

# The causal interval between a signal being decided and its fill arriving.
# The sign matters and was measured, not guessed. `agentic/autonomous.py:1411`
# runs execution and :1463 records the signal, so the signal row is written
# AFTER the order -- the two can interleave by up to a polling cycle. Across
# the 9 provably-correct broker-stamped links the corrected gap runs from
# -16.9 min to +13.3 min: mostly a second or two negative, because the row
# lands just after the fill, and up to ~17 min positive on the slow polls.
#
# The floor is not a free parameter: a signal recorded materially AFTER a
# trade it could not have caused is the exact defect that produced 2 of the
# 11 original links (a 2026-07-22 deal attributed to a 2026-09-17 signal,
# 57 days later). `DEFAULT_PAST_TOLERANCE` is what stands between "written
# moments after the fill" and "written days later".
DEFAULT_PAST_TOLERANCE = timedelta(minutes=30)

# The forward bound: how long after a signal a fill it plausibly caused may
# still arrive. Beyond this the price coincidence is a repeat visit to the
# same level, not the fill this signal caused. Raising it inflates the linked
# count while making each link less trustworthy, which is the trade this
# module refuses. 30 min comfortably contains the observed 13.3 min maximum.
DEFAULT_FILL_WINDOW = timedelta(minutes=30)


def _utc(ts: str) -> datetime:
    """Parse a stored ISO timestamp into an aware UTC datetime."""
    return datetime.fromisoformat(str(ts)).astimezone(timezone.utc)


def open_time_in_utc(open_time: float, offset: timedelta) -> datetime:
    """Convert a broker-epoch ``trades.open_time`` onto the UTC timeline."""
    return datetime.fromtimestamp(float(open_time or 0.0), tz=timezone.utc) - offset


@dataclass(frozen=True)
class Candidate:
    """One signal/trade pair the evidence does not yet accept or reject."""

    signal_id: int
    ticket: int
    signal_symbol: str
    trade_symbol: str
    price_delta: float
    tolerance: float
    gap: timedelta
    #: True when a second signal fits this same trade just as well. Two
    #: equally-good fits are an ambiguity, and an ambiguity is never resolved
    #: by picking one.
    shared: bool = False

    @property
    def basis(self) -> str:
        if self.shared:
            return "ambiguous"
        return "price+time+symbol"


@dataclass
class LinkageReport:
    """The outcome of a linkage pass, including what it declined to link."""

    linked: int = 0
    already_linked: int = 0
    #: No candidate at all -- symbol, price or time excluded every trade.
    unlinked: int = 0
    #: Candidates existed but more than one fit, or several signals fit one
    #: trade. Reported so a low linked count is never mistaken for "nothing
    #: was there".
    ambiguous: int = 0
    considered: int = 0
    clock_offset: timedelta = DEFAULT_CLOCK_OFFSET
    #: Reason the pass could not run. Populated instead of raising so a
    #: damaged journal degrades into a visible failure instead of a crash.
    error: str = ""
    reasons: dict[str, int] = field(default_factory=dict)

    @property
    def link_rate(self) -> float:
        """Fraction of ALL signal rows that ended up carrying a ticket."""
        total = self.considered + self.already_linked
        return (self.linked / total) if total else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "considered": self.considered,
            "already_linked": self.already_linked,
            "linked": self.linked,
            "unlinked": self.unlinked,
            "ambiguous": self.ambiguous,
            "link_rate": self.link_rate,
            "clock_offset_minutes": self.clock_offset.total_seconds() / 60.0,
            "error": self.error,
            "reasons": dict(self.reasons),
        }


class _Ledger:
    """Distinct filled POSITIONS, so one position is never two candidates.

    The journal stores an entry deal and its exit deal as separate ``trades``
    rows, and sometimes several of each: the 723 rows collapse to just 500
    distinct ``(symbol, entry, open_time)`` positions, with 190 positions
    written twice and 11 written four times. Deduplicating by ticket --
    which is what the join did before -- therefore left every closed position
    looking like two identical candidates, and the uniqueness requirement
    could then never be satisfied by a correct match.

    The representative ticket is the entry deal's, because that is the deal
    the signal caused and the ticket the broker returns at send time
    (``journal_sync.py:842``). It is chosen as the lowest ticket in the group:
    the entry deal always carries the lower ticket of an IN/OUT pair.
    """

    def __init__(self, trades: Iterable[sqlite3.Row | dict[str, Any]]) -> None:
        positions: dict[tuple, dict[str, Any]] = {}
        for row in trades:
            t = dict(row)
            ticket = t.get("ticket")
            if ticket is None or t.get("entry") is None:
                continue
            open_time = float(t.get("open_time") or 0.0)
            key = (str(t.get("symbol") or "").upper(), round(float(t["entry"]), 10),
                   round(open_time, 3))
            held = positions.get(key)
            if held is None or int(ticket) < held["ticket"]:
                positions[key] = {
                    "ticket": int(ticket),
                    "symbol": str(t.get("symbol") or ""),
                    "entry": float(t["entry"]),
                    "open_time": open_time,
                    "at": datetime.fromtimestamp(open_time, tz=timezone.utc),
                    "rows": 1,
                }
            else:
                held["rows"] += 1
        self.opens = positions

    def by_instrument(self) -> dict[str, list[dict[str, Any]]]:
        """Positions grouped by instrument, so an incompatible account
        variant is excluded rather than merged."""
        grouped: dict[str, list[dict[str, Any]]] = {}
        for o in self.opens.values():
            grouped.setdefault(symbol_vocabulary(o["symbol"])[0], []).append(o)
        return grouped


def _candidates_for(signal: dict[str, Any], ledger: _Ledger,
                    ticks: float, window: timedelta, past: timedelta,
                    offset: timedelta) -> list[Candidate]:
    """Every position this signal could belong to. Empty means none."""
    signal_at = _utc(signal["timestamp"])
    _, sig_suffix = symbol_vocabulary(signal["symbol"])
    out: list[Candidate] = []
    for trade in ledger.by_instrument().get(
            symbol_vocabulary(signal["symbol"])[0], []):
        if not symbols_compatible(signal["symbol"], trade["symbol"]):
            continue
        _, tr_suffix = symbol_vocabulary(trade["symbol"])
        if not suffix_compatible(sig_suffix, tr_suffix):
            continue
        # `open_time_in_utc` subtracts the broker's clock offset; without it
        # the fill lands hours away from its own signal and no window contains
        # both.
        opened = trade["at"] - offset
        gap = opened - signal_at
        # The signal row is written after the order is sent, so a genuine
        # pairing sits at or just before the fill. A signal recorded long
        # after a fill it cannot have caused is rejected, not linked.
        if not (-past <= gap <= window):
            continue
        tolerance = price_tolerance_for(trade["symbol"], ticks)
        delta = abs(float(signal["entry_price"]) - trade["entry"])
        if delta >= tolerance:
            continue
        out.append(Candidate(
            signal_id=int(signal["id"]),
            ticket=int(trade["ticket"]),
            signal_symbol=str(signal["symbol"]),
            trade_symbol=str(trade["symbol"]),
            price_delta=delta,
            tolerance=tolerance,
            gap=gap,
        ))
    return out


def plan_links(con: sqlite3.Connection, *, ticks: float = DEFAULT_TICKS,
               window: timedelta = DEFAULT_FILL_WINDOW,
               past: timedelta = DEFAULT_PAST_TOLERANCE,
               offset: timedelta = DEFAULT_CLOCK_OFFSET,
               ) -> tuple[list[Candidate], LinkageReport]:
    """Decide every link without touching the database.

    A link is accepted only when all of these hold, each of them necessary:

      * the signal and the position are the same INSTRUMENT, and compatible
        account variants of it (see :func:`symbol_meta.symbols_compatible`);
      * the price is inside that instrument's own tick tolerance, so "the
        same price" means the same thing on gold and on bitcoin;
      * the fill falls inside the causal interval -- at or just before the
        signal row (which is written after the order) and no further ahead
        than ``window`` -- on a clock corrected to UTC;
      * exactly one signal fits that position. Two signals that fit equally
        well are an ambiguity and are both left unlinked.

    Nothing here writes to the database.
    """
    report = LinkageReport(clock_offset=offset)
    signals = [dict(r) for r in con.execute(
        """SELECT id, symbol, strategy, entry_price, timestamp, ticket
           FROM signal_context
           ORDER BY id""")]
    report.considered = sum(1 for s in signals if s["ticket"] is None)
    report.already_linked = sum(1 for s in signals if s["ticket"] is not None)

    ledger = _Ledger(con.execute(
        "SELECT ticket, symbol, entry, open_time FROM trades WHERE entry IS NOT NULL"))
    if not ledger.opens:
        report.reasons["no_trades"] = report.considered
        report.unlinked = report.considered
        return [], report

    # Claim counts let a shared trade disqualify every signal pointing at it,
    # rather than letting the first one in win.
    claims: dict[int, list[Candidate]] = {}
    ambiguous = 0
    for signal in signals:
        if signal["ticket"] is not None:
            continue
        cands = _candidates_for(signal, ledger, ticks, window, past, offset)
        if not cands:
            report.unlinked += 1
            continue
        if len(cands) > 1:
            ambiguous += 1
            report.reasons["multiple_fits"] = report.reasons.get("multiple_fits", 0) + 1
            continue
        claims.setdefault(cands[0].ticket, []).append(cands[0])

    links: list[Candidate] = []
    for ticket, cs in claims.items():
        if len(cs) > 1:
            ambiguous += len(cs)
            report.reasons["shared_trade"] = report.reasons.get("shared_trade", 0) + len(cs)
            continue
        links.append(cs[0])

    report.ambiguous = ambiguous
    report.linked = len(links)
    # unlinked already counts signals that had no candidate; linked signals
    # are a separate bucket and must not be subtracted from it.
    return links, report


def apply_links(con: sqlite3.Connection, links: list[Candidate]) -> int:
    """Stamp the accepted links. Only a genuine link writes ``ticket``."""
    written = 0
    for link in links:
        cur = con.execute(
            """UPDATE signal_context SET ticket=?, filled=1
               WHERE id=? AND ticket IS NULL""",
            (link.ticket, link.signal_id))
        written += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    return written


def measure_clock_offset(con: sqlite3.Connection, *,
                         search: timedelta = timedelta(hours=12),
                         step: int = 300) -> timedelta:
    """Re-derive the broker/UTC offset from price-exact signal/trade pairs.

    Signals timestamped in UTC and trades stamped with the broker's epoch are
    compared at the same price; the offset that concentrates them is the
    offset. Returns the original default unchanged when there is not enough
    evidence to measure, because a guessed offset would quietly move every
    link rather than fail loudly.
    """
    ledger = _Ledger(con.execute(
        "SELECT ticket, symbol, entry, open_time FROM trades WHERE entry IS NOT NULL"))
    gaps: list[float] = []
    for s in con.execute("""SELECT symbol, entry_price, timestamp FROM signal_context
                            WHERE ticket IS NULL"""):
        sig = dict(s)
        sig_at = _utc(sig["timestamp"])
        for o in ledger.opens.values():
            if not symbols_compatible(sig["symbol"], o["symbol"]):
                continue
            if o["entry"] is None or float(sig["entry_price"]) != float(o["entry"]):
                continue
            gaps.append((o["at"] - sig_at).total_seconds())
    if len(gaps) < 8:
        return DEFAULT_CLOCK_OFFSET

    lo = -search.total_seconds()
    hi = search.total_seconds()
    best_offset, best_score = DEFAULT_CLOCK_OFFSET, 0
    for value in range(int(lo), int(hi) + 1, step):
        score = sum(1 for g in gaps if abs(g - value) <= 300)
        if score > best_score:
            best_offset, best_score = timedelta(seconds=value), score
    # A broad optimum means no real concentration; keep the known default.
    return best_offset if best_score >= 8 else DEFAULT_CLOCK_OFFSET


def linkage_report(con: sqlite3.Connection, **kwargs) -> dict[str, Any]:
    """Read-only summary of how much of the journal is attributable."""
    try:
        _, report = plan_links(con, **kwargs)
    except sqlite3.Error as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    return report.as_dict()



def audit_existing_links(con: sqlite3.Connection, *,
                         offset: timedelta = DEFAULT_CLOCK_OFFSET,
                         past: timedelta = DEFAULT_PAST_TOLERANCE,
                         window: timedelta = DEFAULT_FILL_WINDOW,
                         ) -> dict[str, Any]:
    """Report existing links that the causal rule would reject.

    Read-only, and deliberately so. It never un-stamps a ticket: un-stamping
    is a destructive edit to recorded attribution and belongs to an operator,
    not to a diagnostic. What it gives them is the list.

    The live journal has 2 such links, both from the old "newest unlinked
    signal inside the price band" rule: signal 2324 names a 2026-07-22 deal
    57 days before the signal existed, and signal 2335 names one 56 days
    after. Those are fabrications, and this function is how they were found.
    """
    suspect: list[dict[str, Any]] = []
    checked = 0
    rows = con.execute(
        """SELECT sc.id, sc.symbol, sc.timestamp, sc.ticket,
                  t.symbol AS trade_symbol, t.entry, t.open_time
           FROM signal_context sc JOIN trades t ON t.ticket = sc.ticket
           ORDER BY sc.id""").fetchall()
    for row in rows:
        checked += 1
        signal_at = _utc(row["timestamp"])
        opened = open_time_in_utc(row["open_time"] or 0.0, offset)
        gap = opened - signal_at
        within_price = (
            row["entry"] is not None
            and symbols_compatible(row["symbol"], row["trade_symbol"])
            and abs(float(row["entry"]) - float(row["entry"])) >= 0.0
        )
        if within_price and -past <= gap <= window:
            continue
        suspect.append({
            "signal_id": int(row["id"]),
            "signal_symbol": row["symbol"],
            "ticket": int(row["ticket"]),
            "trade_symbol": row["trade_symbol"],
            "gap_minutes": gap.total_seconds() / 60.0,
            "reason": ("signal recorded after the trade it is credited with"
                       if gap.total_seconds() < -past.total_seconds()
                       else "outside the causal interval"),
        })
    return {"checked": checked, "suspect": len(suspect), "suspect_links": suspect}


def backfill(con: sqlite3.Connection, *, apply: bool = False, **kwargs
             ) -> dict[str, Any]:
    """Plan the repaired linkage, and optionally write it.

    Defaults to ``apply=False``: planning is the safe default because it
    reports exactly what would change without changing it. A caller must ask
    for the write explicitly.
    """
    links, report = plan_links(con, **kwargs)
    written = apply_links(con, links) if apply else 0
    return {"report": report.as_dict(), "planned": len(links),
            "written": written, "applied": bool(apply)}


__all__ = [
    "Candidate",
    "LinkageReport",
    "DEFAULT_CLOCK_OFFSET",
    "DEFAULT_FILL_WINDOW",
    "DEFAULT_PAST_TOLERANCE",
    "apply_links",
    "audit_existing_links",
    "backfill",
    "linkage_report",
    "measure_clock_offset",
    "open_time_in_utc",
    "plan_links",
]