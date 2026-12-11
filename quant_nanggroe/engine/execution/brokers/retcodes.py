"""MT5 retcode classification: what each refusal is, and whether retrying helps.

ponytail: retcodes arrived as an opaque ``retcode=10017`` string inside a
``RuntimeError`` message. Nothing in the repo mapped a retcode to a decision,
so every refusal read the same to a caller and to an operator: a timing
condition that resolves by waiting was indistinguishable from a hard denial
that no retry can ever satisfy.

The classification that matters most:

* ``MARKET_CLOSED`` (10018) is a **timing** condition. The order is fine, the
  session is shut. Waiting fixes it.
* ``TRADE_DISABLED`` (10017) is a **capability** condition. The account or
  terminal cannot trade at all. Waiting does not fix it, and retrying hides the
  cause behind a quota burn.

Both used to fall through the same hole: unclassified, retried-or-not by
accident of which name the constant happened to have, and swallowed into a
generic RuntimeError. This module is the single source of truth for both the
class and the retry decision.
"""
from __future__ import annotations

from enum import Enum
from typing import NamedTuple


class TradeErrorClass(str, Enum):
    """Why the broker refused, in operator terms."""

    #: Session shut for the symbol/session combo. Resolves by waiting.
    MARKET_CLOSED = "MARKET_CLOSED"
    #: The account/terminal is barred from trading. Retrying cannot fix it.
    TRADE_DISABLED = "TRADE_DISABLED"
    #: A transient transport/timing fault worth one bounded retry.
    TRANSIENT = "TRANSIENT"
    #: Broker-side or platform problem we have no specific handling for.
    UNKNOWN = "UNKNOWN"


#: MT5 ``TRADE_RETCODE_*`` names to class. Matched on the retcode *name*
#: because the name is stable across builds and self-documenting, while the
#: numeric code alone does not say what happened.
_BY_NAME: dict[str, TradeErrorClass] = {
    # "Market closed" — a timing condition; the session is shut.
    "TRADE_RETCODE_MARKET_CLOSED": TradeErrorClass.MARKET_CLOSED,
    # "Trade disabled" — a hard denial. Account-level capability, not timing.
    "TRADE_RETCODE_TRADE_DISABLED": TradeErrorClass.TRADE_DISABLED,
    "TRADE_RETCODE_TRADE_DISABLED_BY_EXPERT": TradeErrorClass.TRADE_DISABLED,
    "TRADE_RETCODE_TRADE_DISABLED_NO_MONEY": TradeErrorClass.TRADE_DISABLED,
    "TRADE_RETCODE_DISABLED": TradeErrorClass.TRADE_DISABLED,
    "TRADE_RETCODE_DISABLED_CLIENT": TradeErrorClass.TRADE_DISABLED,
    "TRADE_RETCODE_DISABLED_CLIENT_SHORT": TradeErrorClass.TRADE_DISABLED,
    # Requote / timeout: the request was sound, the exchange was briefly
    # unresponsive. The only class here where a retry is the correct answer.
    "TRADE_RETCODE_REQUOTE": TradeErrorClass.TRANSIENT,
    "TRADE_RETCODE_TIMEOUT": TradeErrorClass.TRANSIENT,
    "TRADE_RETCODE_CONNECTION": TradeErrorClass.TRANSIENT,
}

#: Numeric MT5 retcodes to class. Names are the primary key (see above);
#: these cover the platform versions whose ``result`` object carries no
#: ``retcode_name``, and the historical rows in ``execution_audit.jsonl``.
_BY_NUMBER: dict[int, TradeErrorClass] = {
    10004: TradeErrorClass.TRANSIENT,   # REQUOTE
    10013: TradeErrorClass.TRANSIENT,   # TIMEOUT
    10017: TradeErrorClass.TRADE_DISABLED,   # TRADE_DISABLED "Trade disabled"
    10018: TradeErrorClass.MARKET_CLOSED,    # MARKET_CLOSED "Market closed"
}

#: Successful submission retcodes. These are NOT refusals and must never be
#: routed through ``classify_retcode``: 10009 is a complete fill, 10010 is a
#: partial fill. Treating 10010 as an unclassified refusal is what made a
#: partially filled order look like nothing had been sent.
RETCODE_DONE: int = 10009
RETCODE_DONE_PARTIAL: int = 10010


def is_partial_fill(retcode: int | None, name: str | None = None) -> bool:
    """True when the broker reported a partial fill (10010 / DONE_PARTIAL)."""
    key = (name or "").strip().upper()
    if key == "TRADE_RETCODE_DONE_PARTIAL":
        return True
    return retcode is not None and int(retcode) == RETCODE_DONE_PARTIAL


#: Retcode names some builds use for a complete fill. MT5's Python binding
#: exports ``TRADE_RETCODE_DONE``; gateways and captured audit rows shorten it
#: to ``DONE``. A 10009 that a build labels ``DONE`` is a fill, not a refusal.
_COMPLETE_NAMES = frozenset({"TRADE_RETCODE_DONE", "DONE"})


def is_complete_fill(retcode: int | None, name: str | None = None) -> bool:
    """True only for a complete fill (10009 / DONE)."""
    key = (name or "").strip().upper()
    if key and key not in _COMPLETE_NAMES:
        return False
    return retcode is not None and int(retcode) == RETCODE_DONE

