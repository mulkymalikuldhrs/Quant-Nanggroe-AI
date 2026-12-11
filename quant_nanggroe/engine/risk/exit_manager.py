"""Session-close and R:R exit management for open positions.

## Why this module exists

Two losses are structurally invisible in this system today:

1. **Time.** The system knows whether the market is open. It has no notion of
   *approaching* the close. A position opened 20 minutes before the daily
   close cannot be managed to its target; whatever it is at 21:00 is what it
   is. Worse, on a holiday the market is shut all day and a position held over
   that boundary carries swap into a session nobody priced.

2. **Realised R:R.** `TradingProfile.breakeven_trigger_rr` is declared on every
   profile and read by nothing — `rr_target` reaches the SL/TP builder, but
   no code decides "this trade is now at 1:2, bank it". So a trade that ran to
   a healthy multiple can round-trip back to scratch with no rule intervening.

This module decides both, and it decides them **advisory**. It returns what
SHOULD happen and never places, cancels, or modifies an order. Placing orders
is the broker adapter's job and it has the account, the retry policy and the
fail-closed gate; a module that computed a ratio in a scheduler thread has none
of those. A "close" that a decision function merely recommends is not a close,
and calling one a close is how a position ends up unmanaged while a log says it
was handled.

## Fail-closed

Every unmeasurable input yields `act=False` with a reason naming the missing
measurement. An exit rule that cannot evaluate its own inputs must not claim it
acted, and must not invent a default ratio.

## Ratios use risk, not price

R:R is measured against the position's OWN stop distance, not against entry
price. A 100-pip move is 1:2 on a trade with a 50-pip stop and 1:0.5 on a
trade with a 200-pip stop. Measuring against price would make the number mean
nothing, and it is the definition `TradingProfile.rr_target` already uses.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from quant_nanggroe.utils.market_calendar import SessionVerdict, session_verdict

logger = logging.getLogger(__name__)


#: R:R at or above which a position is considered to have banked its risk.
#: 1.0 would be breakeven; 2.0 is the conventional "take it" threshold and is
#: the floor this module defends.
DEFAULT_MIN_RR = 2.0


class ExitAction:
    NONE = "none"
    CLOSE_PARTIAL = "close_partial"
    CLOSE_ALL = "close_all"
    TIGHTEN_STOP = "tighten_stop"


@dataclass(frozen=True)
class ExitDecision:
    """What SHOULD happen, and the measurement behind it.

    `act` is a recommendation, never an action taken. Read it as "the system
    believes this is warranted", not "the system did this".
    """

    action: str
    act: bool
    reason: str
    rr: Optional[float] = None
    min_rr: float = DEFAULT_MIN_RR
    #: Fraction of the position to close, for CLOSE_PARTIAL.
    fraction: Optional[float] = None
    measured: bool = True
    now_utc: Optional[datetime] = None
    session_state: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "act": self.act,
            "reason": self.reason,
            "rr": self.rr,
            "min_rr": self.min_rr,
            "fraction": self.fraction,
            "measured": self.measured,
            "now_utc": self.now_utc.isoformat() if self.now_utc else None,
            "session_state": self.session_state,
        }


def realised_rr(
    *,
    side: str,
    entry_price: float,
    current_price: float,
    stop_price: float,
) -> Optional[float]:
    """R:R actually achieved, measured against the position's own stop.

    Returns None when it cannot be computed — a zero stop distance (no stop
    recorded), a missing side, or a non-positive price. None means NOT
    MEASURED and callers must treat it as such; 0.0 would be a claim that the
    trade is flat, which is a different and much stronger statement.
    """
    try:
        risk = abs(float(entry_price) - float(stop_price))
        if risk <= 0:
            return None
        move = float(current_price) - float(entry_price)
        if str(side).lower() in ("sell", "short"):
            move = -move
        return move / risk
    except (TypeError, ValueError):
        return None

#: Relative tolerance for ratio comparisons. Binary floating point makes a
#: trade that hit its target EXACTLY compute as 1.9999999999999556 rather than
#: 2.0, so a bare `rr >= min_rr` silently declines to bank the one trade that
#: precisely reached the bar — the most obvious case of all, and the one a
#: log full of rounded ratios would never reveal. The threshold is therefore
#: compared with an epsilon, never with float equality.
RR_EPSILON = 1e-9


def rr_reached(rr: float, min_rr: float) -> bool:
    """True when `rr` reached `min_rr`, within float representation error."""
    return rr >= (min_rr - RR_EPSILON)


def evaluate_exit(
    *,
    side: str,
    entry_price: float,
    current_price: float,
    stop_price: float,
    now: Optional[datetime] = None,
    min_rr: float = DEFAULT_MIN_RR,
    partial_fraction: float = 0.5,
    closing_soon_minutes: float = 30.0,
    session: Optional[SessionVerdict] = None,
) -> ExitDecision:
    """Decide whether an open position should be reduced or banked.

    Two independent rules, time first:

      * **TIME** — inside `closing_soon_minutes` of the daily close, or on a
        day the venue is closed, recommend closing everything. A position
        cannot be managed to a target through a boundary it will not be
        managed across.
      * **R:R** — at or above `min_rr`, recommend banking it. Unmeasured R:R
        never triggers this and says so.

    `session` is injectable so the time rule is testable without freezing the
    calendar; it defaults to the real one.
    """
    verdict = session if session is not None else session_verdict(now)
    rr = realised_rr(
        side=side,
        entry_price=entry_price,
        current_price=current_price,
        stop_price=stop_price,
    )

    # ── Rule 1: time ─────────────────────────────────────────────────────────
    if verdict.state in ("weekend", "holiday", "closed", "unknown"):
        return ExitDecision(
            action=ExitAction.CLOSE_ALL,
            act=True,
            reason=(
                f"{verdict.state}: {verdict.detail}. Holding across a boundary "
                "the venue will not price it through."
            ),
            rr=rr,
            min_rr=min_rr,
            measured=rr is not None,
            now_utc=verdict.now_utc,
            session_state=verdict.state,
        )

    if verdict.should_reduce or verdict.minutes_to_close is not None and (
        verdict.minutes_to_close <= closing_soon_minutes
    ):
        return ExitDecision(
            action=ExitAction.CLOSE_ALL,
            act=True,
            reason=(
                f"{verdict.minutes_to_close:.0f} min to the daily close "
                f"(threshold {closing_soon_minutes:.0f}): a position opened "
                "now cannot be managed to its target."
            ),
            rr=rr,
            min_rr=min_rr,
            measured=rr is not None,
            now_utc=verdict.now_utc,
            session_state=verdict.state,
        )

    # ── Rule 2: realised R:R ────────────────────────────────────────────────
    if rr is None:
        return ExitDecision(
            action=ExitAction.NONE,
            act=False,
            reason=(
                "UNMEASURED: realised R:R could not be computed (no usable stop "
                "distance). Not claiming the trade is at any ratio."
            ),
            rr=None,
            min_rr=min_rr,
            measured=False,
            now_utc=verdict.now_utc,
            session_state=verdict.state,
        )

    if rr_reached(rr, min_rr):
        return ExitDecision(
            action=ExitAction.CLOSE_PARTIAL,
            act=True,
            reason=(
                f"R:R {rr:.2f} >= {min_rr:.2f}: the risk has been earned; bank "
                f"{partial_fraction:.0%} and leave the rest to the profile."
            ),
            rr=rr,
            min_rr=min_rr,
            fraction=partial_fraction,
            measured=True,
            now_utc=verdict.now_utc,
            session_state=verdict.state,
        )

    return ExitDecision(
        action=ExitAction.NONE,
        act=False,
        reason=f"R:R {rr:.2f} < {min_rr:.2f}: nothing to bank",
        rr=rr,
        min_rr=min_rr,
        measured=True,
        now_utc=verdict.now_utc,
        session_state=verdict.state,
    )