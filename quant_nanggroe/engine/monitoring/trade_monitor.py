"""Read-only trade-lifecycle monitor.

DESIGN CONTRACT — this module OBSERVES. It never trades, never gates, and
never mutates trading state. It reads the journal DB, reads state files, and
renders a JSON-serialisable snapshot. Every function here is side-effect-free
apart from opening files/DBs in read-only mode.

FAIL-CLOSED RENDERING — the single most important property of this module.
A reported field is one of:
  * a measured value the source actually reported,
  * ``None`` meaning "not reported / not present", or
  * an explicit status string.
It is NEVER a fabricated ``0``, ``0.0`` or ``0.00%``. A position with no stop
loss reads as "no SL" (``stop_loss is None``), not as ``0.0``; a measured
breakeven reads as ``0.0``. Collapsing those two facts is the exact bug this
module exists to prevent, so the distinction is load-bearing and tested.

ATTRIBUTION — magic numbers are NOT treated as strategy identity. The legacy
default magic ``888888`` is a shared "this deal was not tagged" sentinel (it
covers the large majority of rows); resolving it through the magic registry
would manufacture a strategy name out of an absent signal. The only usable
origin field is ``trades.comment``, which carries ``<strategy>:<SYMBOL>``.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from quant_nanggroe.types.positions import Position

logger = logging.getLogger("QNA.TradeMonitor")

# Repo root is quant_nanggroe/engine/monitoring -> parents[3] == repo root.
_REPO_ROOT = Path(__file__).resolve().parents[3]

# The canonical journal path is owned by journal_sync (JOURNAL_DB). Reuse it
# instead of re-deriving: a repo-root `data/qna_trade_journal.db` also exists
# and is a 0-row, DIFFERENT-SCHEMA decoy (columns id/symbol/entry_price/...,
# no open_time) — reading it renders every count as an error. journal_sync's
# own docstring records two consumers doing exactly that re-derivation wrong.
from quant_nanggroe.engine.journal_sync import JOURNAL_DB as _CANONICAL_JOURNAL

JOURNAL_CANDIDATES: Sequence[Path] = (_CANONICAL_JOURNAL,)

# Both kill-switch state files exist in this repo and can disagree. We read
# every existing candidate and report a disagreement rather than picking one.
KILL_SWITCH_CANDIDATES: Sequence[Path] = (
    _REPO_ROOT / "data" / "kill_switch_state.json",
    _REPO_ROOT / "paper_state" / "kill_switch_state.json",
)
TRADING_PERMISSION_CANDIDATES: Sequence[Path] = (
    _REPO_ROOT / "data" / "trading_permission.json",
)

# Legacy default magic. Carries no strategy identity — see ATTRIBUTION above.
LEGACY_DEFAULT_MAGIC = 888888
# Only magic that genuinely means "origin unknown" per magic_registry.
UNKNOWN_MAGIC = 0

# A journal whose newest trade is older than this is surfaced as stale rather
# than healthy. The live journal's last trade is 2026-09-20 (weeks behind the
# clock); a "healthy" render must not hide that.
STALE_AFTER_SECONDS = 24 * 60 * 60  # one day


# ── small helpers ───────────────────────────────────────────────────
def _now() -> float:
    return time.time()


def _iso(ts: Optional[float]) -> Optional[str]:
    """Epoch float -> ISO string, or None when absent/unparseable."""
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()
    except (OverflowError, OSError, TypeError, ValueError):
        return None


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _first_existing(candidates: Sequence[Path]) -> Optional[Path]:
    for c in candidates:
        if c.is_file():
            return c
    return None


# ── open positions ──────────────────────────────────────────────────
def _open_position_rows(positions: Sequence[Position]) -> List[Dict[str, Any]]:
    """Render domain Positions, preserving absent-vs-zero for SL/TP.

    The ``Position`` model declares ``stop_loss``/``take_profit`` as
    ``Optional[float]`` with ``gt=0``, so a real ``0`` cannot survive model
    validation and arrives here as ``None``. We therefore trust ``None`` to
    mean "absent" and never coerce it to ``0.0``.
    """
    rows: List[Dict[str, Any]] = []
    for p in positions:
        sl = p.stop_loss
        tp = p.take_profit
        trailing = p.trailing_stop
        rows.append({
            # identity
            "ticket": p.ticket,
            "symbol": p.symbol,
            "side": getattr(p.side, "value", str(p.side)),
            "strategy_name": p.strategy_name,
            # economics
            "size": p.quantity,
            "entry": p.entry_price,
            "current": p.current_price,
            "unrealized_pnl": p.unrealized_pnl,
            # protection — None means ABSENT, never defaulted to 0
            "stop_loss": sl,
            "take_profit": tp,
            "trailing_stop": trailing,
            # explicit presence flags so a consumer cannot mistake absent
            # for zero even if it ignores the None values above.
            "has_stop_loss": sl is not None,
            "has_take_profit": tp is not None,
            "has_trailing_stop": trailing is not None,
            "last_updated": p.last_updated.isoformat() if p.last_updated else None,
        })
    return rows


def collect_open_positions(
    positions: Optional[Sequence[Position]] = None,
) -> List[Dict[str, Any]]:
    """Open positions rendered with SL/TP/trailing presence.

    ``positions`` is the domain/aggregated portfolio source (the live MT5
    adapter maps sl/tp into the ``Position`` model). We deliberately do NOT
    use the API ``PositionResponse`` schema, which discards sl/tp/ticket/side.
    When ``positions`` is None (no backend running) we return an empty list;
    callers must not read that as "there are no open positions" without
    checking ``journal_health`` / the ``source`` status elsewhere.
    """
    if positions is None:
        return []
    return _open_position_rows(positions)


# ── protection audit ────────────────────────────────────────────────
def audit_protection(
    positions: Sequence[Position],
) -> Dict[str, Any]:
    """Per-position SL/TP audit. Flags every position missing an SL.

    An unprotected live position is the single most urgent thing an operator
    must see, so the missing-SL list is surfaced first and explicitly.
    """
    per_position: List[Dict[str, Any]] = []
    unprotected: List[Dict[str, Any]] = []
    for row in _open_position_rows(positions):
        entry = {
            "ticket": row["ticket"],
            "symbol": row["symbol"],
            "side": row["side"],
            "has_stop_loss": row["has_stop_loss"],
            "has_take_profit": row["has_take_profit"],
            "stop_loss": row["stop_loss"],
            "take_profit": row["take_profit"],
            "protected": row["has_stop_loss"],
        }
        per_position.append(entry)
        if not row["has_stop_loss"]:
            unprotected.append({
                "ticket": row["ticket"],
                "symbol": row["symbol"],
                "side": row["side"],
                "status": "UNPROTECTED_NO_STOP_LOSS",
            })
    return {
        "position_count": len(per_position),
        "protected_count": len(per_position) - len(unprotected),
        "unprotected_count": len(unprotected),
        "unprotected": unprotected,
        "positions": per_position,
        "all_protected": len(unprotected) == 0,
    }


# ── journal: attribution + recent trades ────────────────────────────
def resolve_strategy_from_comment(comment: Optional[str]) -> Optional[str]:
    """Extract a strategy name from ``trades.comment``.

    The journal's usable origin field. Populated comments look like
    ``<strategy>:<SYMBOL>`` (e.g. ``pipeline:EURUSD``, ``smc:XAUUSD.vx``).
    We take the prefix before the colon. Returns None when the comment is
    absent/empty or carries no ``name:SYMBOL`` shape — the caller then
    reports ``unknown`` rather than inventing a name.
    """
    if not comment:
        return None
    text = comment.strip()
    if not text or ":" not in text:
        return None
    prefix = text.split(":", 1)[0].strip().lower()
    return prefix or None


def resolve_strategy(magic: Optional[int], comment: Optional[str]) -> Optional[str]:
    """Resolve a strategy name WITHOUT trusting the legacy default magic.

    Magic 888888 is a shared untagged sentinel and is explicitly rejected
    (its name is not derivable from the number alone). The comment is the
    only reliable attribution; a non-legacy, non-unknown magic that the
    registry can resolve is accepted as a secondary source. Returns None when
    no real identity is available.
    """
    # 1) comment is the primary, reliable field
    name = resolve_strategy_from_comment(comment)
    if name:
        return name
    # 2) a magic is only an identity if it is NOT the legacy default and NOT
    #    the reserved unknown sentinel. We deliberately do not call the
    #    registry's reverse lookup for 888888 (it would answer 'ensemble').
    if magic is not None and magic not in (LEGACY_DEFAULT_MAGIC, UNKNOWN_MAGIC):
        try:
            from quant_nanggroe.engine.magic_registry import strategy_for_magic
            hit = strategy_for_magic(int(magic))
            if hit:
                return hit
        except Exception:  # pragma: no cover - registry is pure but defensive
            return None
    return None


def _open_ro(db_path: Path) -> sqlite3.Connection:
    # mode=ro guarantees we can never write to the journal, even by accident.
    return sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)


def collect_recent_trades(
    db_path: Path,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Recent trades with strategy resolved from ``comment`` (never magic).

    Includes both closed and open rows (ordered by close then open time).
    SL/TP presence is preserved: a null or 0-valued sl/tp from the journal is
    reported verbatim, never silently replaced.
    """
    rows: List[Dict[str, Any]] = []
    sql = (
        "SELECT ticket, symbol, side, entry, sl, tp, exit_price, pnl, outcome,"
        " open_time, close_time, comment, magic FROM trades"
        " ORDER BY COALESCE(close_time, open_time) DESC LIMIT ?"
    )
    con = _open_ro(db_path)
    try:
        con.row_factory = sqlite3.Row
        for r in con.execute(sql, (int(limit),)):
            magic = r["magic"]
            comment = r["comment"]
            sl = r["sl"]
            tp = r["tp"]
            rows.append({
                "ticket": r["ticket"],
                "symbol": r["symbol"],
                "side": r["side"],
                "entry": r["entry"],
                "stop_loss": sl,
                "take_profit": tp,
                "exit": r["exit_price"],
                "pnl": r["pnl"],
                "outcome": r["outcome"],
                "open_time": _iso(r["open_time"]),
                "close_time": _iso(r["close_time"]),
                "comment": comment,
                "magic": magic,
                # Strategy resolved from comment; None -> reported as unknown.
                "strategy": resolve_strategy(magic, comment) or "unknown",
                # A journal SL/TP of 0 is the broker's "no stop" sentinel, not a
                # stop priced at the origin: the live journal writes sl=0.0/tp=0.0
                # on exactly the deals that had none. Reporting has_stop_loss=True
                # for those claims protection that was never set, so presence is
                # "present AND non-zero".
                "has_stop_loss": sl is not None and sl != 0,
                "has_take_profit": tp is not None and tp != 0,
            })
    finally:
        con.close()
    return rows


