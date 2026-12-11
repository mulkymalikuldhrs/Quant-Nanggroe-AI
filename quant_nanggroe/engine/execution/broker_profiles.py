"""Broker identity and terminal-catalog symbol resolution.

QNA targets three MT5 brokers whose symbol conventions differ in ways that are
invisible to a strategy written against ``XAUUSD``:

===========  ==========================================================
Broker       Typical names
===========  ==========================================================
Exness       ``XAUUSDm``, ``XAUUSDm2``, ``XAUUSD.c``, ``XAUUSD.dm``
Valetax      ``XAUUSD.vx``, ``XAUUSD.vcx`` (lowercase suffix)
TickMill     ``XAUUSD``, ``XAUUSD.pro``, ``XAUUSDm``
===========  ==========================================================

The terminal's own symbol list is the authority. A profile's suffix hints are
only a ranking aid when the terminal hosts more than one plausible name for the
same pair. A pair the terminal does not host is never invented.

This module also owns the forex-only scope gate and deterministic account
selection. Account selection is intentionally fail-closed: with more than one
logged-in account and no explicit preference, it refuses to guess.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional, Sequence

from quant_nanggroe.utils.broker_symbols import (
    FOREX_CURRENCIES,
    forex_pair,
    is_forex_pair,
    split_suffix,
)

__all__ = [
    "AccountSelection",
    "BROKER_PROFILES",
    "BrokerIdentity",
    "BrokerProfile",
    "BrokerSymbolCatalog",
    "FOREX_CURRENCIES",
    "SymbolMatch",
    "detect_broker",
    "forex_pair",
    "is_forex_pair",
    "select_account",
]



# ── broker profiles ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class BrokerProfile:
    """Detection patterns and suffix hints for one supported broker."""

    broker_id: str
    display_name: str
    patterns: tuple[str, ...]
    #: Preferred suffix forms, in priority order. Compared case-insensitively.
    suffix_hints: tuple[str, ...] = ()

    @property
    def is_supported(self) -> bool:
        return self.broker_id != "unknown"

    def suffix_rank(self, suffix: str) -> int:
        """Index of ``suffix`` in the hint list; large when not a hint."""
        wanted = (suffix or "").lstrip(".").lower()
        for index, hint in enumerate(self.suffix_hints):
            if (hint or "").lstrip(".").lower() == wanted:
                return index
        return len(self.suffix_hints) + 100


UNKNOWN_PROFILE = BrokerProfile(
    broker_id="unknown",
    display_name="Unsupported broker",
    patterns=(),
    suffix_hints=(),
)

#: Order matters only for diagnostics; server and company are checked in turn.
#: Suffix hints are probes, never answers — the terminal catalog wins.
BROKER_PROFILES: tuple[BrokerProfile, ...] = (
    BrokerProfile(
        broker_id="exness",
        display_name="Exness",
        patterns=("exness",),
        suffix_hints=("m", "m2", "m5", ".c", "c", ".dm", "dm", ".m", ".pro", ".raw"),
    ),
    BrokerProfile(
        broker_id="valetax",
        display_name="Valetax",
        patterns=("valetax",),
        suffix_hints=(".vcx", "vcx", ".vx", "vx"),
    ),
    BrokerProfile(
        broker_id="tickmill",
        display_name="TickMill",
        patterns=("tickmill",),
        suffix_hints=("", ".pro", "pro", "m", ".m", ".c", "c"),
    ),
)


@dataclass(frozen=True)
class BrokerIdentity:
    """Result of matching a server/company/account label to a profile."""

    profile: BrokerProfile
    matched_field: str = ""
    matched_value: str = ""
    matched_pattern: str = ""

    @property
    def broker_id(self) -> str:
        return self.profile.broker_id

    @property
    def display_name(self) -> str:
        return self.profile.display_name

    @property
    def is_supported(self) -> bool:
        return self.profile.is_supported

    def to_dict(self) -> dict[str, Any]:
        return {
            "broker_id": self.broker_id,
            "display_name": self.display_name,
            "supported": self.is_supported,
            "matched_field": self.matched_field,
            "matched_value": self.matched_value,
            "matched_pattern": self.matched_pattern,
        }


UNKNOWN_IDENTITY = BrokerIdentity(UNKNOWN_PROFILE)


def detect_broker(
    server: str = "",
    company: str = "",
    name: str = "",
) -> BrokerIdentity:
    """Identify Exness / Valetax / TickMill from the fields a terminal reports.

    Server is checked before company before the account label. An unrecognised
    broker yields :data:`UNKNOWN_IDENTITY` with no suffix hints — QNA does not
    guess a conventions table for a broker it has not identified.
    """
    candidates = (
        ("server", server),
        ("company", company),
        ("name", name),
    )
    for field_name, raw in candidates:
        value = str(raw or "").strip()
        if not value:
            continue
        lowered = value.lower()
        for profile in BROKER_PROFILES:
            for pattern in profile.patterns:
                if pattern in lowered:
                    return BrokerIdentity(
                        profile=profile,
                        matched_field=field_name,
                        matched_value=value,
                        matched_pattern=pattern,
                    )
    return UNKNOWN_IDENTITY


# ── terminal catalog ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class SymbolMatch:
    """One resolved symbol and the evidence that selected it."""

    name: str
    canonical: str
    suffix: str
    trade_mode: Optional[int]
    source: str          # exact | broker_hint | observed_suffix
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "canonical": self.canonical,
            "suffix": self.suffix,
            "trade_mode": self.trade_mode,
            "source": self.source,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class _Entry:
    name: str
    canonical: str
    suffix: str
    trade_mode: Optional[int]

    @property
    def hosted_tradeable(self) -> bool:
        # None means the caller supplied names without modes: the terminal
        # still hosts it, but tradeability is unproven. Mode 0 is definitely
        # disabled and must never be chosen.
        return self.trade_mode is None or self.trade_mode > 0


def _coerce_mode(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if not text:
            return None
        aliases = {
            "disabled": 0,
            "longonly": 1,
            "long_only": 1,
            "shortonly": 2,
            "short_only": 2,
            "closeonly": 3,
            "close_only": 3,
            "full": 4,
        }
        if text in aliases:
            return aliases[text]
        try:
            return int(text)
        except ValueError:
            return 0
    return None


def _row_name_mode(key: str, value: Any) -> tuple[str, Optional[int]]:
    if isinstance(value, tuple) and value:
        return str(value[0] or key), _coerce_mode(value[1] if len(value) > 1 else None)
    if isinstance(value, Mapping):
        return str(value.get("name") or key), _coerce_mode(value.get("trade_mode"))
    if isinstance(value, int) and not isinstance(value, bool):
        return str(key), value
    if value is None:
        return str(key), None
    return str(getattr(value, "name", key) or key), _coerce_mode(
        getattr(value, "trade_mode", None)
    )


def _iter_symbol_rows(
    available: Iterable[Any] | Mapping[Any, Any]
) -> Iterable[tuple[str, Optional[int]]]:
    if isinstance(available, Mapping):
        for key, value in available.items():
            yield _row_name_mode(str(key), value)
        return
    for item in available:
        if isinstance(item, str):
            yield item, None
        elif isinstance(item, Mapping):
            yield str(item.get("name") or ""), _coerce_mode(item.get("trade_mode"))
        else:
            yield (
                str(getattr(item, "name", "") or ""),
                _coerce_mode(getattr(item, "trade_mode", None)),
            )


def _split_hosted(name: str, profile: BrokerProfile) -> Optional[tuple[str, str]]:
    """Split a hosted name into ``(canonical_pair, suffix)`` when safe.

    Dotted suffixes are accepted whenever the base is six letters. An
    unpunctuated uppercase tail is accepted only when the broker profile
    already lists that tail (``XAUUSDM`` on Exness); otherwise the name is
    left unresolved rather than manufacturing a pair from an index.
    """
    raw = str(name or "").strip()
    if not raw:
        return None
    if "." in raw:
        base, ext = raw.rsplit(".", 1)
        base = base.replace("-", "").upper()
        if len(base) == 6 and base.isalpha():
            return base, ext
        return None

    base, ext = split_suffix(raw)
    if ext:
        return (base, ext) if is_forex_pair(base) else None
    if len(base) == 6 and is_forex_pair(base):
        return base, ""

    # Uppercase appended suffix (XAUUSDM). Only a broker hint can license it.
    cleaned = raw.replace("-", "")
    if len(cleaned) > 6 and cleaned[:6].isalpha() and cleaned[:6].isupper():
        prefix, tail = cleaned[:6], cleaned[6:]
        if is_forex_pair(prefix) and profile.suffix_rank(tail) < len(profile.suffix_hints) + 100:
            return prefix, tail
    return None


def _requested_pair(symbol: str, profile: BrokerProfile) -> Optional[str]:
    raw = str(symbol or "").strip()
    if not raw:
        return None
    base, ext = split_suffix(raw)
    if ext and is_forex_pair(base):
        return base
    if is_forex_pair(base):
        return base

    cleaned = raw.replace("-", "").replace("_", "").replace("/", "")
    if cleaned.isalpha() and len(cleaned) == 6 and is_forex_pair(cleaned.upper()):
        return cleaned.upper()

    # Uppercase appended suffix: only accept when this broker lists it.
    if len(cleaned) > 6 and cleaned[:6].isalpha() and cleaned[:6].isupper():
        prefix, tail = cleaned[:6], cleaned[6:]
        if (
            is_forex_pair(prefix)
            and profile.suffix_rank(tail) < len(profile.suffix_hints) + 100
        ):
            return prefix
    return None


class BrokerSymbolCatalog:
    """Resolve canonical pairs against the terminal's hosted symbol list.

    Parameters
    ----------
    available:
        The terminal snapshot. Accepts the shapes QNA connectors expose:
        ``{lowercase_name: (name, trade_mode)}``, ``{name: mode}``, a list of
        names, or MT5-like objects with ``name``/``trade_mode``.
    server, company, name:
        Identity fields used to select a broker profile. Supply at least the
        server the account is logged into.
    profile:
        Override the detected profile (useful for tests and explicit routing).
    """

    def __init__(
        self,
        available: Iterable[Any] | Mapping[Any, Any],
        *,
        server: str = "",
        company: str = "",
        name: str = "",
        profile: Optional[BrokerProfile] = None,
    ) -> None:
        self.identity = detect_broker(server=server, company=company, name=name)
        self.profile = profile or self.identity.profile
        self._rows: dict[str, _Entry] = {}
        self._by_pair: dict[str, list[_Entry]] = {}
        self._suffix_counts: dict[str, int] = {}
        self._build(available)

    def _build(self, available: Iterable[Any] | Mapping[Any, Any]) -> None:
        for raw_name, mode in _iter_symbol_rows(available):
            name = str(raw_name or "").strip()
            if not name:
                continue
            split = _split_hosted(name, self.profile)
            if split is None:
                continue
            pair, suffix = split
            entry = _Entry(
                name=name,
                canonical=pair,
                suffix=suffix,
                trade_mode=mode,
            )
            self._rows[name.lower()] = entry
            self._by_pair.setdefault(pair, []).append(entry)
            key = (suffix or "").lower()
            self._suffix_counts[key] = self._suffix_counts.get(key, 0) + 1

    def resolve(self, symbol: str) -> Optional[SymbolMatch]:
        """Resolve one QNA symbol, or ``None`` when the terminal lacks it."""
        pair = _requested_pair(symbol, self.profile)
        if pair is None:
            return None

        raw_key = str(symbol or "").strip().replace("-", "").lower()
        exact = self._rows.get(raw_key)
        if exact is not None and exact.hosted_tradeable:
            return self._match(exact, "exact", "terminal hosts the requested name")

        candidates = [
            entry for entry in self._by_pair.get(pair, ()) if entry.hosted_tradeable
        ]
        if not candidates:
            return None

        ranked = sorted(
            candidates,
            key=lambda entry: (
                self.profile.suffix_rank(entry.suffix),
                -(entry.trade_mode or 0),
                -self._suffix_counts.get((entry.suffix or "").lower(), 0),
                len(entry.name),
                entry.name.lower(),
            ),
        )
        best = ranked[0]
        is_hint = (
            self.profile.suffix_rank(best.suffix)
            < len(self.profile.suffix_hints) + 100
        )
        source = "broker_hint" if is_hint else "observed_suffix"
        detail = (
            f"{self.profile.display_name} hint {best.suffix!r}"
            if is_hint
            else f"terminal suffix {best.suffix!r} "
            f"({self._suffix_counts.get((best.suffix or '').lower(), 0)} symbols)"
        )
        return self._match(best, source, detail)

    def resolve_name(self, symbol: str) -> Optional[str]:
        """Convenience wrapper returning only the hosted name (or ``None``)."""
        match = self.resolve(symbol)
        return match.name if match is not None else None

    @staticmethod
    def _match(entry: _Entry, source: str, detail: str) -> SymbolMatch:
        return SymbolMatch(
            name=entry.name,
            canonical=entry.canonical,
            suffix=entry.suffix,
            trade_mode=entry.trade_mode,
            source=source,
            detail=detail,
        )

    def observed_suffixes(self) -> dict[str, int]:
        """Suffix -> hosted symbol count, for operator diagnostics."""
        return dict(
            sorted(self._suffix_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        )

    def pairs(self) -> list[str]:
        return sorted(self._by_pair)


# ── deterministic account selection ─────────────────────────────────────


@dataclass(frozen=True)
class AccountSelection:
    """Outcome of choosing one account; ``account`` is None on refusal."""

    account: Any = None
    broker_id: str = "unknown"
    reason: str = "no_accounts"
    detail: str = ""
    candidates: tuple[Any, ...] = field(default_factory=tuple)

    @property
    def is_selected(self) -> bool:
        return self.account is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "login": getattr(self.account, "login", None),
            "server": getattr(self.account, "server", ""),
            "broker_id": self.broker_id,
            "reason": self.reason,
            "detail": self.detail,
            "candidates": [
                getattr(candidate, "login", None) for candidate in self.candidates
            ],
        }


def _identity_for(account: Any) -> BrokerIdentity:
    return detect_broker(
        server=str(getattr(account, "server", "") or ""),
        company=str(getattr(account, "company", "") or ""),
        name=str(getattr(account, "name", "") or ""),
    )


def _selection(
    account: Any,
    reason: str,
    detail: str,
    candidates: Sequence[Any],
) -> AccountSelection:
    return AccountSelection(
        account=account,
        broker_id=_identity_for(account).broker_id,
        reason=reason,
        detail=detail,
        candidates=tuple(candidates),
    )


def select_account(
    accounts: Sequence[Any],
    *,
    preferred_login: Optional[int] = None,
    preferred_broker: Optional[str] = None,
) -> AccountSelection:
    """Choose one account deterministically, refusing ambiguity.

    ``preferred_login`` wins over ``preferred_broker``. With neither, exactly
    one discovered account is selected automatically; two or more are
    ambiguous and return ``account=None`` rather than silently using scan
    order. Callers surface ``reason``/``detail`` to the operator.
    """
    all_accounts = tuple(accounts or ())
    if not all_accounts:
        return AccountSelection(
            reason="no_accounts",
            detail="no logged-in MT5/MT5X account was discovered",
        )

    candidates: tuple[Any, ...] = all_accounts
    if preferred_login is not None:
        try:
            wanted_login = int(preferred_login)
        except (TypeError, ValueError):
            return AccountSelection(
                reason="invalid_preferred_login",
                detail=f"preferred login {preferred_login!r} is not an integer",
                candidates=all_accounts,
            )
        candidates = tuple(
            account
            for account in all_accounts
            if int(getattr(account, "login", 0) or 0) == wanted_login
        )
        if not candidates:
            return AccountSelection(
                reason="preferred_login_not_found",
                detail=f"no discovered account has login {wanted_login}",
                candidates=all_accounts,
            )
        if len(candidates) > 1:
            return AccountSelection(
                reason="ambiguous",
                detail=f"login {wanted_login} appeared in more than one terminal",
                candidates=candidates,
            )
        return _selection(
            candidates[0],
            "preferred_login",
            f"QNA_ACCOUNT_LOGIN selected login {wanted_login}",
            all_accounts,
        )

    if preferred_broker:
        wanted = str(preferred_broker).strip().lower()
        if wanted not in {profile.broker_id for profile in BROKER_PROFILES}:
            return AccountSelection(
                reason="unsupported_preferred_broker",
                detail=(
                    f"preferred broker {preferred_broker!r} is not one of "
                    "exness/valetax/tickmill"
                ),
                candidates=all_accounts,
            )
        candidates = tuple(
            account
            for account in all_accounts
            if _identity_for(account).broker_id == wanted
        )
        if not candidates:
            return AccountSelection(
                reason="preferred_broker_not_found",
                detail=f"no discovered account belongs to {wanted}",
                candidates=all_accounts,
            )
        if len(candidates) > 1:
            return AccountSelection(
                reason="ambiguous",
                detail=(
                    f"{len(candidates)} accounts belong to {wanted}; "
                    "set QNA_ACCOUNT_LOGIN to choose one"
                ),
                candidates=candidates,
            )
        return _selection(
            candidates[0],
            "preferred_broker",
            f"QNA_ACCOUNT_BROKER selected {wanted}",
            all_accounts,
        )

    if len(all_accounts) == 1:
        return _selection(
            all_accounts[0],
            "single_candidate",
            "exactly one discovered account",
            all_accounts,
        )
    return AccountSelection(
        reason="ambiguous",
        detail=(
            f"{len(all_accounts)} accounts are logged in; set QNA_ACCOUNT_LOGIN "
            "or QNA_ACCOUNT_BROKER instead of relying on scan order"
        ),
        candidates=all_accounts,
    )
