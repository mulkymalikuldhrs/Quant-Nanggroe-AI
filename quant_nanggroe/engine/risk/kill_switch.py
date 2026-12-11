"""Emergency kill switch for the AI-MultiColony finance module.

Implements a multi-level kill switch with auto-activation triggers
that can halt all trading activity when safety thresholds are
breached.

Kill switch levels:
* LEVEL_1: New positions blocked, existing positions maintained
* LEVEL_2: All positions closed at market, no new trades (flatten is wired
            inline in activate(); its outcome is part of this switch's state)
* LEVEL_3: Full system shutdown, all operations ceased
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from quant_nanggroe.engine.risk import constants as _kill_constants

logger = logging.getLogger(__name__)

EARLY_WARNING_THRESHOLD: float = 0.8
RESET_CONFIRMATION: str = "CONFIRM_RESET_AFTER_REVIEW"

# ── Cross-process shared state (C5: single source of truth across procs) ──
# When QNA_KILL_SWITCH_STATE_FILE is set, EVERY KillSwitch() instance — in any
# worker, daemon, or the production bridge — reads/writes the SAME file. This
# collapses the previous split-brain (per-ExecutionManager / per-worker
# in-memory switches that never agreed). Fail-closed: unreadable/corrupt state
# file => assumed ACTIVE (halt). Default (env unset): pure in-memory, so tests
# and single-process use stay isolated.  // ponytail: single file = single writer
_KS_FILE_ENV: str = "QNA_KILL_SWITCH_STATE_FILE"
_KS_LOCK = threading.RLock()


def _ks_store_path() -> Optional[Path]:
    p = os.environ.get(_KS_FILE_ENV)
    return Path(p) if p else None


def _ks_read(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None  # no activation recorded -> inactive
    except Exception:  # corrupt / permission denied -> FAIL CLOSED
        logger.critical("Kill switch state file %s unreadable — FAIL CLOSED (assume active)", path)
        return {"_fail_closed": True}


def _ks_write(path: Path, data: dict) -> None:
    # Cross-process mutual exclusion on a sidecar lock file (HIGH-1 fix):
    # the shared JSON state file was previously last-writer-wins across OS
    # processes (split-brain under multi-worker uvicorn). Serialize writers
    # via the platform file lock so concurrent activate()/deactivate() calls
    # cannot silently drop each other's update. Non-blocking + fail-safe:
    # if the lock cannot be obtained we still write (preserving prior behavior)
    # but warn — never deadlock the kill switch.
    lock_path = path.with_name(path.name + ".lock")
    acquired = False
    lock_fh = None
    try:
        lock_fh = open(lock_path, "wb")
        try:
            if os.name == "nt":
                import msvcrt
                try:
                    msvcrt.locking(lock_fh.fileno(), msvcrt.LK_NBLCK, 1)
                    acquired = True
                except OSError:
                    logger.warning("Kill switch: cross-proc lock busy — writing without it (race possible)")
            else:
                import fcntl
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
        except ImportError:
            pass  # platform has neither primitive — degrade gracefully
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, default=str), encoding="utf-8")
        os.replace(tmp, path)  # atomic on POSIX + Windows
    finally:
        if acquired and lock_fh is not None:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock_fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            except (ImportError, OSError):
                pass
        if lock_fh is not None:
            lock_fh.close()


def configure_kill_switch_file(path: Optional[str] = None) -> None:
    """Point all KillSwitch() instances in this process at a shared file.

    Idempotent. Call once at runtime startup (API / daemon / bridge). When the
    env is already set, this is a no-op. Without it, instances stay in-memory.
    """
    if os.environ.get(_KS_FILE_ENV):
        return
    if path is None:
        path = str(Path(__file__).resolve().parents[3] / "data" / "kill_switch_state.json")
    os.environ[_KS_FILE_ENV] = path


# ── Account-scoped state (schema v2) ─────────────────────────────────────────
# One file, two scopes:
#   {"version": 2, "global": {...}, "accounts": {"<login>": {...}}}
#
# The three rules that make scoping safe — none of them optional:
#
# R1  A file with NO account key is the GLOBAL slice. The live file on this
#     workstation is exactly that shape and carries a level_3 halt: it must
#     keep halting every account until a human clears it. A missing key never
#     means "unknown, assume fine".
# R2  An UNREADABLE file is GLOBAL and fails closed (handled by `_ks_read`).
# R3  An instance with NO resolved login (`account is None`) sees the GLOBAL
#     slice AND every account entry. It cannot prove it is one of the accounts
#     that is still healthy, so it halts if ANY scope is halted. Same reasoning
#     as the permission gate: an unresolved identity is not a licence to trade.
#
# Scoping can only ever NARROW a halt to the account that earned it. It never
# lets an order through that the global (or its own) slice would block.
_KS_STATE_VERSION: int = 2

_INACTIVE_ENTRY: Dict[str, Any] = {
    "status": "inactive",
    "current_level": "none",
    "activated_at": None,
    "reason": "",
}

_LEVEL_ORDER: Dict[str, int] = {
    "none": 0,
    "level_1": 1,
    "level_2": 2,
    "level_3": 3,
}


def _account_key(account: Any) -> Optional[str]:
    """Canonical account key: the positive integer login as a string.

    Anything that cannot be resolved to a positive login — None, 0, "",
    non-numeric text — returns None, which means "unresolved identity" and is
    treated as GLOBAL by every gate (R3). Never invent a key for it.
    """
    if account is None or isinstance(account, bool):
        return None
    if isinstance(account, int):
        return str(account) if account > 0 else None
    if isinstance(account, float):
        return str(int(account)) if account > 0 else None
    text = str(account).strip()
    if not text:
        return None
    try:
        num = int(float(text))
    except (TypeError, ValueError):
        return None
    return str(num) if num > 0 else None


def _entry_level(entry: Dict[str, Any]) -> str:
    """Level string of one state entry; unreadable values are conservatively level_3."""
    level = str(entry.get("current_level") or "none").strip().lower()
    return level if level in _LEVEL_ORDER else "level_3"


def _normalise_state(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return a v2 state dict from either the flat (legacy) or v2 shape.

    Legacy flat = the GLOBAL slice, full stop. This is the migration that keeps
    the live unkeyed halt on disk effective on the first read after upgrade.
    """
    if data.get("version") == _KS_STATE_VERSION:
        raw_accounts = data.get("accounts")
        accounts = {
            str(k): dict(v)
            for k, v in (raw_accounts if isinstance(raw_accounts, dict) else {}).items()
            if isinstance(v, dict)
        }
        return {
            "version": _KS_STATE_VERSION,
            "global": dict(data.get("global") or _INACTIVE_ENTRY),
            "accounts": accounts,
        }
    raw_accounts = data.get("accounts")
    accounts = {
        str(k): dict(v)
        for k, v in (raw_accounts if isinstance(raw_accounts, dict) else {}).items()
        if isinstance(v, dict)
    }
    entry = {key: data.get(key) for key in _INACTIVE_ENTRY}
    entry["status"] = entry.get("status") or "inactive"
    entry["current_level"] = entry.get("current_level") or "none"
    return {"version": _KS_STATE_VERSION, "global": entry, "accounts": accounts}

# ── Enums ────────────────────────────────────────────────────────────────────


class KillSwitchLevel(str, Enum):
    """Kill switch severity level."""
    NONE = "none"
    LEVEL_1 = "level_1"  # Block new positions
    LEVEL_2 = "level_2"  # Close all positions
    LEVEL_3 = "level_3"  # Full shutdown


class KillSwitchTrigger(str, Enum):
    """What triggered the kill switch."""
    MANUAL = "manual"
    DAILY_LOSS_EXCEEDED = "daily_loss_exceeded"
    WEEKLY_LOSS_EXCEEDED = "weekly_loss_exceeded"
    DRAWDOWN_EXCEEDED = "drawdown_exceeded"
    VOLATILITY_SPIKE = "volatility_spike"
    MARKET_CRASH = "market_crash"
    SYSTEM_ERROR = "system_error"
    COMPLIANCE_VIOLATION = "compliance_violation"
    DATA_STALE = "data_stale"
    CORRELATION_HERDING = "correlation_herding"
    # The trading session boundary — NOT a risk breach. Recorded as the audit
    # trigger for a scheduled flat book so the daily flatten is attributable
    # and distinguishable from a reactive one. It never reaches `activate()`:
    # a scheduled flatten must not set a level and must never write the shared
    # state file that carries a halt.
    SESSION_CLOSE = "session_close"


class KillSwitchStatus(str, Enum):
    """Current status of the kill switch."""
    INACTIVE = "inactive"
    ACTIVE = "active"
    COOLDOWN = "cooldown"

# ── Reason → level: the canonical severity mapping ───────────────────────────
# ONE definition, imported by every caller. The levels these breach types mean
# are not a matter of taste — they are already fixed by the two places that
# escalate correctly (`RiskManager._auto_check_kill_switch`, manager.py:
# daily=LEVEL_1 / weekly=LEVEL_2 / drawdown=LEVEL_3) and by
# `check_auto_activate`. Reproducing the numbers at each call site is how they
# drifted apart in the first place.
#
# The severity gradient is not arbitrary: LEVEL_1 is the only level that
# auto-expires at the trading-day boundary (`_reconcile`), because a daily
# loss limit is scoped to the day it breached. Weekly and drawdown breaches
# require human review and must therefore never land on LEVEL_1 — that is the
# whole bug class. Anything unrecognised is not a daily limit, so it goes to
# LEVEL_3, the most conservative level and the one that cannot expire.
REASON_LEVEL: Dict[str, "KillSwitchLevel"] = {
    # Scoped to the trading day → the only level allowed to auto-expire.
    "AUTO_DAILY_LIMIT": KillSwitchLevel.LEVEL_1,
    # Weekly: survives the day boundary, flattens the book, needs a human.
    "AUTO_WEEKLY_LIMIT": KillSwitchLevel.LEVEL_2,
    # Systemic. LEVEL_3 deactivation additionally requires
    # approve_level3_deactivation() — deliberately, and unchanged here.
    "AUTO_MAX_DRAWDOWN": KillSwitchLevel.LEVEL_3,
}

# The breach each known reason stands for. Paired with REASON_LEVEL so a
# reason cannot be classified for severity while still being recorded as a
# human override — the two have to move together or the audit trail lies.
TRIGGER_FOR_REASON: Dict[str, "KillSwitchTrigger"] = {
    "AUTO_DAILY_LIMIT": KillSwitchTrigger.DAILY_LOSS_EXCEEDED,
    "AUTO_WEEKLY_LIMIT": KillSwitchTrigger.WEEKLY_LOSS_EXCEEDED,
    "AUTO_MAX_DRAWDOWN": KillSwitchTrigger.DRAWDOWN_EXCEEDED,
}

# An unrecognised reason is UNKNOWN severity. The safe reading of "we cannot
# tell how bad this is" on a control whose failure mode is resuming trading
# without review is "assume the worst", never "assume the cheapest thing that
# silently clears itself overnight".
UNKNOWN_REASON_LEVEL: "KillSwitchLevel" = KillSwitchLevel.LEVEL_3

