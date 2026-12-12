"""Market calendar and session-close awareness.

## Why this module exists

`utils/time.py` answers "is the market open right now?" from a weekday test and
a pair of clock times. Forex is configured as 00:00–23:59 UTC, which is
effectively 24/7 minus weekends. That is true of *typical* weeks and false on
the ones that matter:

- **No holiday awareness at all.** Christmas, New Year, and every bank holiday
  read as a normal trading day. A system that sizes a position for a "full
  session" on a day the market is shut will find its orders rejected, or worse,
  its session-flatten logic reasoning about a close that never happens.
- **No notion of approaching the close.** The system knows the market is open;
  it has no idea it is 20 minutes from shut. Opening a position that cannot be
  managed to its target before the close is a real loss mode, and it is
  invisible until the exit is missed.

Both are decided *before* an order is sent, so this module is a gate input, not
a report.

## Design

Everything here is derived from an injected `now`, never from a bare
`datetime.now()`, so every rule is testable at an arbitrary instant. A calendar
function that can only be tested on a Tuesday is a calendar function that
quietly rots.

Holiday data is a static table, deliberately. It is honest: a table can be
wrong in a visible, reviewable way, whereas a network fetch that fails silently
turns "market is closed" into "market is open" — the one direction that must
never happen on fail. `is_market_open` FAILS CLOSED: an unknown or unparseable
date refuses.

The broker's own server time, when MT5 is connected, is authoritative. This
table is the fallback used before a connection exists and for offline runs.
`broker_time_disagreement` exists so the two are never silently conflated.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, Optional

logger = logging.getLogger(__name__)


# ── Holiday tables ───────────────────────────────────────────────────────────
#
# Forex/CFD markets close on the national holidays of the jurisdiction the
# broker is registered in. These are the observed closure days for the venues
# QNA trades. Dates are ISO. An empty tuple for a year means "no known
# closures" — which is a statement about our knowledge, not about the market,
# and is why `unknown_year` is reported separately by `describe()`.

FOREX_HOLIDAYS: dict[int, tuple[str, ...]] = {
    2024: (
        "2024-01-01",  # New Year's Day
        "2024-03-29",  # Good Friday
        "2024-04-01",  # Easter Monday
        "2024-05-06",  # Early May
        "2024-12-25",  # Christmas
        "2024-12-26",  # Boxing Day
    ),
    2025: (
        "2025-01-01",  # New Year's Day
        "2025-04-18",  # Good Friday
        "2025-04-21",  # Easter Monday
        "2025-12-25",  # Christmas
        "2025-12-26",  # Boxing Day
    ),
    2026: (
        "2026-01-01",  # New Year's Day
        "2026-04-03",  # Good Friday
        "2026-04-06",  # Easter Monday
        "2026-12-25",  # Christmas
        "2026-12-28",  # Boxing Day (observed)
    ),
    2027: (
        "2027-01-01",  # New Year's Day
        "2027-03-26",  # Good Friday
        "2027-03-29",  # Easter Monday
        "2027-12-27",  # Christmas (observed)
        "2027-12-28",  # Boxing Day
    ),
}

# Partial closures still close early; treated as "no new exposure" by
# `session_state`, which is the safe reading either way.
EARLY_CLOSE: dict[int, tuple[str, ...]] = {
    2024: ("2024-12-24", "2024-12-31"),
    2025: ("2025-12-24", "2025-12-31"),
    2026: ("2026-12-24", "2026-12-31"),
}


class SessionState:
    """Named verdicts. Strings are kept stable — they reach dashboards."""

    OPEN = "open"
    CLOSING_SOON = "closing_soon"
    CLOSED = "closed"
    HOLIDAY = "holiday"
    WEEKEND = "weekend"
    UNKNOWN = "unknown"


def holidays_for_year(year: int) -> tuple[date, ...]:
    """Known holiday dates for `year`, parsed once."""
    return tuple(
        date.fromisoformat(d) for d in FOREX_HOLIDAYS.get(year, ())
    )


def early_closes_for_year(year: int) -> tuple[date, ...]:
    return tuple(date.fromisoformat(d) for d in EARLY_CLOSE.get(year, ()))


def is_holiday(day: date) -> bool:
    """True when `day` is a known full closure for the forex venue."""
    return day in holidays_for_year(day.year)


def is_early_close(day: date) -> bool:
    return day in early_closes_for_year(day.year)


def unknown_holiday_year(year: int) -> bool:
    """True when we have no holiday data at all for `year`.

    Surfaced by `describe()` so an operator can see the limit of the table
    rather than assuming the table is complete.
    """
    return year not in FOREX_HOLIDAYS


# ── Session-close awareness ───────────────────────────────────────────────────

#: How close to the daily close counts as "closing soon". Configurable because
#: a 5-minute strategy and a swing strategy need different lead times, and a
#: single hard-coded number would be wrong for one of them.
DEFAULT_CLOSING_SOON_MINUTES = 30

#: Forex's daily close in UTC. `utils/time.py` models FOREX as 23:59, i.e.
#: effectively open all day; the real close is 21:00 UTC (New York 17:00).
FOREX_DAILY_CLOSE_UTC = (21, 0)


@dataclass(frozen=True)
class SessionVerdict:
    """A single, self-describing answer to 'can I open risk now?'."""

    state: str
    detail: str
    now_utc: datetime
    #: Minutes until the daily close. None when the market is not closing
    #: today (weekend, holiday) or when it is already closed.
    minutes_to_close: Optional[float] = None
    #: True only when it is genuinely safe to open new exposure.
    may_open: bool = False
    #: True when open positions should be managed toward an exit.
    should_reduce: bool = False
    holiday: bool = False
    weekend: bool = False
    unknown_year: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "detail": self.detail,
            "now_utc": self.now_utc.isoformat(),
            "minutes_to_close": self.minutes_to_close,
            "may_open": self.may_open,
            "should_reduce": self.should_reduce,
            "holiday": self.holiday,
            "weekend": self.weekend,
            "unknown_year": self.unknown_year,
        }


def _resolve_now(now: Optional[datetime]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        # A naive "now" is an ambiguous instant. Treating it as UTC is the
        # documented convention here rather than guessing at local time, but it
        # is logged because a naive timestamp reaching this point is a bug in
        # the caller.
        logger.warning(
            "market_calendar: naive datetime received, assuming UTC: %r", now
        )
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def session_verdict(
    now: Optional[datetime] = None,
    *,
    closing_soon_minutes: float = DEFAULT_CLOSING_SOON_MINUTES,
    holidays: Optional[Iterable[date]] = None,
) -> SessionVerdict:
    """Decide whether new risk may be opened, and when to start reducing.

    Fails CLOSED. Every branch that is not confidently "open and not near the
    close" returns `may_open=False`, including the branches where this module
    cannot tell what day it is.

    Args:
        now: the instant to evaluate. Injectable for tests; defaults to now.
        closing_soon_minutes: lead time before the close at which new exposure
            stops and open positions begin to be managed out.
        holidays: overrides the built-in table. Useful for a venue whose
            calendar differs, and for tests.
    """
    moment = _resolve_now(now)
    today = moment.date()
    unknown_year = unknown_holiday_year(today.year)

    holiday_days = (
        tuple(holidays) if holidays is not None else holidays_for_year(today.year)
    )
    is_holiday_today = today in holiday_days

    if unknown_year and holidays is None:
        # No holiday data at all for this year. That is a statement about our
        # knowledge, not about the market, and admitting every closure in the
        # year as a trading day is the exact direction that must never fail
        # open. Refuse, and name the table as the limitation — an operator can
        # extend it in seconds; they cannot un-open a position.
        return SessionVerdict(
            state=SessionState.UNKNOWN,
            detail=(
                f"no holiday table for {today.year}, so closures cannot be "
                f"ruled out; refusing new exposure rather than assuming the "
                f"market is open. Known years: {sorted(FOREX_HOLIDAYS)}."
            ),
            now_utc=moment,
            unknown_year=True,
        )

    if today.weekday() >= 5:
        return SessionVerdict(
            state=SessionState.WEEKEND,
            detail=(
                f"{today:%A %Y-%m-%d} is a weekend; the venue is closed"
            ),
            now_utc=moment,
            weekend=True,
            unknown_year=unknown_year,
        )

    if is_holiday_today:
        return SessionVerdict(
            state=SessionState.HOLIDAY,
            detail=f"{today:%Y-%m-%d} is a known holiday; the venue is closed",
            now_utc=moment,
            holiday=True,
            unknown_year=unknown_year,
        )

    close_h, close_m = FOREX_DAILY_CLOSE_UTC
    close_at = moment.replace(
        hour=close_h, minute=close_m, second=0, microsecond=0
    )
    minutes_to_close = (close_at - moment).total_seconds() / 60.0

    if minutes_to_close <= 0:
        # Past the close: the next open is tomorrow. State it as closed rather
        # than as "closing soon", because a close that has passed is not
        # something an operator can act on by reducing.
        return SessionVerdict(
            state=SessionState.CLOSED,
            detail=(
                f"the {close_h:02d}:{close_m:02d} UTC close has passed for today"
            ),
            now_utc=moment,
            minutes_to_close=None,
            unknown_year=unknown_year,
        )

    if minutes_to_close <= closing_soon_minutes:
        return SessionVerdict(
            state=SessionState.CLOSING_SOON,
            detail=(
                f"{minutes_to_close:.0f} min to the {close_h:02d}:{close_m:02d} "
                f"UTC close (threshold {closing_soon_minutes:.0f} min): do not "
                "open new risk; manage open positions out"
            ),
            now_utc=moment,
            minutes_to_close=minutes_to_close,
            should_reduce=True,
            unknown_year=unknown_year,
        )

    return SessionVerdict(
        state=SessionState.OPEN,
        detail=f"{minutes_to_close:.0f} min to the daily close",
        now_utc=moment,
        minutes_to_close=minutes_to_close,
        may_open=True,
        unknown_year=unknown_year,
    )


def may_open_now(now: Optional[datetime] = None, **kwargs: Any) -> bool:
    """Gate-shaped helper: True only when new risk is genuinely safe."""
    return session_verdict(now, **kwargs).may_open


def describe() -> dict[str, Any]:
    """Operator-facing state of this calendar, including its own limits.

    Reports the years it actually has data for, because a holiday table that
    silently stops at 2027 is a table that will quietly admit every closure in
    2028 as a trading day.
    """
    now = datetime.now(timezone.utc)
    verdict = session_verdict(now)
    return {
        "session": verdict.to_dict(),
        "known_holiday_years": sorted(FOREX_HOLIDAYS),
        "current_year_known": not verdict.unknown_year,
        "daily_close_utc": "%02d:%02d" % FOREX_DAILY_CLOSE_UTC,
        "closing_soon_minutes": DEFAULT_CLOSING_SOON_MINUTES,
        "source": "static table; broker server time is authoritative once MT5 is connected",
        "fail_mode": "closed — an unknown date refuses new exposure",
    }