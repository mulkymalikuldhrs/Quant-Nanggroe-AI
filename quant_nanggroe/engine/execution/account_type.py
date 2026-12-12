"""MT5 account type — the demo/live fact that nothing was reading.

## Why this module exists

Account *identity* was policed (`account_policy.py`: which login may trade) but
account *type* was not read anywhere. `DiscoveredAccount` was built from
login/server/name/equity/balance/currency and never looked at
``account_info().trade_mode``, so the system had no way to distinguish a
disposable demo account from a funded one. Every safety decision that needs
"is this real money?" — the account allowlist, the OOS edge gate — was
therefore structurally incapable of making one.

## The field, verified against the installed package

``MetaTrader5.account_info()`` returns a namedtuple whose ``trade_mode``
field carries the account type. Verified on this host against the installed
``MetaTrader5`` build (version string ``5.0.5735``), by initializing the
already-logged-in terminal read-only and reading every field of the returned
namedtuple:

    >>> import MetaTrader5 as mt5
    >>> mt5.ACCOUNT_TRADE_MODE_DEMO, mt5.ACCOUNT_TRADE_MODE_CONTEST, mt5.ACCOUNT_TRADE_MODE_REAL
    (0, 1, 2)
    >>> info = mt5.account_info()
    >>> info.login, info.server, info.trade_mode
    (113901763, 'MetaQuotes-Demo', 0)

Source of the constant values: the ``MetaTrader5`` module itself —
``mt5.ACCOUNT_TRADE_MODE_DEMO == 0``, ``mt5.ACCOUNT_TRADE_MODE_CONTEST == 1``,
``mt5.ACCOUNT_TRADE_MODE_REAL == 2``. MQL5's documentation defines the same
three. There is **no** ``account_type`` field on this namedtuple, and this
build exports no ``ACCOUNT_TRADE_MODE_EXPERT`` constant; other builds may add
one. An unrecognised integer therefore maps to ``UNKNOWN``.

## Fail-closed

``UNKNOWN`` is treated as live-equivalent everywhere: it is never
demo-eligible. A missing field, a ``None``, a non-integer, or an integer this
build does not define all produce ``UNKNOWN`` and a denial. There is no code
path in which an unresolved account type becomes a permissive one — the
asymmetry is the whole point of the module.
"""

from __future__ import annotations

import logging
from enum import Enum

logger = logging.getLogger(__name__)


class AccountType(str, Enum):
    """What kind of account MT5 says this is.

    ``UNKNOWN`` is not a "maybe demo". It is the refusal bucket: it exists so
    that an unmeasured account type can be handled by the same code as a real
    one rather than by a different branch that happens to be permissive.
    """

    DEMO = "demo"
    CONTEST = "contest"
    LIVE = "live"
    UNKNOWN = "unknown"

    @property
    def is_demo(self) -> bool:
        """True only for a positively identified demo account.

        CONTEST is deliberately NOT demo. A contest account is a stepping
        stone to a real one and is not what this system was asked to trade, so
        it stays behind the explicit allowlist like any other live capital.
        """
        return self is AccountType.DEMO

    @property
    def is_live_equivalent(self) -> bool:
        """True for everything that is not a positively identified demo account.

        This is the conservative bucket: LIVE and UNKNOWN both live here, so a
        caller that gates on ``is_live_equivalent`` cannot accidentally treat
        "we could not tell" as permission.
        """
        return not self.is_demo


#: MT5's documented ``trade_mode`` values. Read off the installed
#: ``MetaTrader5`` module and cross-checked against the field this host's
#: terminal actually reported (see the module docstring).
_TRADE_MODE_DEMO = 0
_TRADE_MODE_CONTEST = 1
_TRADE_MODE_REAL = 2

_TRADE_MODE_MAP: dict[int, AccountType] = {
    _TRADE_MODE_DEMO: AccountType.DEMO,
    _TRADE_MODE_CONTEST: AccountType.CONTEST,
    _TRADE_MODE_REAL: AccountType.LIVE,
}


def classify_account_type(raw: object) -> AccountType:
    """Map an MT5 ``account_info().trade_mode`` value to an ``AccountType``.

    Every failure mode — the attribute being absent (the caller passes
    ``None``), ``None``, a bool, a string, a float, or an integer this MT5
    build does not define — returns ``UNKNOWN``. Nothing here can raise, and
    nothing here can return ``DEMO`` without an exact integer match against
    ``ACCOUNT_TRADE_MODE_DEMO``.
    """
    if raw is None:
        return AccountType.UNKNOWN
    # bool is an int subclass; True would otherwise classify as CONTEST.
    if isinstance(raw, bool):
        logger.warning(
            "account type: %r is a bool, not an MT5 trade_mode — treating as UNKNOWN",
            raw,
        )
        return AccountType.UNKNOWN
    if not isinstance(raw, int):
        logger.warning(
            "account type: %r is not an int MT5 trade_mode — treating as UNKNOWN",
            raw,
        )
        return AccountType.UNKNOWN
    resolved = _TRADE_MODE_MAP.get(raw)
    if resolved is None:
        # e.g. ACCOUNT_TRADE_MODE_EXPERT on a build that defines it. Denied
        # rather than guessed: an account type we cannot name is not one we
        # are willing to treat as disposable.
        logger.warning(
            "account type: unrecognised MT5 trade_mode=%r — treating as UNKNOWN "
            "(live-equivalent, not demo-eligible)",
            raw,
        )
        return AccountType.UNKNOWN
    return resolved


def account_type_from_info(info: object) -> AccountType:
    """Read the account type off an ``account_info()`` namedtuple.

    Tolerant of a terminal (or a test double) that does not carry the field at
    all: the absent attribute is ``UNKNOWN``, not an exception.
    """
    return classify_account_type(getattr(info, "trade_mode", None))