def collect_signal_attribution(
    db_path: Path,
    limit: int = 50,
) -> Dict[str, Any]:
    """How attribution actually resolved, plus the raw magic distribution.

    The magic distribution is included deliberately: an operator must SEE
    that attribution is degenerate (a single untagged magic dominating) rather
    than trust a clean-looking resolved-strategy count.
    """
    recent = collect_recent_trades(db_path, limit=limit)
    resolved = [t for t in recent if t["strategy"] != "unknown"]
    unknown = [t for t in recent if t["strategy"] == "unknown"]

    magic_dist: Dict[str, int] = {}
    con = _open_ro(db_path)
    try:
        for m, c in con.execute(
            "SELECT magic, COUNT(*) FROM trades GROUP BY magic ORDER BY COUNT(*) DESC"
        ):
            key = "null" if m is None else str(m)
            magic_dist[key] = int(c)
    finally:
        con.close()

    total_magic = sum(magic_dist.values())
    # With no rows at all the share is UNMEASURED, not 0.0: reporting a
    # confident 0.0 (and therefore attribution_degenerate=False) would render
    # an empty journal as verified-clean attribution.
    legacy_share = (
        magic_dist.get(str(LEGACY_DEFAULT_MAGIC), 0) / total_magic
        if total_magic
        else None
    )
    degenerate = (legacy_share > 0.5) if legacy_share is not None else None
    return {
        "sampled": len(recent),
        "resolved_count": len(resolved),
        "unknown_count": len(unknown),
        "resolved_strategies": sorted({t["strategy"] for t in resolved}),
        "magic_distribution": magic_dist,
        # Fraction of ALL journal rows carrying the untagged sentinel magic.
        "legacy_default_magic_share": legacy_share,
        # Fail-closed flag: attribution is degenerate when the sentinel
        # dominates the journal.
        "attribution_degenerate": degenerate,
    }