# A human pressing the halt button is an operator override. It is a deliberate
# stop, not a breach whose severity we failed to classify, so it must NOT be
# escalated to LEVEL_3 — that would put an ordinary manual halt behind an
# approval gate it never had. LEVEL_1 already gives what an operator wants:
# the halt stands until a human clears it.
#
# The reason is free text typed by a human, and the dashboard's own client
# sends "MANUAL" (dashboard/src/lib/store.ts) and "manual override"
# (dashboard/src/lib/api-client.ts). An exact-string set is therefore wrong:
# it would classify the most common operator halt as an unrecognised severity
# and escalate it behind a level-3 gate.
#
# But neither is a SEARCH. The old test was
# `text.startswith("manual") or "operator" in text`, and both arms are
# fail-open on free text. `"operator" in text` matched anywhere, so
# "risk check: operator noted the AUTO_MAX_DRAWDOWN breach" — a note ABOUT a
# breach — was classified LEVEL_1, the one auto-expiring level: the halt
# cleared itself at the day boundary and trading resumed with nobody having
# reviewed the breach it described. A prefix anchor is not enough on its own
# either: the same defect reached "manual check found weekly breach
# AUTO_WEEKLY_LIMIT", because that string also starts with "manual".
#
# So the override must BE the halt, not merely announce itself and then go on
# to describe something else: an explicit near-exact phrase ("manual
# override", "operator halted the book"), or a bare anchor word with at most
# one short trailing qualifier ("manual", "manual flatten"). A string with a
# clause after the anchor is not an override. Free text nobody phrased as a
# halt is escalated rather than silently expiring — when the wording is
# ambiguous, halting harder than asked is the only safe direction.
_OVERRIDE_PHRASES = frozenset({
    "manual override",
    "operator override",
    "manual halt",
    "operator halt",
    "manual stop",
    "operator stop",
    "manual",
    "operator",
    "halt",
})

_OVERRIDE_ANCHORS = ("manual", "operator")


def _looks_like_override_phrase(text: str) -> bool:
    """True for a reason that CLAIMS to be a deliberate human halt.

    Anything long enough to carry a clause — a verb phrase, a measurement, a
    breach name — fails here, which is the conservative direction.
    """
    if text in _OVERRIDE_PHRASES:
        return True
    for anchor in _OVERRIDE_ANCHORS:
        if not text.startswith(anchor):
            continue
        # At most one short trailing word, so "manual check found a weekly
        # breach" cannot pose as an override while "manual flatten" can.
        tail = text[len(anchor):].strip(" .!,:;-_")
        if not tail or (tail.isalpha() and " " not in tail and len(tail) <= 12):
            return True
    return False


def _is_operator_override(reason: str) -> bool:
    text = (reason or "").strip().lower()
    if not text:
        return False
    # A reason naming a recognised breach is never an operator override,
    # whatever else it claims to be. This is the structural guarantee, and it
    # is independent of the phrase rules above: no breach reason can be
    # downgraded to the auto-expiring LEVEL_1 by phrasing itself as a halt.
    # A reason that asserts a manual halt AND names a breach is exactly the
    # case where halting harder than asked is the right answer, so the breach
    # wins.
    if text in REASON_LEVEL:
        return False
    return _looks_like_override_phrase(text)


# Bare severity strings a caller may legitimately pass as the level itself.
# Taken at face value: `activate("level_3", reason=...)` means level_3, and
# reinterpreting it as a reason string would break that usage.

_LEVEL_BY_STRING: Dict[str, "KillSwitchLevel"] = {
    lvl.value: lvl for lvl in KillSwitchLevel if lvl is not KillSwitchLevel.NONE
}


def level_for_reason(reason: str) -> "KillSwitchLevel":
    """The canonical level for an activation reason.

    A daily limit is LEVEL_1, weekly is LEVEL_2, drawdown/systemic is LEVEL_3,
    and an operator override stays LEVEL_1. A missing or blank reason is
    unknown severity and therefore LEVEL_3. Anything else — a typo, a new
    breach type, a truncated string — is LEVEL_3, because the cost of
    over-classifying is a halt an operator must consciously clear, while the
    cost of under-classifying is a weekly or drawdown breach that quietly
    expires overnight and resumes trading unreviewed.
    """
    if not (reason or "").strip():
        return UNKNOWN_REASON_LEVEL
    if _is_operator_override(reason):
        return KillSwitchLevel.LEVEL_1
    return REASON_LEVEL.get(reason, UNKNOWN_REASON_LEVEL)


# ── Models ───────────────────────────────────────────────────────────────────


class KillSwitchEvent(BaseModel):
    """Record of a kill switch activation/deactivation."""
    model_config = ConfigDict(frozen=False)

    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    level: KillSwitchLevel = KillSwitchLevel.NONE
    trigger: KillSwitchTrigger = KillSwitchTrigger.MANUAL
    previous_level: KillSwitchLevel = KillSwitchLevel.NONE
    reason: str = ""
    # "" = the GLOBAL scope; otherwise the login whose slice this event touched.
    account: str = ""
    auto_activated: bool = False
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved: bool = False
    resolved_at: Optional[datetime] = None


class KillSwitchConfig(BaseModel):
    """Configuration for the kill switch."""
    model_config = ConfigDict(frozen=False)

    # Auto-activation thresholds (as fractions, e.g. 0.015 = 1.5%)
    # Defaults sourced from constants.py (single source of truth).
    # A-G3: default_factory reads the LIVE module attribute at instantiation —
    # the old import-time defaults went stale after reload_risk_constants().
    # Same values under default config (backward compatible).
    auto_daily_loss_pct: float = Field(default_factory=lambda: abs(_kill_constants.KILL_SWITCH_DAILY_PNL))
    auto_weekly_loss_pct: float = Field(default_factory=lambda: abs(_kill_constants.KILL_SWITCH_WEEKLY_PNL))
    # N5: derived from constitutional MAX_DRAWDOWN_PCT with the same 80%
    # early-warning buffer as the daily/weekly thresholds (0.8 * 10% = 0.08
    # under defaults, vs the old 0.05 literal). default_factory reads the LIVE
    # module attribute at instantiation, so UI hot-reloads propagate to NEW
    # instances. Already-constructed instances keep their stored value (0.05
    # for pre-existing configs) — the 0.05 semantic is NOT rewritten mid-run.
    auto_max_drawdown_pct: float = Field(default_factory=lambda: 0.8 * float(_kill_constants.MAX_DRAWDOWN_PCT))
    auto_volatility_spike_pct: float = 0.10

    # Cooldown settings
    cooldown_minutes: int = 30             # Minutes before manual deactivation
    level_2_cooldown_minutes: int = 60     # Level 2 requires longer cooldown
    level_3_requires_approval: bool = True  # Level 3 deactivation needs approval

    # Notifications
    notify_on_activation: bool = True
    notification_channels: List[str] = Field(default_factory=lambda: ["log", "api"])


# ── LEVEL_2 flatten outcome vocabulary ────────────────────────────────────
# `flattened` is the ONLY value that means every position is closed, and it is
# reachable only from a successful broker read plus a successful close per
# position. There is deliberately no "pending" or "unknown" *status* string:
# "we do not know how many positions are open" is carried by
# `positions_open is None`, which cannot be mistaken for a count of zero.
FLATTEN_NOT_ATTEMPTED: str = "not_attempted"
FLATTEN_FLATTENED: str = "flattened"
FLATTEN_FAILED: str = "failed"


