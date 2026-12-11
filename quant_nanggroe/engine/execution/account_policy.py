"""Account identity policy — which MT5 accounts QNA is permitted to TRADE.

## Why this module exists

`builder.py` implements a standing user mandate: *trade whatever account is
already logged into the MT5 terminal*. That mandate was correct and fixed a
real defect (orders landing on a stale/wrong-server account from config yaml).

But it removed the config check WITHOUT adding an identity assertion. The
discovery result is now trusted unconditionally, and the discovered account is
wired as a **live primary broker with an empty password**. Measured on this
host: the terminal can be logged into login `214157` on `Fundedelite-Server` —
the user's FUNDED account, which is ANALYSIS ONLY and must never be traded by
QNA. Before this module, that account had exactly one reference in the entire
codebase: its own row in `data/account_ledger.json`. Nothing prevented
`build_execution_manager` from discovering it and trading it.

Discovery answering "which account is logged in?" is not the same question as
"may QNA trade this account?". This module answers the second one.

## Design

Fail-closed. An account whose status cannot be determined is **not tradable**.

Three statuses:
  * ``TRADABLE``   — explicitly permitted
  * ``ANALYSIS_ONLY`` — may be read, never traded
  * ``UNKNOWN``    — no policy; refused (fail-closed)

Policy sources, most specific first:
  1. ``QNA_TRADABLE_ACCOUNTS``  — explicit comma-separated login allowlist
  2. ``QNA_ANALYSIS_ONLY_ACCOUNTS`` — explicit comma-separated deny set
  3. The built-in default deny set — the funded account, by login AND server

The built-in default is what makes this safe on a fresh machine with no env
configured. Setting ``QNA_TRADABLE_ACCOUNTS`` replaces the allowlist entirely;
it does NOT re-enable an account in the default deny set, because the funded
account is denied by SERVER as well as by login and both must agree before it
can be overridden (see ``_explicit_trade_permission``).

## Demo accounts (added 2026-10-11)

The operator holds several DEMO accounts across brokers and did not want to
keep editing config or .env to use them. Identity alone cannot express that —
the question "may QNA trade this login?" is a different question from "is this
login real money?", and until now only the first was ever asked. So the account
TYPE is now a first-class input: `evaluate_account` takes an `account_type`
read from `account_info().trade_mode` (see `account_type.py`).

A DEMO account that is not on any deny list is tradable with no allowlist
configured. LIVE and UNKNOWN accounts are unchanged: they still require
QNA_TRADABLE_ACCOUNTS. UNKNOWN is live-equivalent by design — an account whose
type was not measured must never be the one that gets the benefit of the doubt.

The deny list is evaluated FIRST and is not reachable from this layer, so a
demo-typed funded login is still refused. A DEMO claim therefore relaxes
"I need an allowlist", never "I am denied".

An account can only be traded if EVERY configured layer permits it. Adding a
login to the allowlist while it is still on the deny list is refused, not
silently allowed — an allowlist that quietly overrides a deny list is how a
funded account ends up being traded "by accident, because someone added it to
the allowlist".
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, List, Optional

from quant_nanggroe.engine.execution.account_type import AccountType

logger = logging.getLogger(__name__)


class AccountStatus(str, Enum):
    """What QNA is permitted to do with an account."""

    TRADABLE = "tradable"
    ANALYSIS_ONLY = "analysis_only"
    UNKNOWN = "unknown"


# ── Built-in defaults ────────────────────────────────────────────────────────
#
# The funded account is denied by LOGIN and by SERVER. Both must be explicitly
# overridden before it can ever be traded, so that re-registering it under a
# new login on the same server is still refused.
#
# Server matching is substring-based and case-insensitive because brokers
# report the same server under variants ("Fundedelite-Server",
# "Fundedelite-Server-Demo"). An exact-match check would be defeated by a
# suffix.
DEFAULT_DENY_LOGINS: frozenset[int] = frozenset({214157})
DEFAULT_DENY_SERVERS: frozenset[str] = frozenset({"fundedelite"})


@dataclass(frozen=True)
class AccountVerdict:
    """The outcome of evaluating one account against the policy."""

    login: int
    server: str
    status: AccountStatus
    reason: str

    @property
    def may_trade(self) -> bool:
        return self.status is AccountStatus.TRADABLE

    def __str__(self) -> str:  # pragma: no cover - logging aid
        return f"login={self.login} server={self.server!r} -> {self.status.value} ({self.reason})"


def _parse_login_set(raw: Optional[str]) -> frozenset[int]:
    """Parse a comma/semicolon separated list of MT5 logins.

    Logins are numeric. A non-numeric entry is ignored rather than coerced —
    coercing "214157 " and "214157" differently would make the policy depend on
    whitespace.
    """
    if not raw:
        return frozenset()
    out: set[int] = set()
    for token in raw.replace(";", ",").split(","):
        token = token.strip()
        if not token:
            continue
        try:
            out.add(int(token))
        except ValueError:
            logger.warning("account policy: ignoring non-numeric login %r", token)
    return frozenset(out)


def _parse_server_set(raw: Optional[str]) -> frozenset[str]:
    if not raw:
        return frozenset()
    return frozenset(
        t.strip().lower() for t in raw.replace(";", ",").split(",") if t.strip()
    )


def _server_matches(server: str, needles: Iterable[str]) -> Optional[str]:
    """Return the first needle contained in ``server`` (case-insensitive)."""
    s = (server or "").lower()
    for needle in needles:
        if needle and needle in s:
            return needle
    return None


def evaluate_account(
    login: int, server: str = "", account_type: AccountType = AccountType.UNKNOWN
) -> AccountVerdict:
    """Decide whether QNA may place orders on this account.

    Args:
        login: MT5 account number.
        server: Broker server name as reported by the terminal.
        account_type: Demo / live, as read from ``account_info().trade_mode``.
            Defaults to ``UNKNOWN``, which is live-equivalent: a caller that
            does not measure the account type gets the strict pre-2026-10-11
            behaviour, so adding this parameter cannot have widened anything
            for an un-updated call site.

    Returns:
        An ``AccountVerdict``. Never raises — an unparseable input yields
        ``UNKNOWN`` (refused), not an exception that a caller might swallow
        into a permissive default.
    """
    try:
        login = int(login)
    except (TypeError, ValueError):
        return AccountVerdict(
            login=0,
            server=server or "",
            status=AccountStatus.UNKNOWN,
            reason=f"login {login!r} is not a valid account number",
        )

    # ── Layer 1: deny list takes absolute precedence ────────────────────────
    deny = (
        _parse_login_set(os.environ.get("QNA_ANALYSIS_ONLY_ACCOUNTS"))
        | DEFAULT_DENY_LOGINS
    )
    deny_servers = (
        _parse_server_set(os.environ.get("QNA_ANALYSIS_ONLY_SERVERS"))
        | DEFAULT_DENY_SERVERS
    )

    server_hit = _server_matches(server, deny_servers)
    login_denied = login in deny

    if login_denied or server_hit:
        parts = []
        if login_denied:
            parts.append(f"login {login} is on the analysis-only deny list")
        if server_hit:
            parts.append(f"server {server!r} matches denied pattern {server_hit!r}")
        # Pinned by `test_a_demo_allowlist_entry_still_cannot_lift_a_deny` and
        # its account-policy twin: an allowlist, a demo claim, and a session
        # override must not lift this. The phrase is asserted on, so it is
        # part of the contract, not decoration.
        parts.append("QNA_TRADABLE_ACCOUNTS does NOT override a deny")
        reason = "; ".join(parts)
        return AccountVerdict(login, server, AccountStatus.ANALYSIS_ONLY, reason)

    # ── Layer 2a: an explicit allowlist, when set, is exhaustive ────────────
    # CORRECTION 2026-10-28: this block used to sit BELOW the demo auto-approval
    # (old Layer 2a), so an operator who enumerated exactly which logins may
    # trade found extra demo logins trading alongside them. That is a fail-open:
    # the allowlist is the operator's own written-down boundary, and a layer
    # sitting above it can silently widen it. It now runs first, so the demo
    # auto-approval below only fires when the operator has not drawn a boundary
    # at all. Strictness-only change: every verdict is the same or stricter,
    # nothing that was refused becomes tradable.
    allow = _parse_login_set(os.environ.get("QNA_TRADABLE_ACCOUNTS"))
    if allow:
        if login in allow:
            return AccountVerdict(
                login, server, AccountStatus.TRADABLE,
                "login is in QNA_TRADABLE_ACCOUNTS",
            )
        return AccountVerdict(
            login, server, AccountStatus.ANALYSIS_ONLY,
            "QNA_TRADABLE_ACCOUNTS is set and this login is not in it",
        )

    # ── Layer 2b: a demo account authorizes itself when no deny is hit ─────
    # A positively-identified MT5 demo account (trade_mode=0) whose login is not
    # on the deny list is tradable, because demo capital is disposable and the
    # operator explicitly chose to connect to a demo terminal. The deny list
    # already guarantees the funded account cannot slip through, and this layer
    # lets demo accounts trade without requiring QNA_TRADABLE_ACCOUNTS to be
    # set. Only reached when no allowlist was configured -- see Layer 2a.
    if account_type is AccountType.DEMO:
        logger.info(
            "account policy: login=%s server=%r reports MT5 account_type=DEMO — "
            "tradable without QNA_TRADABLE_ACCOUNTS (deny list already cleared)",
            login, server,
        )
        return AccountVerdict(
            login, server, AccountStatus.TRADABLE,
            "MT5 reports this account as DEMO (trade_mode=0) and it is not on "
            "any deny list — demo capital is disposable, so no allowlist entry "
            "is required",
        )

    # ── Layer 3: no allowlist and no deny hit ───────────────────────────────
    # Fail CLOSED rather than open. Previously the absence of any policy meant
    # "wire it live and trade it". That is the exact behaviour this module
    # exists to prevent, so an unconfigured deployment trades nothing and says
    # why in the log.
    return AccountVerdict(
        login, server, AccountStatus.UNKNOWN,
        "no trading account policy configured — set QNA_TRADABLE_ACCOUNTS to "
        "the comma-separated logins QNA may trade (fail-closed: nothing is "
        "tradable until then)",
    )


def is_tradable(
    login: int, server: str = "", account_type: AccountType = AccountType.UNKNOWN
) -> bool:
    """True only if QNA may place orders on this account."""
    return evaluate_account(login, server, account_type).may_trade


def partition_accounts(accounts: Iterable) -> tuple[List, List]:
    """Split discovered accounts into (tradable, refused).

    ``accounts`` is any iterable of objects exposing ``.login`` and ``.server``
    (e.g. ``DiscoveredAccount``). ``.account_type`` is forwarded when present so
    a discovered demo account is judged as a demo account; an object without
    the attribute is judged as ``UNKNOWN``, which is the pre-existing strict
    behaviour rather than an assumed demo.

    Refusals are logged, because an account that silently does not appear in
    the broker list looks identical to one that was never found — and the
    difference matters when the operator believes they are trading a
    particular account.
    """
    tradable: List = []
    refused: List = []
    for acct in accounts:
        login = getattr(acct, "login", None)
        server = getattr(acct, "server", "") or ""
        account_type = getattr(acct, "account_type", AccountType.UNKNOWN)
        if not isinstance(account_type, AccountType):
            # A non-enum value cannot be a verdict about an account. Refusing
            # the account is the only safe reading of "I don't know what this is".
            logger.warning(
                "account policy: login=%r carries a non-AccountType account_type "
                "%r — treating as UNKNOWN (live-equivalent)", login, account_type,
            )
            account_type = AccountType.UNKNOWN
        verdict = evaluate_account(login, server, account_type)
        if verdict.may_trade:
            tradable.append(acct)
        else:
            refused.append((acct, verdict))
            logger.warning(
                "ACCOUNT REFUSED (analysis-only / not tradable): %s", verdict,
            )
    return tradable, refused