#: Injected into the 403/log/exception text so an operator sees the class, not
#: a bare number. Never contains an account, login, server or broker name —
#: those are exactly the values an operator must never be handed verbatim, and
#: the broker's own ``comment`` string is the only untrusted field in play.
TRADE_DISABLED_OPERATOR_MESSAGE = (
    "Trade disabled by the broker account (retcode 10017). This account cannot "
    "trade at all right now, and no retry will change that. Likely causes, most "
    "common first: trading switched off server-side on this account; the MT5 "
    "terminal has Algo/Expert Trading disabled, or Newbie mode is on; the "
    "logged-in account is not the intended trading account; the account is under "
    "a broker-side trading restriction (drawdown, margin stop-out or expiry); or "
    "the symbol is not permitted on this account. Check the terminal's Algo "
    "Trading button and the account's permissions with the broker — do not "
    "retry, this will not clear by waiting."
)


class RetcodeVerdict(NamedTuple):
    """The classification of one refusal and what to do about it."""

    #: MT5 ``retcode_name`` when the platform supplied one, else ``None``.
    name: str | None
    retcode: int | None
    error_class: TradeErrorClass
    #: Whether a *bounded* retry can possibly help. False for hard denials.
    retryable: bool
    #: Operator-facing sentence. Contains no credential, account, server or
    #: broker identifier.
    message: str


def _operator_message(err_class: TradeErrorClass, name: str | None, retcode: int | None) -> str:
    if err_class is TradeErrorClass.TRADE_DISABLED:
        # Deliberately does NOT interpolate the broker's comment: MT5 comment
        # strings can echo account-identifying detail. The message is fixed
        # text plus the retcode.
        return TRADE_DISABLED_OPERATOR_MESSAGE
    if err_class is TradeErrorClass.MARKET_CLOSED:
        return (
            f"Market closed for this symbol/session (retcode {retcode or 10018}). "
            "The order itself is not at fault — it can be resubmitted once the "
            "session reopens."
        )
    if err_class is TradeErrorClass.TRANSIENT:
        return (
            f"Transient broker fault (retcode {retcode if retcode is not None else name}). "
            "A bounded retry is worthwhile; if it persists the order is not at fault."
        )
    return (
        f"Unclassified broker refusal (retcode {retcode if retcode is not None else name}). "
        "No specific handling is defined for this code; treat as non-retryable "
        "and inspect the raw retcode."
    )


def classify_retcode(retcode: int | None, name: str | None = None) -> RetcodeVerdict:
    """Classify one MT5 refusal.

    Precedence is name-first, number-second, default-last. An unrecognised
    code falls back to ``UNKNOWN`` (never to ``TRADE_DISABLED``, and never to a
    guess) so a new platform code cannot be misreported as a hard denial.
    """
    key = (name or "").strip().upper()
    err_class: TradeErrorClass | None = _BY_NAME.get(key) if key else None

    if err_class is None and retcode is not None:
        err_class = _BY_NUMBER.get(int(retcode))

    if err_class is None:
        err_class = TradeErrorClass.UNKNOWN

    # Retry policy is a property of the class, and the two timing classes are
    # retryable for different reasons than TRANSIENT:
    #
    #   MARKET_CLOSED — time-based and self-resolving. The order is not at
    #     fault; the session will reopen. A bounded resubmission is a cheap
    #     wait, and it catches the short closure (rollover, halt) as well as
    #     the long one.
    #   TRANSIENT — the exchange was briefly unresponsive; resubmit.
    #   TRADE_DISABLED — NOT retryable. The refusal is account-level and needs
    #     an operator to change something outside QNA. Retrying burns broker
    #     quota, buries the cause under more of the same failure, and trips
    #     the circuit breaker on a condition cooling down cannot fix.
    #   UNKNOWN — NOT retryable. We cannot claim a retry would help, so we
    #     must not spend one on a guess.
    retryable = err_class in (
        TradeErrorClass.MARKET_CLOSED,
        TradeErrorClass.TRANSIENT,
    )
    return RetcodeVerdict(
        name=key or None,
        retcode=retcode,
        error_class=err_class,
        retryable=retryable,
        message=_operator_message(err_class, key, retcode),
    )


class MT5PartialFill(RuntimeError):
    """The broker filled only part of the requested volume.

    This is not a refusal and not a complete fill. Raising it (rather than
    returning the order id as if fully filled, or falling into a generic
    rejection) preserves the three distinct states the execution ledger needs:
    partial, complete, and nothing-filled.
    """

    def __init__(self, order_id: str, requested_volume: float | None = None,
                 filled_volume: float | None = None) -> None:
        self.order_id = order_id
        self.requested_volume = requested_volume
        self.filled_volume = filled_volume
        super().__init__(
            f"MT5 partial fill for order {order_id}: "
            f"requested={requested_volume!r} filled={filled_volume!r}"
        )


class MT5TradeRefused(RuntimeError):
    """A broker refusal, carrying its class instead of a bare number.

    Subclasses ``RuntimeError`` so the existing ``except RuntimeError`` in the
    adapter still catches it, while a caller that cares can narrow to this type
    and read ``error_class``.
    """

    def __init__(self, verdict: RetcodeVerdict, context: str = "") -> None:
        self.verdict = verdict
        self.error_class = verdict.error_class
        self.retcode = verdict.retcode
        self.retcode_name = verdict.name
        self.retryable = verdict.retryable
        prefix = f"{context} " if context else ""
        super().__init__(f"{prefix}{verdict.message}")


def refusal_from_result(res: object, context: str = "") -> MT5TradeRefused:
    """Build a classified refusal from an MT5 ``order_send`` result object."""
    retcode = getattr(res, "retcode", None)
    name = getattr(res, "retcode_name", None)
    if not isinstance(name, str):
        name = None
    if not isinstance(retcode, int):
        retcode = None
    return MT5TradeRefused(classify_retcode(retcode, name), context)