def _run_coroutine(coro: Any) -> Any:
    """Drive a coroutine to completion from sync code, or refuse to guess.

    `activate()` is synchronous and `ExecutionManager.execute_order` is async,
    so the flatten has to bridge the two. When no event loop is running we
    simply run it. When a loop IS already running we cannot block on it without
    deadlocking, and we must NOT fire-and-forget either: a task nobody awaits is
    a close nobody can report on, which is the exact "unmeasured value shown as
    measured" shape this file exists to prevent. So we raise and let the caller
    record a FAILED flatten with the reason — the operator sees "flatten did not
    run in this context" and can `retry_flatten()` from a sync context.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    coro.close()
    raise RuntimeError(
        "kill-switch flatten requires a synchronous context (no running event "
        "loop): a live loop cannot be blocked without deadlocking the broker "
        "call it depends on, and the close must not be fired and forgotten. "
        "Call retry_flatten() from a sync context, or await "
        "ExecutionManager.execute_order() on the reduce-only orders directly."
    )


def _flatten_order_for(pos: Dict[str, Any]) -> "Any":
    """Build the reduce-only market close for one enumerated position.

    Single source of truth for the close order, shared by the sync flatten and
    the in-loop caller. `reduce_only=True` is not decoration: it is what makes
    `connectors.mt5_broker.place_order` call `enforce_trading_permission(...,
    risk_reducing=True)` instead of raising `TradingPermissionDenied` against
    the currently-denied permission file.
    """
    import uuid as _uuid

    from quant_nanggroe.engine.execution.base import (
        Order,
        OrderSide,
        OrderType,
    )

    return Order(
        id=f"ks-flatten-{_uuid.uuid4()}",
        symbol=pos["symbol"],
        side=OrderSide.SELL if pos["close_side"] == "SELL" else OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=pos["volume"],
        # No SL/TP: a market close that still carries stops is rejected by MT5
        # as `invalid stops`, and it would fail on the one path that must not.
        stop_loss=None,
        take_profit=None,
        metadata={
            "reduce_only": True,
            "strategy": "kill_switch_flatten",
            "position_ticket": pos["ticket"],
        },
    )



# ── Kill Switch ──────────────────────────────────────────────────────────────


class KillSwitch:
    """Emergency kill switch with auto-activation.

    Monitors portfolio and market conditions, automatically
    activating when safety thresholds are breached.

    All activation/deactivation/reset events are recorded in an
    append-only audit trail file (QNA_KILL_SWITCH_AUDIT_LOG env var)
    for regulatory compliance and post-mortem analysis.

    Usage::

        ks = KillSwitch()
        # Check if trading is allowed
        if ks.can_trade():
            # Execute trade
            pass

        # Manually activate
        ks.activate(KillSwitchLevel.LEVEL_1, reason="Manual override")

        # Deactivate after cooldown
        ks.deactivate()
    """

    def __init__(
        self,
        config: Optional[KillSwitchConfig] = None,
        account: Any = None,
    ):
        self._config = config or KillSwitchConfig()
        self._current_level: KillSwitchLevel = KillSwitchLevel.NONE
        self._status: KillSwitchStatus = KillSwitchStatus.INACTIVE
        self._events: List[KillSwitchEvent] = []
        self._activated_at: Optional[datetime] = None

        # ── Account scope (schema v2) ────────────────────────────────────
        # `_account` is the canonical login string, or None = GLOBAL scope.
        # The `_own_*` fields are THIS slice only (global when account is None);
        # `_current_level`/`_status` are the EFFECTIVE state = worst of the
        # slices this instance can see. Keeping them separate is what stops an
        # activation on one account from overwriting (or being overwritten by)
        # another account's file entry.
        self._account: Optional[str] = _account_key(account)
        self._own_level: KillSwitchLevel = KillSwitchLevel.NONE
        self._own_status: KillSwitchStatus = KillSwitchStatus.INACTIVE
        self._own_activated_at: Optional[datetime] = None
        self._own_reason: str = ""
        # Worst level among the slices this instance does NOT own: the global
        # entry when scoped, every account entry when unresolved.
        self._others_level: KillSwitchLevel = KillSwitchLevel.NONE

        # ── LEVEL_2 flatten state ────────────────────────────────────────
        # `positions_open` is None (= UNKNOWN) until a broker read enumerates
        # positions. It is NEVER seeded to 0: "zero positions open" and "we
        # could not reach the broker to find out" are different facts, and only
        # the first one is good news. Defaulting to 0 is how a dead broker
        # renders as a clean account in /health.
        self._flatten_status: str = FLATTEN_NOT_ATTEMPTED
        self._flatten_positions_open: Optional[int] = None
        self._flatten_attempts: int = 0
        self._flatten_closed: List[Dict[str, Any]] = []
        self._flatten_errors: List[str] = []
        self._flatten_last_at: Optional[str] = None
        # Injectable for tests and for hosts that own their own broker wiring.
        # None => resolve the sanctioned ExecutionManager singleton on demand.
        self._flatten_execution_manager_factory: Optional[Callable[[], Any]] = None

        # ── Scheduled session flatten (end of trading day) ────────────────
        # Where the broker's trade day begins, as measured — NOT a clock and
        # NOT a guess. `None` until a real D1 bar has been read.
        self._session_symbol: Optional[str] = None
        self._session_boundary: Optional[int] = None
        self._session_boundary_error: str = ""
        self._session_boundary_reads: int = 0
        self._session_boundary_failures: int = 0
        # The boundary that has already been acted on. Set on the FIRST
        # successful read as a baseline (see run_session_flatten) so a freshly
        # started process does not flatten a mid-session book just because it
        # has no memory of today's boundary.
        self._session_last_handled: Optional[int] = None
        self._session_runs: int = 0
        self._session_last_at: Optional[str] = None
        self._session_baseline_taken: bool = False
        # True once a boundary has triggered a flatten in this process and that
        # flatten measured a flat book. It is what distinguishes "this trade
        # day's close is done" from "this process merely observed the boundary
        # and did nothing".
        self._session_boundary_flattened: bool = False
        # Pending (unfilled) order outcome at the last session boundary. Kept
        # separate from `_flatten_status`, which reports only on POSITIONS —
        # folding the two would let a stranded resting order render as
        # "positions stayed open", or vice versa.
        self._session_pending: Optional[Dict[str, Any]] = None

        self._level3_approved: bool = False
        self._ks_file = _ks_store_path()
        if self._ks_file:
            self._reconcile()
        self._callbacks: Dict[KillSwitchLevel, List[Callable[[KillSwitchEvent], None]]] = {
            KillSwitchLevel.LEVEL_1: [],
            KillSwitchLevel.LEVEL_2: [],
            KillSwitchLevel.LEVEL_3: [],
        }
        # Persistent audit trail — append-only JSONL for regulatory compliance
        self._audit_log_path: Optional[Path] = None
        audit_env = os.environ.get("QNA_KILL_SWITCH_AUDIT_LOG")
        if audit_env:
            self._audit_log_path = Path(audit_env)
            self._audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        elif self._ks_file:
            # Default: same directory as state file
            self._audit_log_path = self._ks_file.with_name("kill_switch_audit.jsonl")
            self._audit_log_path.parent.mkdir(parents=True, exist_ok=True)

    def _audit_log_event(self, event: KillSwitchEvent) -> None:
        """Write event to append-only audit log for regulatory compliance."""
        if not self._audit_log_path:
            return
        try:
            entry = {
                "event_id": event.event_id,
                "level": event.level.value,
                "trigger": event.trigger.value,
                "previous_level": event.previous_level.value,
                "reason": event.reason,
                "account": event.account,
                "auto_activated": event.auto_activated,
                "timestamp": event.timestamp.isoformat(),
            }
            with open(str(self._audit_log_path), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, default=str) + "\n")
        except Exception as e:
            logger.warning("Kill switch audit log write failed: %s", e)

    # ── Backward-compatible API ────────────────────────────────────────

    @property
    def is_active(self) -> bool:
        """Property access for is_active (backward compat)."""
        return self._status == KillSwitchStatus.ACTIVE

    def status(self) -> Dict[str, Any]:
        """Dict-returning status (backward compat for tests/RiskManager)."""
        return {
            "is_active": self.is_active,
            "current_level": self._current_level.value,
            "status": self._status.value,
            "account": self._account,
            "scope": self._account or "global",
            "own_level": self._own_level.value,
            "activation_reason": self._events[-1].reason if self._events else "",
            "total_activations": len(self._events),
            "auto_triggers": sum(1 for e in self._events if e.auto_activated),
            "manual_triggers": sum(1 for e in self._events if not e.auto_activated),
            "activated_at": (
                self._activated_at.isoformat() if self._activated_at else None
            ),
            # The LEVEL_2 flat-book guarantee, measured. A caller that sees
            # current_level == "level_2" must be able to tell, without reading
            # logs, whether positions are actually closed. `positions_open` is
            # None (UNKNOWN) when it was not measured — render that, do not
            # coerce it to 0. Nested (not spread) so it cannot shadow the
            # switch's own "status" key above.
            "flatten": self.flatten_state(),
            # The scheduled end-of-session flatten, under the same honesty
            # rules as `flatten` above: `boundary` is None (UNKNOWN) until the
            # broker has actually answered, and
            # `flatten_attempted_for_boundary: false` means "not done", never
            # "nothing to do".
            "session_flatten": self.session_flatten_state(),
        }

    def reset(self, confirmation: str = "") -> Dict[str, str]:
        """Reset kill switch with a typed confirmation.

        Level 1 and Level 2 clear immediately on the confirmation string. A
        Level 3 reset additionally requires `approve_level3_deactivation()` and
        the full cooldown, because it routes through `deactivate()`.

        The confirmation string is not an approval. It is a guard against a
        misclick, and it ships as a literal in the dashboard client. A level_3
        reset therefore goes through `deactivate()`, which requires
        `approve_level3_deactivation()` and observes the cooldown.

        Reaching the approval gate needs a control a client cannot forge, so a
        level_3 reset is REFUSED here with the reason, rather than silently
        downgraded to level_2 or quietly permitted.
        """
        if not self.is_active:
            return {"status": "NOT_ACTIVE"}
        if confirmation != RESET_CONFIRMATION:
            return {"status": "STILL_ACTIVE"}

        # A scoped instance can only reset its own slice. An effective halt
        # inherited from the global slice (or another account) is not this
        # instance's to clear, and clearing it here would reopen a book that
        # never earned the reset. A GLOBAL instance is the explicit operator
        # reset path: it clears the whole board (pre-v2 semantic).
        if self._account is not None:
            if self._own_status != KillSwitchStatus.ACTIVE:
                return {"status": "NOT_ACTIVE"}
        else:
            if self._status != KillSwitchStatus.ACTIVE:
                return {"status": "NOT_ACTIVE"}
            # The effective level is the operator-visible level for a global
            # reset; sync the own slice so the approval/refusal logic below
            # reads the same level the caller can see.
            self._own_level = self._current_level
            self._own_status = KillSwitchStatus.ACTIVE
            self._own_activated_at = self._activated_at

        if self._own_level == KillSwitchLevel.LEVEL_3:
            if self._config.level_3_requires_approval and not self._level3_approved:
                logger.warning(
                    "Level 3 reset refused — deactivating a full shutdown requires "
                    "approve_level3_deactivation() and the level_2/3 cooldown. "
                    "A confirmation string is not an approval."
                )
                return {
                    "status": "APPROVAL_REQUIRED",
                    "reason": (
                        "level_3 deactivation requires explicit approval; call "
                        "approve_level3_deactivation() and use deactivate()"
                    ),
                }
            # Approved is not enough. `deactivate()` is the one path that also
            # enforces the Level-2/3 cooldown; a direct clear here let an
            # approved operator skip it, so the two exits disagreed.
            event = self.deactivate(reason="Emergency reset via confirmation")
            if event is None:
                return {
                    "status": "COOLDOWN_ACTIVE",
                    "reason": (
                        "level_3 deactivation cooldown has not elapsed; "
                        "use deactivate(force=True) only after explicit review"
                    ),
                }
            return {"status": "RESET"}

        previous_level = self._own_level
        self._own_level = KillSwitchLevel.NONE
        self._own_status = KillSwitchStatus.INACTIVE
        self._own_activated_at = None
        self._own_reason = "Emergency reset via confirmation"
        if self._account is None:
            self._others_level = KillSwitchLevel.NONE
        self._current_level = self._others_level
        self._status = (
            KillSwitchStatus.ACTIVE
            if self._others_level != KillSwitchLevel.NONE
            else KillSwitchStatus.INACTIVE
        )
        self._activated_at = None
        for event in reversed(self._events):
            if not event.resolved:
                event.resolved = True
                event.resolved_at = datetime.now(timezone.utc)
                break
        logger.info("Kill switch reset via confirmation: %s → NONE", previous_level.value)
        # C5: persist reset so other procs stop halting. Global reset clears
        # every account slice; a scoped reset clears only its own.
        self._flush(clear_all_accounts=self._account is None)
        # Audit log the reset event
        try:
            self._audit_log_event(KillSwitchEvent(
                level=KillSwitchLevel.NONE,
                previous_level=previous_level,
                reason="Emergency reset via confirmation",
                account=self._account or "",
            ))
        except Exception:
            pass
        return {"status": "RESET"}

    # ── Cross-process reconcile / flush (C5) ───────────────────────────

    def set_account(self, account: Any) -> "KillSwitch":
        """Scope this switch to one login, or back to GLOBAL (None/0/empty).

        `ExecutionManager` builds its switch in `__init__`, before the broker
        has reported a login. Setting the scope later is the only ordering that
        works; until it is called the instance stays GLOBAL and therefore sees
        every halt (R3), never fewer.
        """
        key = _account_key(account)
        if key == self._account:
            if key is not None:
                self._reconcile()
            return self
        self._account = key
        if key is None:
            # Back to GLOBAL: this instance owns the global slice again.
            self._own_level = KillSwitchLevel.NONE
            self._own_status = KillSwitchStatus.INACTIVE
            self._own_activated_at = None
            self._own_reason = ""
        self._reconcile()
        return self

    @property
    def account(self) -> Optional[str]:
        """The login this switch is scoped to, or None for GLOBAL."""
        return self._account

    @staticmethod
    def _parse_ts(value: Any) -> Optional[datetime]:
        if not value:
            return None
        try:
            return datetime.fromisoformat(str(value))
        except Exception:
            return None

    def _apply_own_entry(self, entry: Dict[str, Any]) -> None:
        """Adopt this slice's persisted state, ESCALATION-ONLY.

        A running switch does not clear itself because someone edited the
        state file: deactivation must come from `reset()`/`deactivate()` with
        their approval and cooldown checks (see
        tests/test_kill_switch_halt_visibility.py). Reading a lower level or an
        inactive entry therefore leaves the in-memory halt standing; only a
        HIGHER persisted level is adopted. A fresh instance starts inactive, so
        it still reads an inactive file as inactive.
        """
        level = _entry_level(entry)
        if entry.get("status") != "active":
            return
        if _LEVEL_ORDER.get(level, 99) < _LEVEL_ORDER.get(self._own_level.value, 0):
            return
        self._own_level = (
            KillSwitchLevel(level)
            if level in {lvl.value for lvl in KillSwitchLevel}
            else KillSwitchLevel.LEVEL_3
        )
        self._own_status = KillSwitchStatus.ACTIVE
        self._own_activated_at = self._parse_ts(entry.get("activated_at"))
        self._own_reason = str(entry.get("reason") or "")

    def _own_entry(self) -> Dict[str, Any]:
        return {
            "status": self._own_status.value,
            "current_level": self._own_level.value,
            "activated_at": (
                self._own_activated_at.isoformat() if self._own_activated_at else None
            ),
            "reason": self._own_reason,
        }

    def _recompute_effective(self, state: Dict[str, Any]) -> None:
        """Effective state = worst slice this instance can legitimately see.

        Scoped to a login: global + that login. Unresolved: global + every
        login (R3 — an identity we cannot prove is not a healthy account).

        THIS slice comes from the in-memory `_own_*` fields, not from the raw
        file entry: a running switch that has latched a halt is not cleared by
        a file edit (only by reset/deactivate), and its own activation must be
        visible immediately even before the next read.
        """
        own_entry = self._own_entry()
        if self._account is None:
            other_entries = list(state["accounts"].values())
            entries = [own_entry, *state["accounts"].values()]
        else:
            other_entries = [state["global"]]
            entries = [state["global"], own_entry]

        active_others = [
            e for e in other_entries if e.get("status") == "active"
        ]
        self._others_level = (
            max(
                (KillSwitchLevel(_entry_level(e)) for e in active_others),
                key=lambda lvl: _LEVEL_ORDER.get(lvl.value, 0),
                default=KillSwitchLevel.NONE,
            )
            if active_others
            else KillSwitchLevel.NONE
        )

        active = [e for e in entries if e.get("status") == "active"]
        if active:
            top = max(
                active,
                key=lambda e: _LEVEL_ORDER.get(_entry_level(e), 0),
            )
            level = _entry_level(top)
            self._current_level = (
                KillSwitchLevel(level)
                if level in {lvl.value for lvl in KillSwitchLevel}
                else KillSwitchLevel.LEVEL_3
            )
            self._status = KillSwitchStatus.ACTIVE
            self._activated_at = self._parse_ts(top.get("activated_at")) or datetime.now(
                timezone.utc
            )
        else:
            self._current_level = KillSwitchLevel.NONE
            self._status = KillSwitchStatus.INACTIVE
            self._activated_at = None

    def _expire_stale_level1(self, state: Dict[str, Any]) -> bool:
        """Expire day-old level_1 entries; return True when the file changed.

        Daily-limit breaches are scoped to their day. This was originally a
        single global check; with per-account slices it has to sweep every
        slice, or account B keeps an expired daily halt forever.
        """
        today = datetime.now(timezone.utc).date()
        changed = False
        entries = [state["global"], *state["accounts"].values()]
        for entry in entries:
            if entry.get("status") != "active":
                continue
            if _entry_level(entry) != KillSwitchLevel.LEVEL_1.value:
                continue
            ts = self._parse_ts(entry.get("activated_at"))
            if ts is not None and ts.date() < today:
                logger.info(
                    "Kill switch: stale level_1 (daily-limit) from %s expired on new day %s — auto-deactivating",
                    ts.date().isoformat(),
                    today.isoformat(),
                )
                entry.update(dict(_INACTIVE_ENTRY))
                changed = True
        # The in-memory slice latches independently of the file; an expired
        # daily halt must also expire here or the process keeps blocking a
        # limit that no longer applies.
        if (
            self._own_status == KillSwitchStatus.ACTIVE
            and self._own_level == KillSwitchLevel.LEVEL_1
            and self._own_activated_at is not None
            and self._own_activated_at.date() < today
        ):
            self._own_level = KillSwitchLevel.NONE
            self._own_status = KillSwitchStatus.INACTIVE
            self._own_activated_at = None
            self._own_reason = "expired: daily limit scoped to its trading day"
        return changed

    def _write_state(self, state: Dict[str, Any]) -> None:
        if not self._ks_file:
            return
        with _KS_LOCK:
            _ks_write(self._ks_file, state)

    def _reconcile(self) -> None:
        """Load activation truth from the shared file (init + before every gate)."""
        if not self._ks_file:
            return
        data = _ks_read(self._ks_file)
        if data is None:
            return
        if data.get("_fail_closed"):  # unreadable file => GLOBAL halt, no write (R2)
            self._own_status = KillSwitchStatus.ACTIVE
            self._own_level = KillSwitchLevel.LEVEL_2
            self._own_activated_at = self._own_activated_at or datetime.now(timezone.utc)
            self._current_level = KillSwitchLevel.LEVEL_2
            self._status = KillSwitchStatus.ACTIVE
            self._activated_at = self._own_activated_at
            self._others_level = KillSwitchLevel.LEVEL_2
            # Unreadable state file is exactly the moment an operator most needs
            # to know whether positions are still open. The level-2 guarantee is
            # unknown here, not satisfied: never let "could not read the switch"
            # render as "positions closed". `_mark_flatten_unverifiable` keeps
            # positions_open=None and shouts, so the next reconcile or a manual
            # retry_flatten() re-attempts the close instead of leaving the
            # account exposed while the UI shows a halted-but-clean switch.
            self._mark_flatten_unverifiable(
                "kill-switch state file unreadable (fail-closed halt); "
                "position state UNKNOWN — retry_flatten() required"
            )
            return

        state = _normalise_state(data)
        if self._expire_stale_level1(state):
            # Persist the expiry so every proc sees one truth.
            self._write_state(state)

        own = (
            state["global"]
            if self._account is None
            else state["accounts"].get(self._account, _INACTIVE_ENTRY)
        )
        self._apply_own_entry(own)
        self._recompute_effective(state)

        if self._current_level in (KillSwitchLevel.LEVEL_2, KillSwitchLevel.LEVEL_3):
            # This instance inherited a level that claims the book is flat,
            # but inherited nothing about whether it IS flat: the process
            # that tripped the switch may have died before closing
            # anything. `not_attempted` would render that as "nothing to
            # do here" — a protection that reads as present but cannot
            # fire. Say UNKNOWN instead.
            #
            # Deliberately NOT auto-flattening here: _reconcile() runs from
            # can_trade()/check_auto_activate(), i.e. inside execute_order
            # on a hot path with a live event loop, where the flatten would
            # re-enter _reconcile (recursion) and be refused by
            # _run_coroutine anyway. The operator calls retry_flatten()
            # from a sync context; the state shouts until they do.
            self._mark_flatten_unverifiable(
                f"adopted {self._current_level.value} from the shared state "
                "file without measuring positions — retry_flatten() required"
            )

    def _flush(self, clear_all_accounts: bool = False) -> None:
        """Persist THIS slice, preserving every other slice in the file.

        Scoped instance: read, migrate legacy→v2, replace only its own login.
        Global instance: replace the global slice. `clear_all_accounts` is the
        explicit operator reset path (no account = clear the whole board).
        """
        if not self._ks_file:
            return
        with _KS_LOCK:
            raw = _ks_read(self._ks_file) or {}
            if raw.get("_fail_closed") or not raw:
                # A corrupt file is being deliberately replaced by an explicit
                # state change; start from a clean v2 board rather than
                # carrying the corruption forward. Do NOT do this in
                # `_reconcile` — only a writer may clear a fail-closed halt.
                state = {
                    "version": _KS_STATE_VERSION,
                    "global": dict(_INACTIVE_ENTRY),
                    "accounts": {},
                }
            else:
                state = _normalise_state(raw)
            entry = self._own_entry()
            if self._account is None:
                state["global"] = entry
                if clear_all_accounts:
                    state["accounts"] = {
                        key: dict(_INACTIVE_ENTRY) for key in state["accounts"]
                    }
            else:
                state["accounts"][self._account] = entry
            _ks_write(self._ks_file, state)

    def _ensure_reconciled(self) -> None:
        """Gate checks must see the freshest cross-proc truth before deciding."""
        if self._ks_file:
            self._reconcile()

    def check_auto_trigger(
        self,
        daily_loss_pct: float = 0.0,
        weekly_loss_pct: float = 0.0,
        drawdown_pct: float = 0.0,
        volatility_pct: float = 0.0,
    ) -> Optional[Dict[str, Any]]:
        """Dict-returning auto-trigger check (backward compat)."""
        event = self.check_auto_activate(
            daily_pnl_pct=-daily_loss_pct,
            weekly_pnl_pct=-weekly_loss_pct,
            max_drawdown_pct=drawdown_pct,
            volatility_pct=volatility_pct,
        )
        if event is None:
            return None
        return self.status()

    # ── Activation ──────────────────────────────────────────────────────

    def activate(
        self,
        level: KillSwitchLevel | str | None = None,
        reason: str = "",
        trigger: KillSwitchTrigger = KillSwitchTrigger.MANUAL,
        auto_activated: bool = False,
    ) -> KillSwitchEvent:
        """Activate the kill switch at a specified level.

        Parameters
        ----------
        level:
            Kill switch level to activate.
        reason:
            Reason for activation.
        trigger:
            What triggered the activation.
        auto_activated:
            Whether this was automatically triggered.

        Returns
        -------
        KillSwitchEvent
            Record of the activation.
        """
        # A bare string in the `level` slot is the legacy calling convention
        # (manager.py:745, api/routes/agents.py:213), where the reason was passed
        # positionally. Classify it through the canonical mapping instead of
        # assuming LEVEL_1.
        #
        # The old coercion was `level = LEVEL_1` unconditionally, so
        # activate("AUTO_MAX_DRAWDOWN") recorded a systemic drawdown breach as a
        # daily-limit halt. LEVEL_1 is the ONLY level that auto-expires at the
        # day boundary (`_reconcile`), so the halt silently cleared overnight
        # and trading resumed with no human ever having reviewed a 10%
        # drawdown. The journal shows it at scale: 1605 AUTO_WEEKLY_LIMIT and
        # 1044 AUTO_MAX_DRAWDOWN activations, every one at level_1.
        if isinstance(level, str) and not isinstance(level, KillSwitchLevel):
            as_level = _LEVEL_BY_STRING.get(level.strip().lower())
            if as_level is not None:
                # A severity string passed in the level slot: take it at face
                # value and keep the real reason/trigger the caller supplied.
                level = as_level
            else:
                reason = level
                level = level_for_reason(reason)
                # A reason we recognise as a named breach is not a human
                # pressing the button, and the audit trail has to be able to
                # tell the two apart. Stamping MANUAL here is what wrote
                # trigger=manual onto 1605 weekly and 1044 drawdown breaches
                # in the journal. Unknown free text keeps MANUAL: a human did
                # type it, and its level was conservatively raised regardless.
                trigger = TRIGGER_FOR_REASON.get(
                    reason, KillSwitchTrigger.MANUAL
                )
                logger.critical(
                    "Kill switch activated from reason %r at %s (reason→level "
                    "classification, not the default severity)",
                    reason, level.value,
                )

        # Omitting `level` entirely is a caller that does not know its own
        # severity. It used to fall through to a pydantic ValidationError part
        # way through activation — after `_current_level`/`_status` had ALREADY
        # been mutated to an unflushable `None`, and BEFORE `_flush()` ran.
        #
        # What actually broke, precisely: `can_trade()` was fine. It is
        # `self._status == INACTIVE and self._current_level == NONE`, and with
        # `(ACTIVE, None)` the `and` short-circuits on the False first operand
        # and returns False — correctly reporting the halt. The AttributeError
        # came from the callers that dereference the level: `status()` and
        # `stats` both read `self._current_level.value`, and the `current_level`
        # property hands back a bare `None` to anything comparing or formatting
        # it. So the switch kept saying "halted" and every attempt to REPORT
        # that halt raised.
        #
        # The real severity is the cross-process split, not the raise: because
        # the ValidationError fired before `_flush()`, nothing reached the
        # shared state file, so a FRESH process — every other worker, the
        # daemon, the bridge — read `can_trade() == True` while the halted
        # process reported an active switch. A halt that this process believes
        # in and nothing else can see is worse than one at the wrong level.
        # A halt that breaks its own reporting and records nothing is worse
        # still.
        if level is None:
            level = level_for_reason(reason)
            logger.critical(
                "Kill switch activated with NO level for reason %r — "
                "classified as %s. Pass level= explicitly.",
                reason, level.value,
            )

        if level == KillSwitchLevel.NONE:
            logger.warning("Cannot activate kill switch at NONE level")
            return KillSwitchEvent()

        # P1 FIX (2026-08-22): escalation-only guard. A stale process holding
        # in-memory NONE/LEVEL_1 must never _flush() a downgrade over a higher
        # shared level (e.g. overwriting LEVEL_2 weekly breach with LEVEL_1
        # daily, which auto-expires → violation silently lost). Higher shared
        # state always wins; the lower activation is logged and ignored.
        try:
            self._ensure_reconciled()
        except Exception:  # noqa: BLE001 — fail-safe: proceed on reconcile error
            pass
        _ORDER = {
            KillSwitchLevel.NONE: 0,
            KillSwitchLevel.LEVEL_1: 1,
            KillSwitchLevel.LEVEL_2: 2,
            KillSwitchLevel.LEVEL_3: 3,
        }
        if _ORDER.get(level, 0) < _ORDER.get(self._own_level, 0):
            logger.warning(
                "activate(%s) ignored: this scope is already at %s "
                "(escalation-only — downgrade blocked)",
                level.value, self._own_level.value,
            )
            return KillSwitchEvent(
                previous_level=self._own_level, account=self._account or ""
            )

        previous_level = self._current_level
        self._own_level = level
        self._own_status = KillSwitchStatus.ACTIVE
        self._own_activated_at = datetime.now(timezone.utc)
        self._own_reason = reason
        # Effective state: this slice can only raise the switch, never lower
        # the global/other-account halt it inherited.
        self._current_level = max(
            level,
            self._others_level,
            key=lambda lvl: _LEVEL_ORDER.get(lvl.value, 0),
        )
        self._status = KillSwitchStatus.ACTIVE
        self._activated_at = self._own_activated_at

        event = KillSwitchEvent(
            level=level,
            trigger=trigger,
            previous_level=previous_level,
            reason=reason,
            account=self._account or "",
            auto_activated=auto_activated,
        )
        self._events.append(event)

        # C5: persist to shared file so every proc/worker sees one truth
        self._flush()

        # P2: append-only audit log for regulatory compliance
        self._audit_log_event(event)

        # Log and notify
        logger.critical(
            "KILL SWITCH ACTIVATED: Level %s (trigger: %s, reason: %s)",
            level.value, trigger.value, reason,
        )

        # Execute callbacks
        for callback in self._callbacks.get(level, []):
            try:
                callback(event)
            except Exception as e:
                logger.error("Kill switch callback error: %s", e)

        # LEVEL_2/LEVEL_3 promise a flat book. That promise is discharged HERE,
        # inline in the one function every activation path funnels through
        # (manual, weekly-loss, drawdown, stale-data, fail-closed reconcile).
        # It used to live only in `on_activate()`, a callback registry with zero
        # subscribers anywhere in the package: the switch persisted
        # "level_2 = all positions closed" while nothing ever closed one. A
        # guarantee that cannot fire is worse than no guarantee, because the
        # operator stops looking for the breach it was hiding.
        if level in (KillSwitchLevel.LEVEL_2, KillSwitchLevel.LEVEL_3):
            self.flatten_open_positions(reason=f"activation:{event.event_id}")
            # Resting LIMIT/STOP orders are invisible to position-based checks
            # and can still fill after a halt. Cancel them too (best-effort,
            # never raises) so a kill-switch trip leaves no resting exposure.
            try:
                self._cancel_pending_at_boundary()
            except Exception as cancel_err:  # noqa: BLE001
                logger.error("Kill switch pending-order cancel failed: %s", cancel_err)

        return event

    def deactivate(self, reason: str = "Manual deactivation", force: bool = False) -> Optional[KillSwitchEvent]:
        """Deactivate the kill switch.

        Args:
            reason: Reason for deactivation.
            force: If True, bypass cooldown and level-3 approval.
                   Use only after explicit human review.

        Returns
        -------
        KillSwitchEvent or None
            Deactivation record, or None if not active.
        """
        self._ensure_reconciled()
        # Clear THIS slice only. A switch scoped to account A must not be able
        # to clear a halt that belongs to the global slice or to account B.
        if self._own_status != KillSwitchStatus.ACTIVE:
            return None

        # Level 3 requires approval (unless forced)
        if self._own_level == KillSwitchLevel.LEVEL_3 and self._config.level_3_requires_approval and not force:
            if not self._level3_approved:
                logger.warning("Level 3 deactivation requires explicit approval — call approve_level3_deactivation() or pass force=True")
                return None

        # Check cooldown (bypassed if forced)
        if not force and self._own_activated_at:
            elapsed = (datetime.now(timezone.utc) - self._own_activated_at).total_seconds() / 60
            required_cooldown = (
                self._config.level_2_cooldown_minutes
                if self._own_level in (KillSwitchLevel.LEVEL_2, KillSwitchLevel.LEVEL_3)
                else self._config.cooldown_minutes
            )
            if elapsed < required_cooldown:
                logger.warning(
                    "Cannot deactivate: cooldown period not elapsed (%.1f/%d minutes)",
                    elapsed, required_cooldown,
                )
                return None

        # Consume the approval only once the deactivation will actually
        # proceed. Clearing it before the cooldown check burned a valid
        # approval on a premature attempt, leaving the operator to approve
        # again for no reason.
        if self._own_level == KillSwitchLevel.LEVEL_3 and self._config.level_3_requires_approval and not force:
            self._level3_approved = False

        previous_level = self._own_level
        self._own_level = KillSwitchLevel.NONE
        self._own_status = KillSwitchStatus.INACTIVE
        self._own_activated_at = None
        self._own_reason = reason

        # C5: persist this slice so every proc/worker stops halting it. A
        # GLOBAL deactivation is the explicit operator reset and clears all
        # account slices too (the pre-v2 semantic, made explicit).
        self._flush(clear_all_accounts=self._account is None)

        # Effective state after clearing this slice = whatever the other
        # slices still say. A GLOBAL clear also wiped every account slice, so
        # nothing else remains by construction.
        if self._account is None:
            self._others_level = KillSwitchLevel.NONE
        self._current_level = self._others_level
        if self._others_level == KillSwitchLevel.NONE:
            self._status = KillSwitchStatus.INACTIVE
            self._activated_at = None
        else:
            self._status = KillSwitchStatus.ACTIVE

        # Mark last event as resolved
        for event in reversed(self._events):
            if event.level == previous_level and not event.resolved:
                event.resolved = True
                event.resolved_at = datetime.now(timezone.utc)
                break

        logger.info(
            "Kill switch deactivated: %s → NONE (scope: %s, reason: %s)",
            previous_level.value, self._account or "global", reason,
        )
        deact_event = KillSwitchEvent(
            level=KillSwitchLevel.NONE,
            previous_level=previous_level,
            reason=reason,
            account=self._account or "",
        )
        self._audit_log_event(deact_event)
        return deact_event

    def approve_level3_deactivation(self) -> None:
        """Approve Level 3 deactivation. Must be called before deactivate() will succeed."""
        self._level3_approved = True
        logger.info("Level 3 deactivation approved")

    # ── LEVEL_2 flatten ───────────────────────────────────────────────────
    #
    # The whole point of LEVEL_2 is an empty book. Everything below exists to
    # make that true, or to make it LOUD when it is not.
    #
    # Close route: every close is submitted as an engine `Order` through
    # `ExecutionManager.execute_order` with `metadata["reduce_only"] = True`.
    # That flag is the load-bearing part, not a label: `connectors/mt5_broker
    # .place_order` calls `enforce_trading_permission(..., risk_reducing=
    # bool(meta["reduce_only"]))`, and without it the edge gate raises
    # `TradingPermissionDenied` because the permission file currently denies
    # (OOS PF 0.999 < 1.30). The kill switch would then be unable to close the
    # very positions it exists to close — recurrence of the 04e6ddcf
    # real-money defect. With the flag the gate stays ENGAGED (it is still
    # called; it simply treats a risk-reducing action as permitted) and the
    # flatten goes through the one sanctioned order path.
    #
    # Direction: the inverse of the position's own side, taken from MT5's
    # `positions_get()` payload (`type` 0=BUY, 1=SELL). A wrong-direction
    # "close" is a new position on a hedging account and a flip on a netting
    # one, and the duplicate-position gate is skipped for reduce_only, so
    # nothing downstream would catch it. Volume comes from broker truth for
    # the same reason `_open_position_volume` documents: too small leaves
    # residual exposure, too large opens new risk.
    #
    # No SL/TP on a close: MT5 answers `invalid stops` for a market order that
    # still carries them, and the order would fail exactly when it matters.

    def set_flatten_execution_manager_factory(self, factory: Optional[Callable[[], Any]]) -> None:
        """Override how the flatten resolves its ExecutionManager.

        Exists so a host (or a test) that owns its own broker wiring can point
        the flatten at that wiring instead of the module singleton. Passing
        None restores the default: resolve `engine.execution.builder`'s
        sanctioned ExecutionManager on demand.
        """
        self._flatten_execution_manager_factory = factory

    def _resolve_flatten_execution_manager(self) -> Any:
        """Return the ExecutionManager the flatten must close through, or None.

        None means "no broker could be resolved" — NOT "nothing to close". The
        caller must record that as a failed flatten with positions_open
        UNKNOWN, because in production this is what a dead MT5 terminal looks
        like and the account is still fully exposed.
        """
        if self._flatten_execution_manager_factory is not None:
            # An injected resolver may raise the same way build_execution_manager
            # does. Letting that escape activate() would abort the activation
            # itself, leaving the switch NOT active — a broker outage would
            # un-halt trading. Absorb it here and report a failed flatten.
            try:
                return self._flatten_execution_manager_factory()
            except Exception as exc:  # noqa: BLE001 — reported, never propagated
                logger.critical(
                    "Kill switch flatten: execution-manager resolver raised "
                    "(%s: %s) — open positions CANNOT be closed by this process",
                    type(exc).__name__, exc,
                )
                return None
        try:
            from quant_nanggroe.engine.execution.builder import (
                build_execution_manager,
            )

            return build_execution_manager()
        except Exception as exc:  # noqa: BLE001 — recorded as a FAILED flatten below
            # build_execution_manager raises RuntimeError in REAL-ONLY mode when
            # no MT5 account is connected. That is a broker we cannot flatten
            # through, and it is the single most important thing to say out loud:
            # positions are open and there is no way to reach them.
            logger.critical(
                "Kill switch flatten: no reachable ExecutionManager (%s: %s) — "
                "open positions CANNOT be closed by this process",
                type(exc).__name__, exc,
            )
            return None

    def _mark_flatten_unverifiable(self, reason: str) -> None:
        """Record that the LEVEL_2 flat-book guarantee is UNKNOWN, not met."""
        self._flatten_status = FLATTEN_FAILED
        self._flatten_positions_open = None
        self._flatten_last_at = datetime.now(timezone.utc).isoformat()
        self._flatten_errors.append(reason)
        logger.critical(
            "Kill switch flatten UNVERIFIED: %s — positions_open=UNKNOWN. "
            "The switch reads level_2, but 'all positions closed' is NOT "
            "established. Call retry_flatten() once the broker is reachable.",
            reason,
        )

    def _record_flatten_failure(
        self,
        reason: str,
        positions_open: Optional[int] = None,
        *,
        log: bool = True,
    ) -> None:
        """Record a failed flatten. `log=False` when the per-position errors
        already say everything — the caller's own summary is kept out of
        `errors` so that list stays one entry per thing that went wrong."""
        self._flatten_status = FLATTEN_FAILED
        if positions_open is not None:
            self._flatten_positions_open = positions_open
        self._flatten_last_at = datetime.now(timezone.utc).isoformat()
        if log:
            self._flatten_errors.append(reason)
        logger.critical(
            "Kill switch flatten FAILED: %s (positions_open=%s)",
            reason,
            "UNKNOWN" if self._flatten_positions_open is None else self._flatten_positions_open,
        )

    def _open_positions_from_mt5(self, mt5: Any) -> List[Dict[str, Any]]:
        """Enumerate open positions from the raw MT5 payload.

        Returns a list of dicts with the only three fields a close needs:
        ticket, symbol, volume, side. A position missing a ticket, a symbol, a
        positive volume, or a recognisable direction is RAISED, not skipped: a
        position we cannot address is exactly the position we must report as
        still open, and silently dropping it is how "flattened" gets claimed
        with a live position on the book.
        """
        raw = mt5.positions_get() or []
        out: List[Dict[str, Any]] = []
        for pos in raw:
            ticket = getattr(pos, "ticket", None)
            symbol = str(getattr(pos, "symbol", "") or "")
            try:
                volume = float(getattr(pos, "volume", 0.0) or 0.0)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"position {ticket!r} on {symbol!r} has an unreadable volume: {exc}"
                ) from exc
            ptype = getattr(pos, "type", None)
            if ptype is None:
                raise ValueError(
                    f"position {ticket!r} on {symbol!r} exposes no direction "
                    f"(no `type`); a close cannot be aimed without it"
                )
            # MetaTrader5 POSITION_TYPE_BUY == 0, POSITION_TYPE_SELL == 1.
            if int(ptype) == 0:
                close_side = "SELL"
            elif int(ptype) == 1:
                close_side = "BUY"
            else:
                raise ValueError(
                    f"position {ticket!r} on {symbol!r} has unknown direction "
                    f"type={ptype!r}; refusing to guess a close side"
                )
            if ticket is None:
                raise ValueError(
                    f"position on {symbol!r} exposes no ticket; cannot address a close"
                )
            if not symbol:
                raise ValueError(f"position {ticket!r} exposes no symbol")
            if not (volume > 0.0):
                raise ValueError(
                    f"position {ticket!r} on {symbol!r} reports volume={volume!r}; "
                    "not a closeable long/short size"
                )
            out.append(
                {"ticket": ticket, "symbol": symbol, "volume": volume, "close_side": close_side}
            )
        return out

    def _flatten_close_all(self, em: Any, positions: List[Dict[str, Any]]) -> bool:
        """Submit one reduce-only market close per position. True iff all closed.

        Returns False on the first position that does not come back FILLED, and
        records why. `execute_order` returns None for every refusal shape
        (guard veto, risk veto, broker rejection, exception), so a None here is
        a FAILURE, never a "probably fine" — and the reason is pulled from the
        execution audit log, which is where execute_order records it.
        """
        all_ok = True
        for pos in positions:
            order = _flatten_order_for(pos)
            fill = None
            error = ""
            try:
                fill = _run_coroutine(em.execute_order(order))
            except Exception as exc:  # noqa: BLE001 — recorded, never swallowed
                error = f"execute_order raised {type(exc).__name__}: {exc}"
            if fill is None:
                all_ok = False
                if not error:
                    error = self._last_execution_audit_reason(order.id)
                self._flatten_errors.append(
                    f"close of ticket {pos['ticket']} ({pos['symbol']}, "
                    f"{pos['volume']} {pos['close_side']}) FAILED: {error or 'no reason recorded'}"
                )
                logger.critical(
                    "Kill switch flatten: close REJECTED for ticket %s (%s %s): %s",
                    pos["ticket"], pos["close_side"], pos["volume"],
                    error or "no reason recorded",
                )
                continue
            self._flatten_closed.append(
                {
                    "ticket": pos["ticket"],
                    "symbol": pos["symbol"],
                    "volume": pos["volume"],
                    "close_side": pos["close_side"],
                    "order_id": order.id,
                    "reduce_only": True,
                }
            )
        return all_ok

    def _last_execution_audit_reason(self, order_id: str) -> str:
        """Best-effort reason from the ExecutionManager audit log for one order."""
        try:
            em = self._resolve_flatten_execution_manager()
            entries = em.get_audit_log() if em is not None else []
        except Exception:  # noqa: BLE001 — a missing reason must not mask the failure
            return ""
        for entry in reversed(entries or []):
            if entry.get("order_id") == order_id:
                return str(
                    entry.get("reason")
                    or entry.get("action")
                    or entry.get("guard")
                    or entry
                )
        return ""

    def flatten_open_positions(self, reason: str = "manual") -> Dict[str, Any]:
        """Close every open position at market. Idempotent, re-runnable.

        Called automatically by `activate()` at LEVEL_2/LEVEL_3 and available
        as `retry_flatten()` for an operator (or a scheduler) to re-attempt
        while the switch is still active — a broker that was down at the moment
        of the trip gets a second chance, and the state is re-measured, never
        assumed.

        The returned dict is a snapshot of the state that `status()` also
        reports. `positions_open` is an int ONLY when positions were actually
        enumerated; it is None (UNKNOWN) whenever the broker could not be
        reached or read.
        """

        self._flatten_attempts += 1
        self._flatten_closed = []
        self._flatten_errors = []
        self._flatten_last_at = datetime.now(timezone.utc).isoformat()

        em = self._resolve_flatten_execution_manager()
        if em is None:
            self._mark_flatten_unverifiable(
                f"{reason}: no reachable ExecutionManager — cannot enumerate or close positions"
            )
            return self.flatten_state()

        getter = getattr(em, "get_mt5_connector", None)
        mt5 = getter() if callable(getter) else None
        if mt5 is None or not hasattr(mt5, "positions_get"):
            # A broker adapter that cannot enumerate positions is not a broker
            # we can flatten through. Report UNKNOWN, never 0.
            self._mark_flatten_unverifiable(
                f"{reason}: execution manager exposes no MT5 positions_get()"
            )
            return self.flatten_state()

        try:
            positions = self._open_positions_from_mt5(mt5)
        except Exception as exc:  # noqa: BLE001 — recorded as a FAILED flatten
            self._record_flatten_failure(f"{reason}: position read failed: {exc}")
            return self.flatten_state()

        self._flatten_positions_open = len(positions)
        if not positions:
            self._flatten_status = FLATTEN_FLATTENED
            logger.critical(
                "Kill switch flatten: broker reports 0 open positions — flat book CONFIRMED"
            )
            return self.flatten_state()

        # `_flatten_close_all` marks every close `reduce_only=True`. Both the
        # execution gateway and GovernanceVetoGuard exempt risk-reducing orders
        # from kill-switch/loss-budget vetoes, so the switch's own flatten is
        # not refused by the switch. Structural guards still run.
        ok = self._flatten_close_all(em, positions)

        if ok:
            self._flatten_status = FLATTEN_FLATTENED
            self._flatten_positions_open = 0
            logger.critical(
                "Kill switch flatten COMPLETE: %d position(s) closed at market",
                len(self._flatten_closed),
            )
        else:
            remaining = len(positions) - len(self._flatten_closed)
            # log=False: _flatten_close_all already recorded one error per
            # refused position. Adding this summary to `errors` too would make
            # the list say "3 things went wrong" when 2 positions did.
            self._record_flatten_failure(
                f"{reason}: {remaining} of {len(positions)} position(s) not closed",
                positions_open=remaining,
                log=False,
            )
        return self.flatten_state()

    def retry_flatten(self) -> Dict[str, Any]:
        """Operator/scheduler entry point to re-attempt a failed flatten."""
        return self.flatten_open_positions(reason="retry_flatten")

    def retry_flatten_if_needed(self) -> Dict[str, Any]:
        """Re-attempt the flatten ONLY when the last attempt did not complete.

        The automated caller for `retry_flatten()`. Re-attempting is correct
        exactly when the previous attempt left the book in an unestablished
        state (`FLATTEN_FAILED` — either the broker was unreachable, so
        `positions_open` is None/UNKNOWN, or a close was refused). It is wrong
        when the last attempt measured a flat book (`FLATTEN_FLATTENED`) and
        pointless when nothing was ever attempted (`FLATTEN_NOT_ATTEMPTED`,
        e.g. a healthy switch that never tripped): a second pass would burn
        broker calls and inflate `attempts`, implying a close had failed when
        none had.

        Returns `{"status": ..., "flatten": ...}`; `flatten` is absent when no
        retry was warranted, so a caller can tell "did nothing" from "did it".
        """
        if self._flatten_status != FLATTEN_FAILED:
            logger.info(
                "retry_flatten_if_needed: no-op (last flatten status=%s — "
                "nothing unverifiable to re-attempt)",
                self._flatten_status,
            )
            return {
                "status": "skipped",
                "reason": f"last flatten status is {self._flatten_status}",
            }

        logger.critical(
            "Re-attempting FAILED flatten (previous outcome unestablished)"
        )
        result = self.flatten_open_positions(reason="retry_flatten")
        # A retry that succeeds is the same promise discharged, one beat later:
        # the book IS flat for the boundary now in force. Without this the
        # status would keep reading "not done" after a successful retry.
        if self._flatten_status == FLATTEN_FLATTENED:
            self._session_boundary_flattened = True
        return {"status": "retried", "flatten": result}

    # ── Scheduled session flatten (end of trading day) ──────────────────
    #
    # WHY THE BROKER'S D1 BAR AND NOT A CLOCK.
    #
    # There is no session-end time to read. MT5's `SYMBOL_SESSION_OPEN` and
    # `SYMBOL_SESSION_CLOSE` are the open/close PRICE of the current session
    # (0.0 on FX, which is all this account trades), not a time; and
    # `ENUM_SYMBOL_INFO_INTEGER` exposes no session-hours field at all
    # (`SYMBOL_EXPIRATION_TIME` is for futures and 0 on FX). The repository
    # likewise holds no trading calendar, no session config and no timezone
    # handling — a "close at 17:00 America/New_York" literal would be
    # fabricated domain data that misfires on every non-NY symbol and every
    # DST transition.
    #
    # What the broker DOES tell us, and what MT5 itself acts on, is the trade
    # day: `SYMBOL_ORDERS_DAILY` deletes all stops and pending orders "at the
    # end of the day", and a broker's end of day IS the instant its D1 bar
    # rolls over. So the boundary is the D1 bar's open time, read from the
    # broker's OWN session (`MT5Broker.get_rates`) — never from a bare
    # `import MetaTrader5` handle, which returns empty here (see
    # `candle_scheduler.py:286-290`: the MT5 C-API is not thread-safe).
    #
    # FAIL CLOSED. If that bar cannot be read, the boundary is UNKNOWN and
    # this reports UNKNOWN — it does not skip silently and it does not
    # flatten "just in case". A scheduled protection that quietly does nothing
    # on the days it cannot see is precisely the defect this audit is about.

    def _read_session_boundary(self, symbol: Optional[str] = None) -> Optional[int]:
        """Return the broker's current trade-day start (epoch seconds), or None.

        None is UNKNOWN — the broker did not answer. It never means "no
        session" and never means "no boundary crossed".
        """
        self._session_boundary_reads += 1
        try:
            em = self._resolve_flatten_execution_manager()
            if em is None:
                self._session_boundary_error = "no reachable ExecutionManager"
                self._session_boundary_failures += 1
                return None
            sym = symbol or self._session_symbol or self._default_session_symbol()
            if not sym:
                self._session_boundary_error = (
                    "no session symbol configured and none supplied"
                )
                self._session_boundary_failures += 1
                return None
            connector = em.get_mt5_connector() if hasattr(em, "get_mt5_connector") else None
            if connector is None or not hasattr(connector, "get_rates"):
                self._session_boundary_error = (
                    "execution manager exposes no broker get_rates()"
                )
                self._session_boundary_failures += 1
                return None
            # MetaTrader5 TIMEFRAME_D1. Passing the literal keeps the probe
            # free of a bare MetaTrader5 import in a non-MT5 thread.
            from quant_nanggroe.engine.candle_scheduler import MT5_TF_MAP

            bars = connector.get_rates(sym, MT5_TF_MAP["D1"], 2)
            if bars is None or len(bars) < 2:
                self._session_boundary_error = (
                    f"broker returned {0 if bars is None else len(bars)} D1 bar(s) "
                    f"for {sym}; the trade-day boundary is UNKNOWN"
                )
                self._session_boundary_failures += 1
                return None
            boundary = int(bars[-1]["time"])
            self._session_symbol = sym
            self._session_boundary = boundary
            self._session_boundary_error = ""
            return boundary
        except Exception as exc:  # noqa: BLE001 — an unreadable boundary is UNKNOWN
            self._session_boundary_error = f"{type(exc).__name__}: {exc}"
            self._session_boundary_failures += 1
            return None

    def _default_session_symbol(self) -> Optional[str]:
        """The symbol whose trade day defines the session, or None.

        Preference order, and why:
        1. The symbol of an OPEN POSITION — that is the book the flatten has to
           close, so its own trade day is the one that matters most.
        2. Otherwise, the first symbol the connected terminal actually
           reports. MT5's end of day is a property of the account's trade day
           (the same instant its SL/TP levels and pending orders are dropped,
           `SYMBOL_ORDERS_DAILY`), not of one instrument.

        Never invents a name. A made-up symbol returns an empty bar list,
        which is a protection that silently never fires — so when the broker
        cannot name one, this returns None and the caller reports UNKNOWN.
        """
        try:
            em = self._resolve_flatten_execution_manager()
            if em is None:
                return None
            connector = em.get_mt5_connector() if hasattr(em, "get_mt5_connector") else None
            if connector is None or not getattr(connector, "connected", False):
                return None
            positions = self._open_positions_from_mt5(connector)
            if positions:
                return str(positions[0]["symbol"])
            available = getattr(connector, "_available_symbols", None) or {}
            for name, _mode in available.values():
                return str(name)
            return None
        except Exception:  # noqa: BLE001 — UNKNOWN, never an invented symbol
            return None

    def run_session_flatten(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """Flatten the book when the broker's trade day rolls over. Idempotent.

        Called on a schedule by the daemon schedulers. Reads the boundary from
        the broker, and acts ONLY on a genuinely NEW boundary:

        * first successful read of a process is a BASELINE — recorded, not
          acted on. A daemon that starts mid-session must not flatten a book
          it never opened at the end of somebody else's session; there is no
          evidence a boundary was crossed.
        * a boundary equal to the one already handled is a no-op: no second
          close, no second report, no increment of `attempts`.
        * a NEW boundary triggers `flatten_open_positions(reason="session_close")`
          directly. NOT `activate()` — that is the only writer of level/status
          and it calls `_flush()`, which writes the shared kill-switch state
          file that carries a halt. A day ending is not a risk event and must
          not be persisted as one.
        * an UNREADABLE boundary reports UNKNOWN (status
          `"boundary_unknown"`), loudly and repeatedly, and does not flatten.

        Returns the session-flatten state (see `session_flatten_state()`).
        """
        self._session_runs += 1
        self._session_last_at = datetime.now(timezone.utc).isoformat()

        boundary = self._read_session_boundary(symbol)
        if boundary is None:
            logger.critical(
                "Session flatten: trade-day boundary UNKNOWN (%s) — the daily "
                "flatten did NOT run. Open positions may carry past the session "
 "boundary; this is not a clean book.",
                self._session_boundary_error,
            )
            return self.session_flatten_state()

        if not self._session_baseline_taken:
            self._session_baseline_taken = True
            self._session_last_handled = boundary
            logger.info(
                "Session flatten: baseline trade-day boundary recorded at "
                "%s (no flatten — no boundary has been crossed yet)",
                datetime.fromtimestamp(boundary, timezone.utc).isoformat(),
            )
            return self.session_flatten_state()

        if boundary == self._session_last_handled:
            logger.debug(
                "Session flatten: boundary unchanged since last run — no-op"
            )
            return self.session_flatten_state()

        previous = self._session_last_handled
        self._session_last_handled = boundary
        logger.critical(
            "Session flatten: broker trade day rolled over (%s -> %s) — "
            "flattening the book at market (scheduled, not a risk breach)",
            (
                datetime.fromtimestamp(previous, timezone.utc).isoformat()
                if previous is not None
                else "unknown"
            ),
            datetime.fromtimestamp(boundary, timezone.utc).isoformat(),
        )
        self.flatten_open_positions(reason=KillSwitchTrigger.SESSION_CLOSE.value)

        # Positions are not the whole book. A resting LIMIT/STOP is invisible to
        # every position-based check and to the equity curve, yet it can still
        # fill — at the next open, at a price nobody chose in that context, and
        # possibly against a prop firm's overnight-exposure rule.
        #
        # This is deliberately NOT part of `_flatten_status`: that field reports
        # whether POSITIONS went flat, and a pending-order failure must not be
        # reported as a position that stayed open.
        self._session_pending = self._cancel_pending_at_boundary(symbol)
        # Only claim the day's close is handled if it actually was. A failed or
        # unverifiable flatten leaves this False so `session_flatten_state`
        # cannot render this trade day as closed.
        self._session_boundary_flattened = self._flatten_status == FLATTEN_FLATTENED
        # Audit the scheduled flatten as itself. The switch level is untouched:
        # the book is flat because the day ended, not because a limit was hit.
        self._audit_log_event(KillSwitchEvent(
            level=KillSwitchLevel.NONE,
            trigger=KillSwitchTrigger.SESSION_CLOSE,
            reason=(
                "scheduled end-of-session flatten at broker trade-day rollover "
                f"({datetime.fromtimestamp(boundary, timezone.utc).isoformat()}); "
                f"outcome={self._flatten_status}, "
                f"positions_open="
                f"{'UNKNOWN' if self._flatten_positions_open is None else self._flatten_positions_open}"
            ),
            auto_activated=False,
        ))
        if self._flatten_status != FLATTEN_FLATTENED:
            # Do not let an unestablished outcome hide behind a completed
            # schedule entry: `retry_flatten_if_needed` will re-attempt, and
            # the state says why.
            logger.critical(
                "Session flatten COMPLETED THE SCHEDULE BUT DID NOT ESTABLISH "
                "A FLAT BOOK (status=%s, positions_open=%s) — a retry is "
                "required; do NOT read this day as closed.",
                self._flatten_status,
                "UNKNOWN" if self._flatten_positions_open is None else self._flatten_positions_open,
            )
        return self.session_flatten_state()

    def _cancel_pending_at_boundary(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """Clear resting orders at the session boundary. Never raises.

        Advisory about its own confidence: an unreadable broker comes back as
        `enumerable: False`, which is reported rather than smoothed into
        "nothing was resting". A trade day that ends with unknown pending
        exposure must not read as a clean book.
        """
        from quant_nanggroe.engine.risk.pending_orders import (
            cancel_pending,
            plan_pending_cancels,
        )

        # Read the terminal directly. `connectors/mt5_broker` has no
        # module-level accessor for a live handle, and a broad `except` around
        # a non-existent import would have turned that into a silent "broker
        # unavailable" — a boundary cancel that never runs, reported as a
        # reason rather than as a defect.
        try:
            import MetaTrader5 as _mt5
        except Exception as exc:  # noqa: BLE001
            return {
                "attempted": False,
                "cancelled": 0,
                "failed": 0,
                "results": [],
                "reason": f"MetaTrader5 unavailable: {exc}",
            }
        mt5 = _mt5 if hasattr(_mt5, "orders_get") else None

        plan = plan_pending_cancels(mt5)
        result = cancel_pending(mt5, plan)
        if result["cancelled"]:
            logger.critical(
                "Session flatten: cancelled %d resting order(s) at the trade-day "
                "boundary (%d failed) — resting orders are not visible to "
                "position-based risk checks",
                result["cancelled"], result["failed"],
            )
        elif not plan.enumerable:
            logger.critical(
                "Session flatten: pending orders UNKNOWN (%s) — a clean book is "
                "NOT confirmed", plan.reason,
            )
        return result

    def session_flatten_state(self) -> Dict[str, Any]:
        """Scheduled-flatten bookkeeping, for status()/stats and the API.

        `boundary` is None (UNKNOWN) whenever the broker did not answer. It is
        never 0 and never a local-clock substitute: 0 is epoch, which would
        read as "the boundary was the start of time" and is not a measurement
        of anything.
        """
        return {
            "boundary": self._session_boundary,
            "boundary_symbol": self._session_symbol,
            "boundary_error": self._session_boundary_error,
            "boundary_reads": self._session_boundary_reads,
            "boundary_failures": self._session_boundary_failures,
            "last_handled_boundary": self._session_last_handled,
            "baseline_taken": self._session_baseline_taken,
            "runs": self._session_runs,
            "last_at": self._session_last_at,
            # Whether a flat book has been ESTABLISHED for the boundary now in
            # force — by the scheduled flatten itself or by a retry of it.
            # Deliberately not AND-ed with `_flatten_status`: that conjunction
            # made this flag unfalsifiable in one direction and wrong in the
            # other (a successful retry after a refused close still leaves the
            # switch reading "not done").
            "flatten_attempted_for_boundary": self._session_boundary_flattened,
            # Whether the last schedule entry established a flat book. None
            # when nothing has run yet — UNKNOWN, not "fine".
            "last_run_established_flat_book": (
                self._flatten_status if self._session_runs > 0 else None
            ),
            # Resting (unfilled) orders are a SEPARATE kind of exposure from
            # positions: a stranded LIMIT/STOP can fill after the flatten ran.
            # None means the boundary cancel has not run yet — UNKNOWN, not
            # "there was nothing resting".
            "pending_cancelled": self._session_pending,
        }

    def flatten_state(self) -> Dict[str, Any]:
        """The flatten outcome, as reported to status()/stats and the API.

        `positions_open` is None whenever it is not a measurement. Callers MUST
        treat None as "unknown", never as "zero" — a None rendered as 0 is how a
        dead broker shows a clean account.
        """
        return {
            "status": self._flatten_status,
            "positions_open": self._flatten_positions_open,
            "attempts": self._flatten_attempts,
            "closed": list(self._flatten_closed),
            "errors": list(self._flatten_errors),
            "last_at": self._flatten_last_at,
        }

    # ── Auto-activation checks ──────────────────────────────────────────

    def check_auto_activate(
        self,
        daily_pnl_pct: float = 0.0,
        weekly_pnl_pct: float = 0.0,
        max_drawdown_pct: float = 0.0,
        volatility_pct: float = 0.0,
    ) -> Optional[KillSwitchEvent]:
        """Check if auto-activation conditions are met.

        Parameters
        ----------
        daily_pnl_pct:
            Current daily P&L as percentage (negative for loss).
        weekly_pnl_pct:
            Current weekly P&L as percentage (negative for loss).
        max_drawdown_pct:
            Current maximum drawdown percentage.
        volatility_pct:
            Current market volatility percentage.

        Returns
        -------
        KillSwitchEvent or None
            Activation event if triggered, else None.
        """
        self._ensure_reconciled()  # C5: see freshest cross-proc activation before deciding

        # Escalation is monotonic. The old code returned immediately whenever
        # the switch was ACTIVE, so a Level 1 daily-loss halt swallowed a later
        # Level 3 drawdown: the heavier breach never raised the level, never
        # appended an event, and never flattened the book. Now every trip is
        # evaluated and only a strictly higher level is recorded.
        active_rank = (
            _LEVEL_ORDER.get(self._current_level.value, 0)
            if self._status == KillSwitchStatus.ACTIVE
            else 0
        )

        def _escalate(level: KillSwitchLevel, reason: str, trigger: KillSwitchTrigger):
            if _LEVEL_ORDER.get(level.value, 0) <= active_rank:
                logger.info(
                    "Kill switch already ACTIVE at %s; breach %r maps to %s and "
                    "does not escalate",
                    self._current_level.value, reason, level.value,
                )
                return None
            return self.activate(
                level=level,
                reason=reason,
                trigger=trigger,
                auto_activated=True,
            )

        # Check daily loss
        daily_loss = abs(min(0, daily_pnl_pct))
        if daily_loss >= self._config.auto_daily_loss_pct:
            return _escalate(
                KillSwitchLevel.LEVEL_1,
                f"Daily loss {daily_loss:.2f}% exceeded threshold {self._config.auto_daily_loss_pct}%",
                KillSwitchTrigger.DAILY_LOSS_EXCEEDED,
            )

        # Check weekly loss
        weekly_loss = abs(min(0, weekly_pnl_pct))
        if weekly_loss >= self._config.auto_weekly_loss_pct:
            return _escalate(
                KillSwitchLevel.LEVEL_2,
                f"Weekly loss {weekly_loss:.2f}% exceeded threshold {self._config.auto_weekly_loss_pct}%",
                KillSwitchTrigger.WEEKLY_LOSS_EXCEEDED,
            )

        # Check max drawdown. The level comes from REASON_LEVEL, not from a
        # number typed here: this branch is the one that shipped LEVEL_2 for a
        # drawdown while `REASON_LEVEL["AUTO_MAX_DRAWDOWN"]` said LEVEL_3, and
        # a divergent copy inside the module that declares itself canonical is
        # exactly how the numbers drift apart again. Same routing as
        # `RiskManager._auto_check_kill_switch`.
        if max_drawdown_pct >= self._config.auto_max_drawdown_pct:
            return _escalate(
                level_for_reason("AUTO_MAX_DRAWDOWN"),
                f"Drawdown {max_drawdown_pct:.2f}% exceeded threshold {self._config.auto_max_drawdown_pct}%",
                KillSwitchTrigger.DRAWDOWN_EXCEEDED,
            )

        # Check volatility spike
        if volatility_pct >= self._config.auto_volatility_spike_pct:
            return _escalate(
                KillSwitchLevel.LEVEL_1,
                f"Volatility {volatility_pct:.2f}% spike exceeded threshold",
                KillSwitchTrigger.VOLATILITY_SPIKE,
            )

        return None

    # ── Query methods ───────────────────────────────────────────────────

    def check_warning(
        self,
        daily_pnl_pct: float = 0.0,
        weekly_pnl_pct: float = 0.0,
        max_drawdown_pct: float = 0.0,
        volatility_pct: float = 0.0,
    ) -> bool:
        """Check if any metric is approaching its auto-activation threshold.

        Returns True if any metric exceeds EARLY_WARNING_THRESHOLD (80%)
        of its limit. Does NOT trigger the kill switch — just returns a flag.

        Parameters
        ----------
        daily_pnl_pct:
            Current daily P&L as percentage (negative for loss).
        weekly_pnl_pct:
            Current weekly P&L as percentage (negative for loss).
        max_drawdown_pct:
            Current maximum drawdown percentage.
        volatility_pct:
            Current market volatility percentage.

        Returns
        -------
        bool
            True if any metric is in the warning zone.
        """
        daily_loss = abs(min(0, daily_pnl_pct))
        if daily_loss >= self._config.auto_daily_loss_pct * EARLY_WARNING_THRESHOLD:
            logger.info("Early warning: daily loss %.2f%% approaching limit", daily_loss)
            return True

        weekly_loss = abs(min(0, weekly_pnl_pct))
        if weekly_loss >= self._config.auto_weekly_loss_pct * EARLY_WARNING_THRESHOLD:
            logger.info("Early warning: weekly loss %.2f%% approaching limit", weekly_loss)
            return True

        if max_drawdown_pct >= self._config.auto_max_drawdown_pct * EARLY_WARNING_THRESHOLD:
            logger.info("Early warning: drawdown %.2f%% approaching limit", max_drawdown_pct)
            return True

        if volatility_pct >= self._config.auto_volatility_spike_pct * EARLY_WARNING_THRESHOLD:
            logger.info("Early warning: volatility %.2f%% approaching limit", volatility_pct)
            return True

        return False

    def can_trade(self) -> bool:
        """Check if new trades are allowed.

        Reconciles with the shared file first so this worker halts the instant
        ANY other process (worker A, daemon, bridge) activates the switch.
        """
        self._ensure_reconciled()
        return self._status == KillSwitchStatus.INACTIVE and self._current_level == KillSwitchLevel.NONE

    def can_hold_positions(self) -> bool:
        """Check if holding existing positions is allowed."""
        return self._current_level != KillSwitchLevel.LEVEL_3

    # ── Callbacks ───────────────────────────────────────────────────────

    def on_activate(self, level: KillSwitchLevel, callback: Callable[[KillSwitchEvent], None]) -> None:
        """Register a callback for a specific kill switch level."""
        self._callbacks.setdefault(level, []).append(callback)

    # ── Properties ──────────────────────────────────────────────────────

    @property
    def current_level(self) -> KillSwitchLevel:
        return self._current_level

    @property
    def events(self) -> List[KillSwitchEvent]:
        return list(self._events)

    @property
    def config(self) -> KillSwitchConfig:
        return self._config

    @property
    def stats(self) -> Dict[str, Any]:
        """Kill switch statistics."""
        return {
            "current_level": self._current_level.value,
            "status": self._status.value,
            "is_active": self.is_active,
            "can_trade": self.can_trade(),
            "total_events": len(self._events),
            "auto_activations": sum(1 for e in self._events if e.auto_activated),
            "manual_activations": sum(1 for e in self._events if not e.auto_activated),
            # Same honesty requirement as status(): the level-2 flat-book
            # claim is only as good as its last measurement.
            "flatten": self.flatten_state(),
            # Same honesty requirement as status() for the SCHEDULED close.
            "session_flatten": self.session_flatten_state(),
        }


def reload_kill_thresholds() -> None:
    """Hot-reload kill thresholds from live risk config (UI editable, entire QNA follows)."""
    try:
        from quant_nanggroe.engine.risk.constants import reload_risk_constants

        reload_risk_constants()
        # re-import after reload to get new values
        # patch module-level defaults if any class uses them
        import quant_nanggroe.engine.risk.kill_switch as _ks_mod
        from quant_nanggroe.engine.risk.constants import (
            KILL_SWITCH_DAILY_PNL,
            KILL_SWITCH_DRAWDOWN_PCT,
            KILL_SWITCH_WEEKLY_PNL,
        )

        # update any cached config that may have been created with old values
        # (KillSwitchConfig defaults are read at __init__, so new instances will pick up new constants)
        _ks_mod.KILL_SWITCH_DAILY_PNL = KILL_SWITCH_DAILY_PNL  # type: ignore
        _ks_mod.KILL_SWITCH_WEEKLY_PNL = KILL_SWITCH_WEEKLY_PNL  # type: ignore
        _ks_mod.KILL_SWITCH_DRAWDOWN_PCT = KILL_SWITCH_DRAWDOWN_PCT  # type: ignore
    except Exception:
        pass