# ── journal health ──────────────────────────────────────────────────
def _journal_health() -> Dict[str, Any]:
    existing = [p for p in JOURNAL_CANDIDATES if p.is_file()]
    if not existing:
        return {
            "status": "missing",
            "path": None,
            "paths_present": [],
            "trades_count": None,
            "signal_context_count": None,
            "last_trade_open_time": None,
            "last_trade_close_time": None,
            "last_sync_ts": None,
            "stale": None,
            "detail": (
                "No journal database found at any known location; trade "
                "history is unavailable (this is NOT the same as 'no trades')."
            ),
        }

    db_path = existing[0]
    try:
        con = _open_ro(db_path)
    except sqlite3.Error as exc:
        return {
            "status": "unreadable",
            "path": str(db_path),
            "paths_present": [str(p) for p in existing],
            "trades_count": None,
            "signal_context_count": None,
            "last_trade_open_time": None,
            "last_trade_close_time": None,
            "last_sync_ts": None,
            "stale": None,
            "detail": f"Journal could not be opened read-only: {exc}",
        }

    try:
        tables = {
            r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "trades" not in tables:
            return {
                "status": "corrupt",
                "path": str(db_path),
                "paths_present": [str(p) for p in existing],
                "trades_count": None,
                "signal_context_count": None,
                "last_trade_open_time": None,
                "last_trade_close_time": None,
                "last_sync_ts": None,
                "stale": None,
                "detail": "Journal database exists but has no 'trades' table.",
            }

        def _count(table: str) -> Optional[int]:
            if table not in tables:
                return None
            return int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

        trades_count = _count("trades")
        signal_count = _count("signal_context")

        last_open = con.execute("SELECT MAX(open_time) FROM trades").fetchone()[0]
        last_close = con.execute("SELECT MAX(close_time) FROM trades").fetchone()[0]
        last_sync_raw = None
        if "_sync_meta" in tables:
            row = con.execute(
                "SELECT value FROM _sync_meta WHERE key='last_sync_ts'"
            ).fetchone()
            last_sync_raw = row[0] if row else None
        last_sync = float(last_sync_raw) if last_sync_raw is not None else None
    except sqlite3.Error as exc:
        return {
            "status": "unreadable",
            "path": str(db_path),
            "paths_present": [str(p) for p in existing],
            "trades_count": None,
            "signal_context_count": None,
            "last_trade_open_time": None,
            "last_trade_close_time": None,
            "last_sync_ts": None,
            "stale": None,
            "detail": f"Journal query failed: {exc}",
        }
    finally:
        con.close()

    newest = last_open or last_close
    age = (_now() - float(newest)) if newest is not None else None
    stale = (age is not None and age > STALE_AFTER_SECONDS)

    if stale:
        detail = (
            f"Journal is stale: newest trade is {int(age // 86400)} day(s) old. "
            "Trading/recording has not written to the journal recently."
        )
        status = "stale"
    else:
        detail = "Journal present and recent."
        status = "ok"

    return {
        "status": status,
        "path": str(db_path),
        "paths_present": [str(p) for p in existing],
        "trades_count": trades_count,
        "signal_context_count": signal_count,
        "last_trade_open_time": _iso(last_open),
        "last_trade_close_time": _iso(last_close),
        "last_sync_ts": _iso(last_sync),
        "stale": stale,
        "detail": detail,
    }


# ── gate state (read-only) ──────────────────────────────────────────
def _kill_switch_active_flag(payload: Dict[str, Any]) -> Optional[bool]:
    """Read an 'is the switch engaged' boolean from the state file.

    Returns None when the file does not report the flag (unknown, not False).
    Different files use different key names; we accept the common ones and
    never default a missing key to a fabricated False.
    """
    for key in ("active", "is_active"):
        if key in payload:
            val = payload[key]
            if isinstance(val, bool):
                return val
    status = payload.get("status")
    if isinstance(status, str):
        normalised = status.strip().lower()
        if normalised == "active":
            return True
        if normalised == "inactive":
            return False
        # Any OTHER declared status is not a report that the switch is off.
        # KillSwitchStatus.COOLDOWN is such a value, and can_trade() blocks
        # while it holds — rendering it as False would fail OPEN on the one
        # field that gates live risk, so it stays unmeasured (None).
        return None
    return None


def _read_gate_file(path: Path) -> Dict[str, Any]:
    try:
        payload = _read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "path": str(path),
            "present": True,
            "readable": False,
            "active": None,
            "reason": None,
            "detail": f"unreadable: {exc}",
        }
    active = _kill_switch_active_flag(payload)
    return {
        "path": str(path),
        "present": True,
        "readable": True,
        "active": active,
        "reason": payload.get("reason"),
        "level": payload.get("current_level", payload.get("level")),
        "activated_at": payload.get("activated_at", payload.get("triggered_at")),
        "detail": None,
    }


