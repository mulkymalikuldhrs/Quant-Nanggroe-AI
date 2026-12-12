"""Fail-closed trading permission gate.

Separates "may this strategy trade?" (this module) from "is the book losing
money?" (KillSwitch). Deny is the default: any error resolving, parsing or
validating evidence returns a denial with an explicit reason code, never a
raise and never an inferred permission.

Thresholds are constants here on purpose. They are deliberately NOT derived from
/api/risk-config, which is writable at runtime -- a safety threshold must not be
movable by the same interface that moves the limits it guards.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from quant_nanggroe.engine.execution.account_type import AccountType
from quant_nanggroe.utils.market_calendar import session_verdict

logger = logging.getLogger(__name__)

#: Minimum out-of-sample profit factor to permit trading.
MIN_OOS_PROFIT_FACTOR = 1.30
#: Minimum out-of-sample trade count to permit trading.
MIN_OOS_TRADES = 200
#: Sanity ceiling on the sample count. A journal with more than this many
#: OOS trades is a data error, not a strategy, and must not grant permission.
MAX_PLAUSIBLE_OOS_TRADES = 1_000_000
#: Maximum age (days) for OOS evidence before it is considered stale.
#: Evidence older than this must be re-measured; a stale edge is not permission.
MAX_EVIDENCE_AGE_DAYS = 90
#: Evidence key that declares which accounting basis ``oos_profit_factor`` is
#: measured on. Required: without it the number has no defined meaning, and
#: MIN_OOS_PROFIT_FACTOR cannot honestly be applied to it.
OOS_PROFIT_FACTOR_BASIS_KEY = "oos_profit_factor_basis"
#: The only basis this gate will accept. A gross profit factor can clear
#: MIN_OOS_PROFIT_FACTOR while the net figure sits below it -- comparing a
#: gross number against a net threshold launders the cost of trading into a
#: permission to trade.
REQUIRED_OOS_BASIS = "net"

# ── Evidence schema v2 (T1.3, 2026-10-23) ────────────────────────────────────
# The 2026-10-23 audit found every prior admission invalid: evidence produced
# in-sample, one producer behind two "independent" series, a gross profit
# factor priced against the net threshold, and producers self-writing the map.
# Schema v1 (a bare net PF + trade count) cannot distinguish any of those
# failures, so from now on an entry must carry the walk-forward proof fields
# below or it is refused wholesale. Thresholds 1.30/200 are UNCHANGED — v2 adds
# admissibility requirements, it does not move the bar it already had.
#: Entry key that tags which evidence schema the entry was produced under.
EVIDENCE_SCHEMA_KEY = "evidence_schema"
#: The only schema whose entries this gate admits.
EVIDENCE_SCHEMA_V2 = "v2"
#: Floor for the Deflated Sharpe Ratio. A DSR at or below zero means the
#: measured "edge" is indistinguishable from luck once multiple-testing is
#: priced in — it is not a tuning target, it is the honesty floor.
MIN_DSR = 0.0
#: Ceiling for the Probability of Backtest Overfitting. Above a coin flip the
#: selection process is more likely to have picked noise than signal.
MAX_PBO = 0.5
#: Entry key holding the sha256 of the canonical trade list (see
#: ``trade_list_sha256``). Two producers claiming the same trades produce the
#: same hash, which is what lets the promote writer (T1.4) catch duplicates.
TRADE_LIST_HASH_KEY = "trade_list_sha256"
#: Evidence file name, resolved under <repo>/data/.
PERMISSION_FILENAME = "trading_permission.json"
#: Entry key listing the symbols the evidence was measured on. The order path
#: passes the venue symbol; the gate refuses a strategy whose evidence did not
#: cover that symbol. Without this, a strategy validated on EURUSD could trade
#: GBPUSD or a crypto pair on the same admission.
SYMBOL_SCOPE_KEY = "symbols"

#: Demo-only strategies permitted to trade WITHOUT OOS evidence. Unset (the
#: default) means no strategy qualifies, so the relaxation is deny-by-default
#: and a demo account is governed by exactly the same OOS bar as a live one
#: until the operator names a strategy here. Comma/semicolon separated.
DEMO_STRATEGIES_ENV = "QNA_DEMO_STRATEGIES"


class TradingPermissionDenied(PermissionError):
    """Raised when trading is attempted without validated evidence."""

    def __init__(self, reason: str, strategy: Optional[str] = None) -> None:
        self.reason = reason
        self.strategy = strategy
        super().__init__(f"trading denied for {strategy!r}: {reason}")


@dataclass(frozen=True)
class TradingPermission:
    allowed: bool
    reason: str
    strategy: Optional[str] = None
    oos_profit_factor: Optional[float] = None
    oos_trades: Optional[int] = None
    evidence: Dict[str, Any] = field(default_factory=dict)

    def enforce(self) -> None:
        """Raise unless this permission allows trading."""
        if not self.allowed:
            raise TradingPermissionDenied(self.reason, self.strategy)


def _is_version_1(value: Any) -> bool:
    """True only for a genuine integer 1.

    `True == 1` in Python, so a naive `value != 1` check accepts
    `{"version": true}` and lets a malformed file through the version gate.
    bool is explicitly excluded.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value == 1


def _as_number(value: Any) -> Optional[float]:
    """Coerce only genuine JSON numbers. Strings and bools are rejected.

    `float(" 1.4 ")` == 1.4 and `float(True)` == 1.0, so coercing untrusted
    values with float() would accept padded strings and booleans.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _is_sha256_hex(value: Any) -> bool:
    """True only for a lowercase 64-character sha256 hex digest.

    The hash is the dedup primitive: if the gate accepted any 64-char string,
    a producer could satisfy the field with garbage and the promote writer's
    duplicate detection would have nothing real to compare.
    """
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def canonical_symbol(value: Any) -> Optional[str]:
    """Canonicalise a venue/evidence symbol for scope comparison.

    This is deliberately format-tolerant, not a validator: ``EUR/USD``,
    ``EURUSD``, ``eur-usd`` and ``EURUSD=X`` all map to ``EURUSD`` so the
    evidence writer and the broker agree without sharing a symbol table.
    Returns ``None`` for anything that is not a non-empty alphanumeric token.
    """
    if not isinstance(value, str):
        return None
    token = value.strip().upper()
    if not token:
        return None
    token = re.sub(r"\.(?:VX|FX|CASH|SPOT|DM)$", "", token)
    if token.endswith("=X"):
        token = token[:-2]
    token = re.sub(r"[\s/_\-.=]", "", token)
    if len(token) < 3 or not token.isalnum():
        return None
    return token


def symbol_scope_verdict(entry: Dict[str, Any], symbol: Optional[str]) -> Optional[str]:
    """Return a refusal code when ``symbol`` is outside the entry's scope.

    ``symbol=None`` preserves the historical strategy-only gate for callers
    that are not placing an order (health checks, status pages). The order path
    MUST pass the venue symbol; when it does, an entry without a valid
    ``symbols`` list is refused rather than assumed to cover everything.
    """
    if symbol is None:
        return None
    declared = entry.get(SYMBOL_SCOPE_KEY)
    if (
        not isinstance(declared, list)
        or not declared
        or not all(isinstance(item, str) and item.strip() for item in declared)
    ):
        return "SYMBOL_SCOPE_REQUIRED"
    requested = canonical_symbol(symbol)
    if requested is None:
        return "SYMBOL_INVALID"
    canonical_declared = [canonical_symbol(item) for item in declared]
    if any(item is None for item in canonical_declared):
        return "SYMBOL_SCOPE_MALFORMED"
    if requested not in canonical_declared:
        return "SYMBOL_NOT_PERMITTED"
    return None


def trade_list_sha256(trades: Any) -> str:
    """Canonical sha256 over a trade list — the ONE definition of the dedup hash.

    Canonicalisation is order-insensitive (rows are individually serialised
    with sorted keys, then the sorted row strings are hashed), so the same set
    of trades yields the same hash regardless of the order a producer happened
    to read them in, while any change to any trade changes the hash. The
    promote writer (T1.4) must call THIS function — a second hash definition
    would silently make two "identical" lists compare unequal and the dedup
    gate would be checking nothing.
    """
    if not isinstance(trades, (list, tuple)):
        raise TypeError("trade list must be a list of trade mappings")
    rows = sorted(
        json.dumps(t, sort_keys=True, separators=(",", ":"), default=str)
        for t in trades
    )
    payload = json.dumps(rows, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _default_path() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / PERMISSION_FILENAME


def load_permission(path: Optional[Path] = None) -> TradingPermission:
    """Load validation evidence. Every failure mode is a denial, never a raise."""
    target = Path(path) if path is not None else _default_path()
    if not target.exists():
        return TradingPermission(False, "EVIDENCE_FILE_MISSING")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return TradingPermission(False, "EVIDENCE_FILE_UNREADABLE")
    if not isinstance(payload, dict) or not _is_version_1(payload.get("version")):
        return TradingPermission(False, "EVIDENCE_FILE_INVALID")
    strategies = payload.get("strategies")
    if not isinstance(strategies, dict) or not strategies:
        return TradingPermission(False, "NO_STRATEGY_VALIDATED")
    return TradingPermission(True, "EVIDENCE_LOADED", evidence=payload)


def evaluate_permission(
    perm: TradingPermission,
    strategy: Optional[str],
    path: Optional[Path] = None,
    *,
    symbol: Optional[str] = None,
) -> TradingPermission:
    """Decide whether `strategy` may trade. Unknown strategy => deny.

    Every validated entry must declare ``oos_profit_factor_basis`` and declare
    it ``"net"``. A profit factor with no declared basis is a number of
    unknown provenance, and this gate is fail-closed: it denies rather than
    assuming the favourable reading.

    Legacy (schema-independent) refusals, in check order:
    ``STRATEGY_NOT_IN_EVIDENCE``, ``OOS_PROFIT_FACTOR_MISSING``,
    ``OOS_SAMPLE_MISSING``, ``EVIDENCE_MALFORMED``,
    ``OOS_PROFIT_FACTOR_NOT_FINITE``, ``OOS_SAMPLE_IMPLAUSIBLE``,
    ``OOS_SAMPLE_TOO_SMALL``, ``OOS_BASIS_MISSING``, ``OOS_BASIS_NOT_NET``,
    ``OOS_PROFIT_FACTOR_BELOW_THRESHOLD``.

    Schema-v2 refusals (T1.3, 2026-10-23), in check order:
    ``EVIDENCE_SCHEMA_V2_REQUIRED``, ``WF_REFIT_PER_FOLD_REQUIRED``,
    ``WF_SPLIT_FIELDS_REQUIRED``, ``WF_PURGE_EMBARGO_INSUFFICIENT``,
    ``GROSS_NET_BOTH_REQUIRED``, ``DSR_REQUIRED``, ``DSR_NOT_POSITIVE``,
    ``PBO_REQUIRED``, ``PBO_TOO_HIGH``, ``TRADE_LIST_HASH_REQUIRED``,
    ``TRADE_LIST_HASH_MALFORMED``. A v1-shaped entry that would have passed
    v1 is refused wholesale: without the walk-forward proof fields it is
    indistinguishable from the in-sample admissions the audit invalidated.

    Symbol scope is checked when ``symbol`` is supplied by the order path:
    ``SYMBOL_SCOPE_REQUIRED``, ``SYMBOL_INVALID``, ``SYMBOL_SCOPE_MALFORMED``,
    ``SYMBOL_NOT_PERMITTED``. Omitting ``symbol`` preserves the strategy-only
    health/status behaviour; it is not a permit for an order.
    """
    if not perm.allowed:
        # Preserve the subject so the denial names the strategy that was
        # actually refused, not just the file-level reason.
        #
        # The file-level reason is deliberately NOT translated into a
        # per-strategy one here. `NO_STRATEGY_VALIDATED` says something a
        # map-miss cannot: the whole map is empty, so the refusal is not
        # about this name. Rewriting it would hide a closed gate behind a
        # per-strategy message, and `evaluate_permission` already reports
        # the subject either way. Pinned by
        # `test_denial_names_the_strategy_that_was_refused`.
        if strategy and perm.strategy is None:
            return TradingPermission(perm.allowed, perm.reason, strategy=strategy)
        return perm
    if not strategy:
        return TradingPermission(False, "NO_STRATEGY_NAMED")
    entry = perm.evidence.get("strategies", {}).get(strategy)
    if not isinstance(entry, dict):
        return TradingPermission(False, "STRATEGY_NOT_IN_EVIDENCE", strategy=strategy)

    scope_refusal = symbol_scope_verdict(entry, symbol)
    if scope_refusal is not None:
        return TradingPermission(False, scope_refusal, strategy=strategy)

    raw_pf = entry.get("oos_profit_factor")
    raw_n = entry.get("oos_trades")
    if raw_pf is None:
        return TradingPermission(False, "OOS_PROFIT_FACTOR_MISSING", strategy=strategy)
    if raw_n is None:
        return TradingPermission(False, "OOS_SAMPLE_MISSING", strategy=strategy)

    pf = _as_number(raw_pf)
    n = _as_number(raw_n)
    if pf is None or n is None:
        return TradingPermission(False, "EVIDENCE_MALFORMED", strategy=strategy)
    if not math.isfinite(pf):
        # Every ordered comparison against NaN is False, so `nan < 1.30` would
        # sail through the threshold check. Infinity would too. Reject both
        # before any comparison happens.
        return TradingPermission(
            False, "OOS_PROFIT_FACTOR_NOT_FINITE", strategy, pf, None, perm.evidence
        )
    if not math.isfinite(n) or n != int(n):
        return TradingPermission(
            False, "EVIDENCE_MALFORMED", strategy, pf, None, perm.evidence
        )
    trades = int(n)
    if trades > MAX_PLAUSIBLE_OOS_TRADES:
        return TradingPermission(
            False, "OOS_SAMPLE_IMPLAUSIBLE", strategy, pf, trades, perm.evidence
        )
    if trades < MIN_OOS_TRADES:
        return TradingPermission(
            False, "OOS_SAMPLE_TOO_SMALL", strategy, pf, trades, perm.evidence
        )

    # The accounting basis is checked AFTER the numbers are known well-formed
    # but BEFORE the profit factor is compared to the threshold. Order matters:
    # a malformed sample or a non-finite factor must keep reporting its own
    # reason, or the oracle that hunts those fail-opens starts learning to
    # accept "OOS_BASIS_NOT_NET" as a pass. But a factor that is well-formed
    # and clears the sample floor still has no meaning until the evidence says
    # what it is measured on, and the only basis this gate will price against a
    # net threshold is net.
    basis = entry.get(OOS_PROFIT_FACTOR_BASIS_KEY)
    if basis is None:
        return TradingPermission(
            False, "OOS_BASIS_MISSING", strategy, pf, trades, perm.evidence
        )
    if basis != REQUIRED_OOS_BASIS:
        return TradingPermission(
            False, "OOS_BASIS_NOT_NET", strategy, pf, trades, perm.evidence
        )
    if pf < MIN_OOS_PROFIT_FACTOR:
        return TradingPermission(
            False, "OOS_PROFIT_FACTOR_BELOW_THRESHOLD", strategy, pf, trades, perm.evidence
        )

    # ── Evidence schema v2 ───────────────────────────────────────────────────
    # Checked AFTER the legacy field checks so a v1-shaped entry that is
    # malformed/too small/below threshold keeps reporting its specific legacy
    # reason, and only a v1 entry that would have PASSED v1 is now told the
    # real problem: it is not admissible evidence at all. Each refusal names
    # exactly which proof field is absent or broken, so a regression names
    # itself instead of hiding behind a generic denial.
    if entry.get(EVIDENCE_SCHEMA_KEY) != EVIDENCE_SCHEMA_V2:
        return TradingPermission(
            False, "EVIDENCE_SCHEMA_V2_REQUIRED", strategy, pf, trades, perm.evidence
        )
    if entry.get("wf_refit_per_fold") is not True:
        # `is not True` on purpose: 1 == True in Python, and a producer writing
        # 1 must not satisfy a proof field with a truthy accident.
        return TradingPermission(
            False, "WF_REFIT_PER_FOLD_REQUIRED", strategy, pf, trades, perm.evidence
        )

    warmup = _as_number(entry.get("wf_warmup_bars"))
    purge = _as_number(entry.get("wf_purge_bars"))
    embargo = _as_number(entry.get("wf_embargo_bars"))
    # isfinite BEFORE int(v): JSON can carry NaN/Infinity (python json.loads
    # accepts them), _as_number passes them through, and int(NaN) raises
    # ValueError / int(Infinity) OverflowError — a crash on refuse instead of
    # the WF_SPLIT_FIELDS_REQUIRED denial (opencode audit 2026-10-26).
    if (
        None in (warmup, purge, embargo)
        or any(not math.isfinite(v) for v in (warmup, purge, embargo))
        or any(v != int(v) for v in (warmup, purge, embargo))
    ):
        return TradingPermission(
            False, "WF_SPLIT_FIELDS_REQUIRED", strategy, pf, trades, perm.evidence
        )
    # Leakage control: information from the test fold must not reach the fit.
    # The decided rule is purge/embargo at least as long as the warmup —
    # anything shorter risks the indicator's lookback bleeding across the cut.
    # warmup >= 1: a walk-forward with a ZERO-bar warmup (the 2026-10-25
    # laundering attempt shipped warmup=purge=embargo=0) is not a split at
    # all, and 0 >= 0 would otherwise satisfy the comparison below.
    if warmup < 1 or purge < warmup or embargo < warmup:
        return TradingPermission(
            False, "WF_PURGE_EMBARGO_INSUFFICIENT", strategy, pf, trades, perm.evidence
        )

    gross = _as_number(entry.get("oos_profit_factor_gross"))
    if gross is None or not math.isfinite(gross):
        # A single PF that is "net of costs" with no separately measured gross
        # cannot be audited: the cost drag is invisible, so the net number
        # cannot be cross-checked. This is the synthetic no-split denial.
        return TradingPermission(
            False, "GROSS_NET_BOTH_REQUIRED", strategy, pf, trades, perm.evidence
        )

    dsr = _as_number(entry.get("deflated_sharpe_ratio"))
    if dsr is None or not math.isfinite(dsr):
        return TradingPermission(
            False, "DSR_REQUIRED", strategy, pf, trades, perm.evidence
        )
    if dsr <= MIN_DSR:
        return TradingPermission(
            False, "DSR_NOT_POSITIVE", strategy, pf, trades, perm.evidence
        )

    pbo = _as_number(entry.get("pbo"))
    if pbo is None or not math.isfinite(pbo):
        return TradingPermission(
            False, "PBO_REQUIRED", strategy, pf, trades, perm.evidence
        )
    if pbo > MAX_PBO:
        return TradingPermission(
            False, "PBO_TOO_HIGH", strategy, pf, trades, perm.evidence
        )

    trade_hash = entry.get(TRADE_LIST_HASH_KEY)
    if trade_hash is None:
        return TradingPermission(
            False, "TRADE_LIST_HASH_REQUIRED", strategy, pf, trades, perm.evidence
        )
    if not _is_sha256_hex(trade_hash):
        return TradingPermission(
            False, "TRADE_LIST_HASH_MALFORMED", strategy, pf, trades, perm.evidence
        )

    # Evidence freshness: measured_at must exist and not be stale.
    measured_at = entry.get("measured_at")
    if measured_at is None:
        return TradingPermission(
            False, "EVIDENCE_TIMESTAMP_REQUIRED", strategy, pf, trades, perm.evidence
        )
    try:
        evidence_time = datetime.fromisoformat(str(measured_at).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return TradingPermission(
            False, "EVIDENCE_TIMESTAMP_MALFORMED", strategy, pf, trades, perm.evidence
        )
    age = datetime.now(timezone.utc) - evidence_time
    if age.days > MAX_EVIDENCE_AGE_DAYS:
        return TradingPermission(
            False, "EVIDENCE_STALE", strategy, pf, trades, perm.evidence
        )

    return TradingPermission(True, "OOS_VALIDATED", strategy, pf, trades, perm.evidence)


def trading_permission(
    strategy: Optional[str], *, symbol: Optional[str] = None
) -> TradingPermission:
    """Convenience entry point for the order path."""
    return evaluate_permission(load_permission(), strategy, symbol=symbol)



def enforce_session_gate(*, risk_reducing: bool = False, now=None) -> TradingPermission:
    """Refuse NEW exposure when the venue is closed or about to close.

    This sits beside the OOS gate, not inside it, because the two answer
    different questions. The OOS gate asks "is this strategy proven?"; the
    session gate asks "is there time to manage what I would open?". A trade
    opened 90 seconds before the daily close has no window to reach its
    target, so it is not a marginal trade — it is an unmanaged one.

    `risk_reducing=True` bypasses this gate for the same reason it bypasses
    the OOS gate: refusing to close a position because the market shut is how
    an open risk becomes an overnight gap. Closes are never blocked here.

    The calendar fails closed on its own (an unknown year is not a trading
    day), so an unmeasured clock cannot open exposure either.
    """
    if risk_reducing:
        return TradingPermission(
            True, "RISK_REDUCING_PERMITTED", None, None, None, {},
        )
    verdict = session_verdict(now)
    if verdict.may_open:
        return TradingPermission(True, "SESSION_OPEN", None, None, None, {})
    return TradingPermission(
        False,
        f"SESSION_{verdict.state.upper()}: {verdict.detail}",
        None, None, None, {},
    )

def _demo_strategies() -> frozenset:
    """Strategy names the operator has authorised for DEMO-only relaxation.

    Read fresh on every call rather than cached, so the relaxation cannot
    outlive the configuration that granted it. Unset or empty yields an empty
    set, which matches nothing — the default is deny.
    """
    raw = os.environ.get(DEMO_STRATEGIES_ENV)
    if not raw:
        return frozenset()
    return frozenset(
        token.strip() for token in raw.replace(";", ",").split(",") if token.strip()
    )


def enforce_trading_permission(
    strategy: Optional[str],
    *,
    risk_reducing: bool = False,
    account_type: AccountType = AccountType.UNKNOWN,
    symbol: Optional[str] = None,
) -> TradingPermission:
    """Gate an MT5 order at the terminal `order_send` call.

    `risk_reducing=True` marks an action that closes a position or attaches /
    tightens a stop. Those MUST NOT be blocked: refusing to close would trap the
    system in open, losing positions and could make a bad day strictly worse.
    The edge gate governs opening new risk, nothing else.

    ## Account type

    `account_type` is what MT5 reports for the account this order would reach.
    It defaults to ``UNKNOWN``, which is live-equivalent: a caller that does not
    pass an account type gets exactly the pre-existing constitutional gate, so
    adding this parameter cannot have weakened the live path.

    The ONLY thing account type changes here is the OOS *edge* requirement, and
    only for a positively-identified demo account whose strategy the operator
    has explicitly listed in ``QNA_DEMO_STRATEGIES``. Everything else below is
    untouched by it — the kill switch, the governance veto, ``MAX_RISK_PER_TRADE``
    and every other risk limit, the session gate, and the account policy all
    still run and still deny a demo order exactly as they deny a live one. A
    relaxation of the evidence bar is not a relaxation of the risk bar.

    Raises TradingPermissionDenied when a non-risk-reducing action is refused.
    """
    perm = evaluate_permission(load_permission(), strategy, symbol=symbol)
    if risk_reducing:
        # Permission is reported, never enforced, for risk-reducing actions.
        # Evaluated BEFORE the demo branch so a close is never blocked on a
        # demo account for any reason at all.
        return TradingPermission(
            True, "RISK_REDUCING_PERMITTED", strategy, perm.oos_profit_factor,
            perm.oos_trades, perm.evidence,
        )
    if not perm.allowed and account_type is AccountType.DEMO:
        allowed_demo = _demo_strategies()
        if strategy and strategy in allowed_demo:
            logger.warning(
                "DEMO EDGE-GATE RELAXATION: strategy %r has no passing OOS "
                "evidence (refused for %r) but the account is MT5 demo "
                "(trade_mode=0) and the strategy is listed in %s. The OOS EDGE "
                "requirement is waived for this demo order only; every risk "
                "limit, the kill switch and the session gate still apply.",
                strategy, perm.reason, DEMO_STRATEGIES_ENV,
            )
            perm = TradingPermission(
                True, "DEMO_STRATEGY_ALLOWED", strategy, None, None, perm.evidence,
            )
        else:
            logger.info(
                "demo account, but %r is not in %s (%s) — the OOS edge gate "
                "applies unchanged", strategy, DEMO_STRATEGIES_ENV, perm.reason,
            )
    # Evidence first, then the clock. A caller must still be told WHY it was
    # refused: a strategy with no OOS evidence is refused for that reason even
    # on a Sunday, and reporting SESSION_WEEKEND instead would hide the
    # actual defect behind an unrelated environmental fact.
    perm.enforce()
    # The venue must be open before ANY new risk. Evaluated after the
    # risk-reducing bypass above, so a close is never blocked by the calendar.
    # A demo relaxation does NOT skip this: a demo position opened into a
    # closed venue is exactly as unmanaged as a live one.
    enforce_session_gate().enforce()
    return perm