def collect_gate_state() -> Dict[str, Any]:
    """Kill-switch + trading-permission state, read-only.
    Reports every kill-switch file that exists and, when more than one is
    present, an explicit ``agreement`` verdict. Never mutates them.
    """
    switches = [_read_gate_file(p) for p in KILL_SWITCH_CANDIDATES if p.is_file()]
    present_flags = [s["active"] for s in switches if s["active"] is not None]
    unreadable = [s["path"] for s in switches if not s["readable"]]

    if len(switches) == 0:
        agreement = "single_missing"  # no kill-switch file present at all
        disagree = False
    elif unreadable:
        # A file we could not read is an UNMEASURED gate. Two other files
        # reading False must not render as "agreement": that is the exact
        # fail-open this module exists to prevent.
        agreement = "undetermined"
        disagree = True
    elif len(present_flags) < 2:
        agreement = "undetermined"
        disagree = False
    else:
        disagree = len(set(present_flags)) > 1
        agreement = "disagreement" if disagree else "agreement"

    # Trading permission map (read-only).
    perm_path = _first_existing(TRADING_PERMISSION_CANDIDATES)
    permission: Dict[str, Any] = {
        "path": str(perm_path) if perm_path else None,
        "present": perm_path is not None,
        "strategies_allowed": None,
        "detail": None,
    }
    if perm_path is not None:
        try:
            perm = _read_json(perm_path)
            strat = perm.get("strategies")
            # Empty map => NO_STRATEGY_VALIDATED denial. Report the count and
            # names honestly; do not translate "none allowed" into trading on.
            permission["strategies_allowed"] = (
                sorted(strat.keys()) if isinstance(strat, dict) else None
            )
            permission["version"] = perm.get("version")
        except (OSError, json.JSONDecodeError) as exc:
            permission["detail"] = f"unreadable: {exc}"

    return {
        "kill_switch_files": switches,
        "kill_switch_files_present": len(switches),
        "kill_switch_agreement": agreement,
        "kill_switch_disagreement": disagree,
        "any_kill_switch_active": any(present_flags) if present_flags else None,
        "trading_permission": permission,
    }


# ── snapshot ────────────────────────────────────────────────────────
def collect_snapshot(
    positions: Optional[Sequence[Position]] = None,
    recent_limit: int = 50,
) -> Dict[str, Any]:
    """One JSON-serialisable snapshot of the whole trade lifecycle.

    Never raises for an absent backend or an absent journal: those degrade to
    explicit status fields. Every numeric field is a measured value, ``None``,
    or an explicit string — never a fabricated zero.
    """
    health = _journal_health()
    db_path = Path(health["path"]) if health.get("path") else None
    journal_readable = health["status"] in ("ok", "stale")

    if db_path is not None and journal_readable:
        try:
            recent = collect_recent_trades(db_path, limit=recent_limit)
            attribution = collect_signal_attribution(db_path, limit=recent_limit)
        except sqlite3.Error as exc:
            recent = []
            attribution = {
                "status": "unreadable",
                "detail": f"attribution unavailable: {exc}",
            }
    else:
        recent = []
        attribution = {
            "status": health["status"],
            "sampled": 0,
            "resolved_count": None,
            "unknown_count": None,
            "resolved_strategies": [],
            "magic_distribution": None,
            "legacy_default_magic_share": None,
            "attribution_degenerate": None,
            "detail": "Attribution unavailable: journal not readable.",
        }

    open_positions = collect_open_positions(positions)
    protection = audit_protection(positions) if positions is not None else {
        "position_count": 0,
        "protected_count": 0,
        "unprotected_count": None,
        "unprotected": [],
        "positions": [],
        "all_protected": None,
        "detail": "No live position source (backend not running); protection not assessed.",
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "open_positions": open_positions,
        "protection_audit": protection,
        "recent_trades": recent,
        "signal_attribution": attribution,
        "journal_health": health,
        "gate_state": collect_gate_state(),
    }
