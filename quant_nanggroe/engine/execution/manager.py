"""Execution Manager with Smart Order Routing.

Manages order execution across multiple brokers with:
- Smart order routing (choose best broker for each order)
- Guard pipeline enforcement
- Position tracking and reconciliation
- Fill tracking and audit trail

Extracted from OpenAlice's ExecutionManager.
"""

from __future__ import annotations

import copy
import inspect
import json
import logging
import math
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from quant_nanggroe.engine.execution.base import (
    Broker,
    CopytradeFill,
    Fill,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from quant_nanggroe.engine.execution.fill import FillTracker
from quant_nanggroe.engine.execution.guards.cooldown import CooldownGuard
from quant_nanggroe.engine.execution.guards.liquidity import LiquidityFilterGuard
from quant_nanggroe.engine.execution.guards.max_position import MaxPositionGuard
from quant_nanggroe.engine.execution.guards.whitelist import WhitelistGuard
from quant_nanggroe.engine.execution.order import OrderManager
from quant_nanggroe.engine.execution.risk_reduction import (
    reducing_position_ticket,
    verify_risk_reducing,
)
from quant_nanggroe.engine.risk.kill_switch import KillSwitch
from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied
from quant_nanggroe.engine.risk.veto_guard import GovernanceVetoGuard

if TYPE_CHECKING:
    from quant_nanggroe.engine.risk.manager import RiskManager

logger = logging.getLogger(__name__)


def metadata_overrides(metadata: Any) -> dict[str, Any]:
    """Extract perStrategy/perRegime risk-override keys from order metadata.

    Contract with the live-fill writer (agentic/autonomous.py _make_decision):
    writer sets "strategy" + "regime" (and legacy "strategy_name" for
    backward compat). Reader accepts both keys â€” fail-closed: missing keys
    yield None (global defaults apply), never a fabricated strategy/regime.
    """
    if not isinstance(metadata, dict):
        return {"strategy": None, "regime": None}
    return {
        "strategy": metadata.get("strategy") or metadata.get("strategy_name") or None,
        "regime": metadata.get("regime") or None,
    }


def _journal_close_fill(order: Order, fill: Fill) -> bool:
    """Record one execution-manager close. The ONLY writer for this path.

    A close is a targeted UPDATE of the existing open row through
    ``journal_sync.record_close`` -- ``entry``, ``ticket`` and ``open_time``
    are never rewritten by an exit fill. ``record_close`` is the sanctioned
    writer; re-implementing the UPDATE here is what produced the original
    ``INSERT OR REPLACE`` delete-and-reinsert.

    ``Fill`` carries no PnL and ``Order.metadata`` carries no entry price, so
    the realized PnL is computed from the row's own ``entry``/``side`` and this
    fill's price/quantity. ``outcome`` then comes from that PnL
    (win/loss/breakeven) -- the manager never labels a priced close
    ``unresolved``.

    Returns False and writes nothing when the close cannot be priced: a
    missing/non-finite/non-positive fill price, no open row, or no known
    entry. In those cases ``exit_price`` stays NULL and the row stays ``open``
    for MT5 sync, the only writer that can price an exit it observed. Writing
    a close_time with a NULL price would make every PnL reader treat it as an
    unpriced close and the journal migration would re-file it as
    ``unresolved``.
    """
    from quant_nanggroe.engine import journal_sync as js
    from quant_nanggroe.engine.symbol_meta import _base_symbol

    # Ticket numbers are only unique per account; an unscoped "newest open
    # row for this symbol" can close another account's position. 0 means the
    # identity is unknown, which keeps the legacy global lookup.
    account_login = int(getattr(order, "account_login", 0) or 0)

    try:
        exit_price = float(fill.price)
    except (TypeError, ValueError):
        exit_price = 0.0
    if not math.isfinite(exit_price) or exit_price <= 0.0:
        logger.warning(
            "Close fill for %s has no usable price (%r) -- leaving the open "
            "row unpriced for MT5 sync instead of claiming an outcome",
            order.symbol, getattr(fill, "price", None),
        )
        return False

    try:
        db = js._get_db()
        if not db.exists():
            logger.debug(
                "Close fill for %s: journal does not exist yet; MT5 sync owns it",
                order.symbol,
            )
            return False
        con = sqlite3.connect(str(db))
        con.row_factory = sqlite3.Row
        try:
            row = con.execute(
                """SELECT id, ticket, entry, side, quantity, strategy, account_login
                   FROM trades
                   WHERE symbol = ? AND (outcome IS NULL OR outcome = ?)
                     AND (? = 0 OR account_login = ?)
                   ORDER BY id DESC LIMIT 1""",
                (
                    _base_symbol(order.symbol),
                    js.OUTCOME_OPEN,
                    account_login,
                    account_login,
                ),
            ).fetchone()
        finally:
            con.close()

        if row is None:
            logger.warning(
                "Close fill for %s: no open journal row to close; leaving the "
                "insert to MT5 sync rather than fabricating an entry",
                order.symbol,
            )
            return False
        if row["entry"] is None or float(row["entry"]) <= 0.0:
            logger.warning(
                "Close fill for %s: open journal row %s has no entry price; "
                "PnL is unmeasurable, leaving it for MT5 sync",
                order.symbol, row["id"],
            )
            return False
        # The close UPDATE is scoped by (ticket, account_login). When the
        # order does not name an account, the open row's identity is the
        # only one that can match it.
        account_login = account_login or int(row["account_login"] or 0)
        side = str(row["side"] or "").lower()
        if side not in ("buy", "sell"):
            logger.warning(
                "Close fill for %s: open journal row %s has no side; "
                "cannot determine PnL direction",
                order.symbol, row["id"],
            )
            return False
        entry = float(row["entry"])
        quantity = float(getattr(fill, "quantity", 0.0) or 0.0)
        if quantity <= 0.0:
            quantity = float(row["quantity"] or 0.0)
        if quantity <= 0.0:
            logger.warning(
                "Close fill for %s: zero quantity on journal row %s; "
                "PnL is unmeasurable",
                order.symbol, row["id"],
            )
            return False

        # --- Broker-native realized PnL is authoritative (T19.4) ---
        #
        # The raw (exit-entry)*quantity formula ignores contract size,
        # commission and swap: on MT5 a 0.10-lot EURUSD move of 10 pips is
        # $100, not $1. Two sources, in strict priority:
        #
        #   1. A broker-observed realized profit stamped on the order by the
        #      deal-reconciliation path (metadata broker_realized_pnl) IS
        #      the journal PnL — never re-derived, never averaged.
        #   2. Otherwise estimate from the contract size captured at send
        #      time (order.metadata["contract_size"], manager.py:752). An
        #      estimate without a contract size is the legacy wrong-magnitude
        #      failure mode: refuse and leave the row open for MT5 sync.
        metadata = order.metadata if isinstance(order.metadata, dict) else {}
        broker_pnl_raw = metadata.get("broker_realized_pnl")
        broker_pnl = None
        if broker_pnl_raw is not None:
            try:
                broker_pnl = float(broker_pnl_raw)
            except (TypeError, ValueError):
                broker_pnl = None
            if broker_pnl is not None and not math.isfinite(broker_pnl):
                broker_pnl = None

        broker_deal_ticket = metadata.get("broker_deal_ticket")
        deal_note = (
            f"broker_deal={broker_deal_ticket}"
            if broker_deal_ticket else ""
        )

        # Commission is a per-close cost component recorded regardless of
        # PnL source. Fill carries only the close-side commission; entry
        # commission arrives via deal reconciliation.
        try:
            commission = float(getattr(fill, "commission", 0.0) or 0.0)
        except (TypeError, ValueError):
            commission = 0.0
        if not math.isfinite(commission):
            commission = 0.0

        if broker_pnl is not None:
            # Reconciliation cross-check: when the estimate is computable and
            # materially disagrees with the broker's number, the row has two
            # contradictory truths. Claim neither: file UNRESOLVED with NULL
            # pnl for deal-level reconciliation, and record both values.
            estimate_for_conflict = None
            contract_size_raw = metadata.get("contract_size")
            try:
                _cs = float(contract_size_raw)
            except (TypeError, ValueError):
                _cs = 0.0
            if math.isfinite(_cs) and _cs > 0.0:
                _delta = exit_price - entry if side == "buy" else entry - exit_price
                _gross = _delta * quantity * _cs
                _comm = float(getattr(fill, "commission", 0.0) or 0.0)
                estimate_for_conflict = _gross - (_comm if math.isfinite(_comm) else 0.0)

            scale = max(abs(broker_pnl), abs(estimate_for_conflict)) if estimate_for_conflict is not None else abs(broker_pnl)
            if estimate_for_conflict is not None and scale > 0 and abs(broker_pnl - estimate_for_conflict) > 0.05 * scale:
                logger.critical(
                    "Close fill for %s: broker PnL %.4f conflicts with "
                    "estimate %.4f on row %s — filing UNRESOLVED for deal "
                    "reconciliation, not synthesizing a winner",
                    order.symbol, broker_pnl, estimate_for_conflict, row["id"],
                )
                written = js.record_close(
                    ticket=int(row["ticket"]) if row["ticket"] else None,
                    symbol=order.symbol,
                    strategy=row["strategy"]
                    or js.strategy_for_magic(int(metadata.get("magic", 0) or 0)),
                    exit_price=exit_price,
                    pnl=None,
                    outcome=js.OUTCOME_UNRESOLVED,
                    quantity=quantity,
                    close_reason=(
                        f"pnl_conflict broker={broker_pnl} "
                        f"estimate={estimate_for_conflict}"
                        + (f" {deal_note}" if deal_note else "")
                    ),
                    commission=commission,
                    account_login=account_login,
                )
                return written

            pnl = broker_pnl
            close_reason = "broker_native_pnl"
            if deal_note:
                close_reason += f" {deal_note}"
            outcome = js._classify_outcome(pnl)
        else:
            # No broker-native PnL: file UNRESOLVED and let the deal sync
            # (sync_mt5_deals / async_sync_mt5_deals via history_deals_get)
            # supply the only authoritative realized PnL. The manager-side
            # (exit-entry)*quantity*contract_size estimate was removed: it is
            # a fabricated magnitude for any instrument whose commission,
            # swap, or contract spec differs from the assumed one, and a
            # wrong-looking-but-plausible number in the journal is worse
            # than an honest NULL the sync will overwrite.
            pnl = None
            close_reason = "awaiting_broker_deal" + (f" {deal_note}" if deal_note else "")
            outcome = js.OUTCOME_UNRESOLVED

        written = js.record_close(
            ticket=int(row["ticket"]) if row["ticket"] else None,
            symbol=order.symbol,
            strategy=row["strategy"]
            or js.strategy_for_magic(int(metadata.get("magic", 0) or 0)),
            exit_price=exit_price,
            pnl=pnl,
            outcome=outcome,
            quantity=quantity,
            close_reason=close_reason,
            commission=commission,
            account_login=account_login,
        )
        if not written:
            logger.warning(
                "Close fill for %s: record_close matched no journal row",
                order.symbol,
            )
        return written
    except Exception as exc:  # journaling must never break the live path
        logger.warning("Close fill journaling failed for %s: %s", order.symbol, exc)
        return False


@dataclass
class GuardResult:
    """Result from guard pipeline evaluation."""

    allowed: bool
    guard_name: str
    reason: str = ""


class ExecutionManager:
    """Execution Manager with Smart Order Routing.

    Manages order execution across multiple broker connections,
    enforcing guard pipelines and tracking fills.

    Usage:
        manager = ExecutionManager()
        manager.add_broker(mt5_broker)
        manager.add_guard(CooldownGuard(seconds=60))
        result = await manager.execute_order(order)
    """

    def __init__(self) -> None:
        self._brokers: Dict[str, Broker] = {}
        self._primary_broker: Optional[str] = None
        self._risk_manager: Optional["RiskManager"] = None
        self._order_manager = OrderManager()
        self._fill_tracker = FillTracker()
        self._guards: List = []
        self._cooldown_guard = CooldownGuard()
        self._max_position_guard = MaxPositionGuard()
        try:
            from quant_nanggroe.engine.risk.constants import SECTOR_MAP
            self._whitelist_guard = WhitelistGuard(allowed_symbols=list(SECTOR_MAP))
        except Exception:
            self._whitelist_guard = WhitelistGuard()
        self._governance_veto = GovernanceVetoGuard()
        try:
            self._kill_switch = KillSwitch()
        except Exception:
            self._kill_switch = None
        # Per-account state. Keyed by login string; only populated for orders
        # that name an account (or brokers that report one). The default
        # manager/switch stays the one used when identity is unknown — which
        # is GLOBAL and therefore never narrower than an account view.
        self._account_kill_switches: Dict[str, "KillSwitch"] = {}
        self._account_risk_managers: Dict[str, Any] = {}
        self._liquidity_guard = LiquidityFilterGuard()
        self._guards.append(self._liquidity_guard)
        self._audit_log: List[Dict[str, Any]] = []
        self._audit_log_path: Optional[str] = None
        self._setup_audit_log()

    def _setup_audit_log(self) -> None:
            """Initialize audit log path for persistence."""
            try:
                state_dir = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
                    "data",
                )
                os.makedirs(state_dir, exist_ok=True)
                self._audit_log_path = os.path.join(state_dir, "execution_audit.jsonl")
            except Exception:
                self._audit_log_path = None

    def _persist_audit_entry(self, entry: Dict[str, Any]) -> None:
        """Append a single audit entry to the JSONL log file."""
        if not self._audit_log_path:
            return
        try:
            entry_with_ts = {**entry, "timestamp": datetime.now(timezone.utc).isoformat()}
            with open(self._audit_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry_with_ts, default=str) + "\n")
        except Exception:
            pass

    def _record_audit(self, entry: Dict[str, Any]) -> None:
        """Record an audit entry to both in-memory log and persistent JSONL file."""
        self._audit_log.append(entry)
        self._persist_audit_entry(entry)

    def set_risk_manager(self, risk_manager: "RiskManager") -> None:
        """Attach a RiskManager; its constitutional limits are enforced on every order."""
        self._risk_manager = risk_manager

    def add_broker(self, broker: Broker, primary: bool = False) -> None:
        """Add a broker connection.

        Args:
            broker: Broker instance.
            primary: Whether this is the primary broker.
        """
        self._brokers[broker.name] = broker
        if primary or self._primary_broker is None:
            self._primary_broker = broker.name

    def remove_broker(self, name: str) -> None:
        """Remove a broker connection."""
        self._brokers.pop(name, None)
        if self._primary_broker == name:
            self._primary_broker = next(iter(self._brokers), None)

    def set_kill_switch(self, kill_switch: KillSwitch) -> None:
        """Attach a KillSwitch instance for early warning checks.

        Args:
            kill_switch: KillSwitch instance to query for warnings.
        """
        self._kill_switch = kill_switch

    def register_account_risk_manager(self, account_login: int, risk_manager: "RiskManager") -> None:
        """Attach the RiskManager that owns one broker account's equity state.

        Risk state is per-account (peak equity, drawdown, daily/weekly PnL),
        so an order tagged with a login must be checked against THAT account's
        manager. Internal callers that tolerate a fallback use
        ``_risk_manager_for``; the order path uses ``get_risk_manager_for`` and
        must refuse on ``None``, because the default book belongs to another
        account and gating against it measures the wrong equity.
        """
        login = int(account_login or 0)
        if login <= 0:
            raise ValueError("account_login must be a positive MT5 login")
        self._account_risk_managers[str(login)] = risk_manager

    def _risk_manager_for(self, account_login: int = 0) -> Optional["RiskManager"]:
        """Return the RiskManager for an account, or the default manager."""
        login = int(account_login or 0)
        if login > 0:
            scoped = self._account_risk_managers.get(str(login))
            if scoped is not None:
                return scoped
        return self._risk_manager

    def _kill_switch_for(self, account_login: int = 0) -> Optional["KillSwitch"]:
        """Return the kill switch scoped to `account_login`.

        The manager's own switch stays GLOBAL when no broker identity is known.
        For a named account a scoped switch is created and cached, so two
        accounts never share one mutable scope. Global halts still apply:
        every scoped switch reads the GLOBAL slice as well.
        """
        login = int(account_login or 0)
        default = self._kill_switch
        if login <= 0:
            return default
        key = str(login)
        cached = self._account_kill_switches.get(key)
        if cached is not None:
            return cached
        existing_account = getattr(default, "account", None) if default is not None else None
        if existing_account == key:
            self._account_kill_switches[key] = default
            return default
        if default is None:
            # No readable switch at all. Creating a fresh one could silently
            # "fix" a missing switch; keep the fail-closed None.
            return None
        try:
            scoped = KillSwitch(config=getattr(default, "_config", None), account=login)
            scoped.set_flatten_execution_manager_factory(lambda: self)
        except Exception as exc:  # noqa: BLE001 — an unreadable switch blocks
            logger.critical(
                "Kill switch for account %s could not be constructed (%s) — "
                "orders for that account will be blocked.", login, exc,
            )
            return None
        self._account_kill_switches[key] = scoped
        return scoped

    # â”€â”€ Public API for external consumers (builder, live_engine) â”€â”€

    def get_risk_manager(self) -> Optional["RiskManager"]:
        """Return the attached RiskManager, or None."""
        return self._risk_manager

    def get_risk_manager_for(self, account_login: int = 0) -> Optional["RiskManager"]:
        """Return the RiskManager registered for ``account_login``, or None.

        Unlike the internal ``_risk_manager_for``, a positive login with no
        registration does NOT fall back to the default book: that book belongs
        to another account, so gating this account against it would measure
        the wrong equity and drawdown. The caller must refuse instead.

        Login 0 (identity unknown) returns the default manager.
        """
        login = int(account_login or 0)
        if login <= 0:
            return self._risk_manager
        return self._account_risk_managers.get(str(login))

    def get_brokers(self) -> Dict[str, Broker]:
        """Return a shallow copy of the broker map (name â†’ Broker)."""
        return dict(self._brokers)

    def get_primary_broker_name(self) -> Optional[str]:
        """Return the name of the primary broker."""
        return self._primary_broker

    def get_broker(self, name: str) -> Optional[Broker]:
        """Return a broker by name, or None if not registered."""
        return self._brokers.get(name)

    def set_broker_handle(self, mt5_handle) -> None:
        """Attach a live MT5 handle to the RiskManager for realized PnL sync.

        Replaces the fragile em._risk_manager.set_broker_handle(mt5)
        private-attribute access pattern used by builder.py.
        """
        if self._risk_manager is not None:
            self._risk_manager.set_broker_handle(mt5_handle)
        else:
            logger.warning("set_broker_handle called but no RiskManager attached")

    def get_mt5_connector(self):
        """Return the raw MT5Broker connector if one is registered, else None.

        Used by live_engine.py for broker position sync on startup.
        """
        for b in self._brokers.values():
            if hasattr(b, "_mt5"):
                return b._mt5
        return None

    async def execute_order(
        self,
        order: Order,
        daily_pnl_pct: float = 0.0,
        weekly_pnl_pct: float = 0.0,
        max_drawdown_pct: float = 0.0,
        volatility_pct: float = 0.0,
    ) -> Optional[Fill]:
        """Execute an order through the guard pipeline and broker.

        Args:
            order: Order to execute.

        Returns:
            Fill if order was executed, None if rejected.
        """
        # All downstream consumers (guard, kill switch, RiskManager) take FRACTION
        # pnl (config thresholds: 0.015 == 1.5%). Convert once at this boundary so
        # every layer reads the same fraction convention â€” this closes the 100x silent
        # under-report that occurred when feeding snapshot fractions (returned by
        # current_risk_snapshot) into check_trade which expected percent.
        ks_daily = daily_pnl_pct / 100.0
        ks_weekly = weekly_pnl_pct / 100.0
        ks_drawdown = max_drawdown_pct / 100.0
        ks_volatility = volatility_pct / 100.0

        # Account identity is known up front when the order names it. When it
        # is not, the broker chosen in step 2 supplies it — so route FIRST:
        # every account-dependent metric below (F14 risk read, kill switch
        # gate, RiskManager verdict) must come from the RESOLVED account's
        # state, not the default manager's (T19.3).
        _account_login = int(getattr(order, "account_login", 0) or 0)

        # 2. Route to broker (hoisted from below the risk read)
        broker_name = self._route_order(order)
        broker = self._brokers.get(broker_name)

        if broker is None:
            logger.error("No broker available for order %s", order.id)
            return None

        if _account_login <= 0:
            try:
                _account_login = int(getattr(broker, "login", 0) or 0)
            except (TypeError, ValueError):
                _account_login = 0
            if _account_login > 0:
                order.account_login = _account_login

        risk_manager = self._risk_manager_for(_account_login)
        kill_switch = self._kill_switch_for(_account_login)

        # A named account must be gated by THAT account's RiskManager. The
        # default manager measures another book's equity, so falling back to
        # it would silently apply the wrong drawdown/loss limits. No scoped
        # manager is a refusal, not a delegation.
        if _account_login > 0:
            scoped = self._account_risk_managers.get(str(_account_login))
            if scoped is None:
                logger.critical(
                    "Order %s BLOCKED: account %s has no scoped RiskManager",
                    order.id, _account_login,
                )
                self._record_audit({
                    "action": "RISK_VETOED",
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "account_login": _account_login,
                    "reason": "NO_ACCOUNT_RISK_MANAGER",
                })
                return None
            risk_manager = scoped

        # F14: the daemon calls execute_order WITHOUT pnl args (all zeros),
        # which left the governance veto and EM-level kill-switch auto-activate
        # inert. Pull REAL fractions from the wired RiskManager state instead.
        # P2a-RISK-TRUTH: same hole for drawdown â€” daemon passes
        # max_drawdown_pct=0.0 so the 10% constitutional drawdown veto never
        # trips. Feed REAL drawdown from peak vs current equity (both synced
        # real in RiskManager._sync_realized_pnl) + push it into the live
        # DrawdownMonitor so is_breached reflects truth.
        if risk_manager is not None and hasattr(risk_manager, "state"):
            try:
                rm_state = risk_manager.state
                peak = float(getattr(rm_state, "peak_equity", 0.0) or 0.0)
                _cur_eq = float(getattr(rm_state, "current_equity", 0.0) or 0.0)
                # Non-finite readings (NaN, +/-inf) are NOT zero, and they are
                # not "unknown so assume healthy" either. `float('nan')` is
                # truthy so `or 0.0` never neutralises it, and every comparison
                # against NaN is False -- so a NaN equity silently skipped the
                # `> 0` branch below and left ks_drawdown at 0.0, authoring a
                # clean book on a figure that was never measured. Collapse
                # every non-finite value to NaN and let one isfinite() branch
                # cover all of them. Same idiom as risk/manager.py:708-724
                # and :1049-1059, which were hardened for exactly this reason.
                if not math.isfinite(peak) or not math.isfinite(_cur_eq):
                    logger.error(
                        "EM-level risk readings are non-finite (peak=%r equity=%r) "
                        "for %s â€” treating pnl/drawdown limits as breached rather "
                        "than assuming a clean book.",
                        peak, _cur_eq, order.symbol,
                    )
                    _unmeasurable = True
                else:
                    _unmeasurable = False
                if daily_pnl_pct == 0.0 and peak > 0 and not _unmeasurable:
                    ks_daily = min(0.0, float(getattr(rm_state, "daily_pnl", 0.0) or 0.0)) / peak
                if weekly_pnl_pct == 0.0 and peak > 0 and not _unmeasurable:
                    ks_weekly = min(0.0, float(getattr(rm_state, "weekly_pnl", 0.0) or 0.0)) / peak
                if max_drawdown_pct == 0.0 and _cur_eq > 0:
                    ks_drawdown = max(0.0, (peak - _cur_eq) / peak)
                    try:
                        risk_manager.drawdown_monitor.update(_cur_eq)
                    except Exception:
                        pass
                if _unmeasurable:
                    # Fail CLOSED. A value the system could not measure must
                    # never authorise an order. -inf compares as a total loss
                    # against both the daily and weekly limit checks, and
                    # +inf compares as breached against the drawdown check.
                    ks_daily = float("-inf")
                    ks_weekly = float("-inf")
                    ks_drawdown = float("inf")
            except Exception as risk_read_exc:
                # The old bare `except: pass` left every limit at its default
                # 0.0 on ANY error, which is indistinguishable from a clean
                # book. Fail closed and say so.
                logger.error(
                    "EM-level risk state unreadable (%s) for %s â€” failing closed "
                    "with breached limits rather than defaulting to a clean book.",
                    risk_read_exc, order.symbol,
                )
                ks_daily = float("-inf")
                ks_weekly = float("-inf")
                ks_drawdown = float("inf")

        # Market-order risk MUST be measured on the executable broker quote.
        # This block used to sit AFTER `_run_guards`, so a MARKET order arrived
        # at MaxPositionGuard with price=None, which it read as zero notional
        # (`order.price or 0.0`) and passed every notional/leverage check.
        # Resolve first; then no guard can measure a price that was never set.
        _reduce_claimed = bool((order.metadata or {}).get("reduce_only", False))
        _risk_reducing = False
        if _reduce_claimed:
            try:
                from quant_nanggroe.engine.execution.risk_reduction import (
                    verify_risk_reducing,
                )

                _positions = None
                for _reader_name in ("get_positions", "positions_get", "get_open_positions"):
                    _reader = getattr(broker, _reader_name, None)
                    if callable(_reader):
                        _positions = _reader()
                        if inspect.isawaitable(_positions):
                            _positions = await _positions
                        break
                if _positions is not None:
                    _risk_reducing = verify_risk_reducing(
                        getattr(order.side, "value", order.side),
                        order.quantity,
                        order.symbol,
                        _positions,
                    )
            except Exception:  # noqa: BLE001 - unreadable proof is opening risk
                _risk_reducing = False
        if _reduce_claimed and not _risk_reducing:
            logger.warning(
                "REDUCE_ONLY_UNPROVEN for order %s (%s %s): the broker book does "
                "not prove an opposite position; applying opening-risk gates.",
                getattr(order, "id", "?"),
                getattr(order, "side", "?"),
                getattr(order, "symbol", "?"),
            )
        # Publish the PROVEN value before the guard pipeline: MaxPositionGuard
        # reads metadata["reduce_only"], and an unproven caller claim must not
        # understate exposure. The original claim is kept in _reduce_claimed so
        # the later kill-switch proof can still attempt it.
        if _reduce_claimed:
            order.metadata["reduce_only"] = bool(_risk_reducing)
        if order.order_type == OrderType.MARKET:
            price_reader = getattr(broker, "get_current_price", None)
            if callable(price_reader):
                try:
                    live_price = float(price_reader(order.symbol, order.side.value.lower()))
                    if not math.isfinite(live_price) or live_price <= 0:
                        raise ValueError(f"invalid live quote: {live_price}")
                    order.price = live_price
                    order.metadata["risk_price_source"] = "broker_live_tick"
                except Exception as price_exc:
                    if not _risk_reducing:
                        logger.critical(
                            "Order %s BLOCKED: live quote unavailable for %s (%s)",
                            order.id, order.symbol, price_exc,
                        )
                        self._record_audit({
                            "action": "RISK_VETOED",
                            "order_id": order.id,
                            "symbol": order.symbol,
                            "reason": "LIVE_PRICE_UNAVAILABLE",
                        })
                        return None
                    logger.warning(
                        "Reduce-only order %s proceeding without a quote: %s",
                        order.id, price_exc,
                    )
            elif str(getattr(broker, "name", "")).lower().startswith("mt5"):
                if not _risk_reducing:
                    logger.critical(
                        "Order %s BLOCKED: MT5 broker adapter has no live quote method",
                        order.id,
                    )
                    return None

        # Fail closed on an unmeasurable exposure for any order that could ADD
        # risk. A reduce-only close adds none, and refusing it would trap the
        # operator inside an open position when the quote feed is down.
        if not _risk_reducing and (
            order.price is None
            or not math.isfinite(float(order.price))
            or float(order.price) <= 0
        ):
            logger.critical(
                "Order %s BLOCKED: no measurable price for %s",
                order.id, order.symbol,
            )
            self._record_audit({
                "action": "RISK_VETOED",
                "order_id": order.id,
                "symbol": order.symbol,
                "reason": "PRICE_UNMEASURED",
            })
            return None

        # 1. Run guard pipeline
        self._governance_veto.update_pnl(ks_daily, ks_weekly)
        self._governance_veto.update_drawdown(ks_drawdown)
        guard_result = self._run_guards(order, risk_manager=risk_manager)
        if not guard_result.allowed:
            logger.warning(
                "Order %s blocked by guard %s: %s",
                order.id, guard_result.guard_name, guard_result.reason,
            )
            self._record_audit({
                "action": "GUARD_BLOCKED",
                "order_id": order.id,
                "guard": guard_result.guard_name,
                "reason": guard_result.reason,
            })
            return None

        # (Routing + account resolution moved to the top of execute_order —
        # T19.3: account-dependent metrics must be computed from the resolved
        # account's state, not re-resolved after the guards already ran.)

        # Market-order price was resolved before the guard pipeline; it is
        # deliberately not re-resolved here, because a post-guard change in
        # the price would make the risk decision disagree with the submission.

        # 2.5 ONE-POSITION-PER-SYMBOL mandate (non-negotiable rule #5).
        # Query BROKER TRUTH (not local state) so restarts/reconciliations
        # cannot desync. Fail-closed: a failed position query blocks the trade.
        # R2 companion fix (2026-08-25): an OPPOSITE-side order CLOSES the open
        # position â€” blocking it left trailing-stop exits permanently blocked.
        # Rule now: block only SAME-SIDE additions (pyramiding) or unknown-side
        # positions unless the order is explicitly reduce_only.
        try:
            open_positions = await broker.get_positions()
            incoming_buy = order.side.value.lower() == "buy"
            reduce_only = _risk_reducing

            def _base_name(s: str) -> str:
                # F8: broker positions carry suffixed names (EURUSD.vx) while
                # orders may carry bare names (EURUSD) â€” compare base-only so
                # suffix variants cannot defeat the one-position mandate.
                return str(s).upper().split(".")[0]

            order_base = _base_name(order.symbol)
            conflicts = []
            for p in (open_positions or []):
                if _base_name(getattr(p, "symbol", "")) != order_base:
                    continue
                pos_side_raw = (
                    getattr(p, "side", "") or getattr(p, "direction", "") or ""
                )
                # Unwrap enums (e.g. OrderSide.BUY â†’ "buy"); MT5 type: 0=buy, 1=sell.
                pos_side_raw = getattr(pos_side_raw, "value", pos_side_raw)
                pos_side = str(pos_side_raw or "").lower()
                if pos_side not in ("buy", "sell"):
                    ptype = getattr(p, "type", None)
                    ptype = getattr(ptype, "value", ptype)
                    if ptype == 0 or str(ptype or "").lower() == "buy":
                        pos_side = "buy"
                    elif ptype == 1 or str(ptype or "").lower() == "sell":
                        pos_side = "sell"
                    else:
                        pos_side = ""
                if not pos_side:
                    # Quantity-sign guess REMOVED: MT5 volume is always >=0, so
                    # every short misread as buy (sell pyramids on shorts passed).
                    # Only unambiguous negative quantity counts as short;
                    # anything else unknown â†’ BLOCK below (fail-closed).
                    try:
                        qty = float(getattr(p, "quantity", 0.0) or 0.0)
                    except (TypeError, ValueError):
                        qty = 0.0
                    if qty < 0:
                        pos_side = "sell"
                    elif qty > 0:
                        pos_side = "buy"
                if reduce_only:
                    continue  # explicit exit intent â€” never blocked by this gate
                if pos_side == "":
                    conflicts.append(p)  # unknown direction â†’ fail-closed
                elif (pos_side == "buy") == incoming_buy:
                    conflicts.append(p)  # same-side pyramid â†’ forbidden
            if conflicts:
                logger.critical(
                    "Order %s BLOCKED: position already OPEN on %s "
                    "(%d conflicting, sides=%s) â€” one-position-per-symbol mandate",
                    order.id, order.symbol, len(conflicts),
                    [getattr(p, "side", getattr(p, "quantity", "?")) for p in conflicts],
                )
                self._record_audit({
                    "action": "DUPLICATE_POSITION_BLOCKED",
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "open_count": len(conflicts),
                })
                return None
            # Aggregate open-position cap, broker truth. Each symbol can pass
            # the per-symbol notional guard and still sum to an unacceptable
            # book; this bounds the COUNT. A close stays exempt so a cap can
            # never trap an open position.
            from quant_nanggroe.engine.risk import constants as _risk_constants

            _max_total = int(getattr(_risk_constants, "MAX_POSITIONS_TOTAL", 3))
            open_count = len(open_positions or [])
            if not reduce_only and open_count >= _max_total:
                logger.critical(
                    "Order %s BLOCKED: broker reports %d open positions "
                    "(cap=%d) — no new aggregate risk.",
                    order.id, open_count, _max_total,
                )
                self._record_audit({
                    "action": "RISK_VETOED",
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "reason": f"MAX_POSITIONS_TOTAL_REACHED ({open_count}/{_max_total})",
                })
                return None

            # Total book concentration — broker-truth market values, not a
            # local estimate. The count cap above bounds HOW MANY positions
            # exist; this bounds HOW MUCH of the account they occupy. It was
            # implemented on RiskManager but had zero callers, so an 80 %
            # concentrated book could pass every other gate.
            # A close/reduce stays exempt: a concentration cap must never
            # trap an operator inside the position it is warning about.
            if not reduce_only and risk_manager is not None:
                _portfolio_value = 0.0
                try:
                    _eq = float(getattr(getattr(risk_manager, "state", None), "current_equity", 0.0) or 0.0)
                    if math.isfinite(_eq) and _eq > 0:
                        _portfolio_value = _eq
                except Exception:
                    _portfolio_value = 0.0
                if _portfolio_value <= 0:
                    try:
                        _acct = await broker.get_account()
                        _bal = float(getattr(_acct, "balance", 0.0) or 0.0)
                        if math.isfinite(_bal) and _bal > 0:
                            _portfolio_value = _bal
                    except Exception:
                        _portfolio_value = 0.0
                _book = []
                _book_measurable = True
                for _p in (open_positions or []):
                    _mv = getattr(_p, "market_value", None)
                    if _mv is None:
                        try:
                            _q = float(getattr(_p, "quantity", 0.0) or 0.0)
                            _px = float(getattr(_p, "current_price", 0.0) or 0.0)
                            _mv = abs(_q * _px)
                        except (TypeError, ValueError):
                            _book_measurable = False
                            break
                    try:
                        _mv = float(_mv)
                    except (TypeError, ValueError):
                        _book_measurable = False
                        break
                    if not math.isfinite(_mv):
                        _book_measurable = False
                        break
                    _book.append({"market_value": _mv})
                if _portfolio_value <= 0 or not _book_measurable:
                    logger.critical(
                        "Order %s BLOCKED: total-book concentration is "
                        "unmeasurable (portfolio=%r, positions_ok=%s) — "
                        "unknown is not a clean book.",
                        order.id, _portfolio_value, _book_measurable,
                    )
                    self._record_audit({
                        "action": "RISK_VETOED",
                        "order_id": order.id,
                        "symbol": order.symbol,
                        "reason": "CONCENTRATION_UNMEASURABLE",
                    })
                    return None
                _conc = risk_manager.check_total_concentration(_book, _portfolio_value)
                if _conc.get("verdict") == "REJECTED":
                    logger.critical(
                        "Order %s BLOCKED: %s", order.id, _conc.get("reason"),
                    )
                    self._record_audit({
                        "action": "RISK_VETOED",
                        "order_id": order.id,
                        "symbol": order.symbol,
                        "reason": _conc.get("reason"),
                        "total_pct": _conc.get("total_pct"),
                    })
                    return None
        except Exception as pos_exc:
            logger.critical(
                "Order %s BLOCKED: position query failed (%s) â€” fail-closed",
                order.id, pos_exc,
            )
            self._record_audit({
                "action": "POSITION_QUERY_FAILED",
                "order_id": order.id,
                "symbol": order.symbol,
                "reason": str(pos_exc),
            })
            return None

        # 3. Kill switch â€” ENFORCED (not just a warning)
        #
        # A position-reducing order is exempt. The kill switch trips precisely
        # when the account is losing, and a stop or a flatten that is refused
        # at that moment turns a controlled loss into an uncontrolled one. The
        # switch governs opening new risk; it must never trap open positions.
        _order_meta = order.metadata if isinstance(order.metadata, dict) else {}
        _is_reduce_only = False
        # _reduce_claimed preserves the caller's original claim: the guard-stage
        # proof may already have written a proven False into metadata, and the
        # kill-switch exemption must still be re-verified against the book.
        if _reduce_claimed:
            try:
                _is_reduce_only = verify_risk_reducing(
                    getattr(order.side, "value", order.side),
                    order.quantity,
                    order.symbol,
                    open_positions,
                )
                if _is_reduce_only:
                    # The connector can only target a specific position when
                    # it knows the ticket. Selection happens after the
                    # reduction was proven; an ambiguous book leaves it out.
                    _ticket = reducing_position_ticket(
                        getattr(order.side, "value", order.side),
                        order.quantity,
                        order.symbol,
                        open_positions,
                    )
                    if _ticket is not None:
                        order.metadata["position_ticket"] = _ticket
            except Exception:  # noqa: BLE001 - unreadable proof is opening risk
                _is_reduce_only = False
        # Publish the PROVEN value. Guards and connectors downstream (e.g.
        # MaxPositionGuard) read metadata["reduce_only"], and a caller-asserted
        # True that failed verification must not keep understating exposure.
        order.metadata["reduce_only"] = _is_reduce_only
        if kill_switch is None and not _is_reduce_only:
            logger.critical(
                "Order %s BLOCKED: kill switch unavailable; opening exposure "
                "requires a readable kill switch.",
                order.id,
            )
            self._record_audit({
                "action": "KILL_SWITCH_UNAVAILABLE",
                "order_id": order.id,
                "symbol": order.symbol,
                "side": order.side.value,
                "reason": "missing kill switch vetoes new exposure",
            })
            return None

        if not _is_reduce_only:
            # Auto-activate if thresholds breached, then hard-block the order
            kill_switch.check_auto_activate(
                daily_pnl_pct=ks_daily,
                weekly_pnl_pct=ks_weekly,
                max_drawdown_pct=ks_drawdown,
                volatility_pct=ks_volatility,
            )
            if not kill_switch.can_trade():
                self._governance_veto.set_kill_switch_active(True)
                logger.critical(
                    "Order %s BLOCKED by kill switch (level=%s, status=%s): "
                    "daily=%.2f%% weekly=%.2f%% drawdown=%.2f%% volatility=%.2f%%",
                    order.id, kill_switch.current_level.value,
                    kill_switch.status()["status"],
                    daily_pnl_pct, weekly_pnl_pct,
                    max_drawdown_pct, volatility_pct,
                )
                self._record_audit({
                    "action": "KILL_SWITCH_BLOCKED",
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "side": order.side.value,
                    "level": kill_switch.current_level.value,
                    "account_login": _account_login,
                    "daily_pnl_pct": daily_pnl_pct,
                    "weekly_pnl_pct": weekly_pnl_pct,
                    "max_drawdown_pct": max_drawdown_pct,
                    "volatility_pct": volatility_pct,
                })
                return None
            # Below threshold: still surface early warning for observability
            warning = kill_switch.check_warning(
                daily_pnl_pct=ks_daily,
                weekly_pnl_pct=ks_weekly,
                max_drawdown_pct=ks_drawdown,
                volatility_pct=ks_volatility,
            )
            if warning:
                logger.warning(
                    "Kill switch early warning: daily=%.2f%% weekly=%.2f%% "
                    "drawdown=%.2f%% volatility=%.2f%%",
                    daily_pnl_pct, weekly_pnl_pct,
                    max_drawdown_pct, volatility_pct,
                )

        # 4. Constitutional RiskManager â€” ENFORCED (no override possible)
        #
        # A missing RiskManager must never read as "no limits". This block used
        # to be wrapped in `if self._risk_manager is not None:`, so a bare
        # ExecutionManager() â€” exactly what this class's own docstring
        # recommends at line 69 â€” traded with no daily loss, weekly loss,
        # drawdown or VaR gate at all while the comment above asserted the
        # opposite. A gate that vanishes when you look away is not a gate.
        if risk_manager is None:
            logger.critical(
                "Order %s BLOCKED: no RiskManager attached. The constitutional "
                "gate cannot be skipped. Build via engine.execution.builder "
                "(which attaches one) or call set_risk_manager().",
                order.id,
            )
            self._record_audit({
                "action": "RISK_VETOED",
                "order_id": order.id,
                "reason": "NO_RISK_MANAGER_ATTACHED",
            })
            return None
        if risk_manager is not None:
            account_balance = 0.0
            try:
                account = await broker.get_account()
                account_balance = float(getattr(account, "balance", 0.0) or 0.0)
            except Exception:
                account_balance = 0.0
            # perStrategy + perRegime overrides from order metadata (more configurable â€” A1)
            # Contract: writer sets "strategy"+"regime" (+ legacy "strategy_name");
            # metadata_overrides() falls back to "strategy_name" for old orders.
            # Use the broker's real contract size for notional and risk.
            # A universal 100,000-unit assumption is wrong for metals, indices,
            # and crypto contracts.
            try:
                contract_size_reader = getattr(broker, "get_contract_size", None)
                if callable(contract_size_reader):
                    contract_size = float(contract_size_reader(order.symbol))
                else:
                    contract_size = float(order.metadata.get("contract_size", 100_000.0))
                if not math.isfinite(contract_size) or contract_size <= 0:
                    raise ValueError(f"invalid contract size: {contract_size}")
                order.metadata["contract_size"] = contract_size
            except Exception as contract_exc:
                logger.critical(
                    "Order %s BLOCKED: contract size for %s is unavailable (%s)",
                    order.id, order.symbol, contract_exc,
                )
                self._record_audit({
                    "action": "RISK_VETOED",
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "reason": "CONTRACT_SIZE_UNAVAILABLE",
                })
                return None

            _overrides = metadata_overrides(getattr(order, "metadata", None))
            verdict = risk_manager.check_trade(
                    symbol=order.symbol,
                    direction=order.side.value,
                    lot_size=order.quantity,
                    entry=order.price or 0.0,
                    stop_loss=order.stop_loss or order.stop_price or 0.0,
                    account_balance=account_balance,
                    daily_pnl_pct=ks_daily,
                    weekly_pnl_pct=ks_weekly,
                    strategy=_overrides["strategy"],
                    regime=_overrides["regime"],
                    risk_reducing=_is_reduce_only,
                    contract_size=contract_size,
                )
            if verdict.get("verdict") == "VETOED":
                logger.critical(
                    "Order %s BLOCKED by RiskManager: %s â€” %s",
                    order.id, verdict.get("reason"), verdict.get("failed_checkpoints"),
                )
                self._record_audit({
                    "action": "RISK_VETOED",
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "side": order.side.value,
                    "reason": verdict.get("reason"),
                    "failed_checkpoints": verdict.get("failed_checkpoints"),
                })
                return None

            # Apply the risk engine's mandated stop-loss.
            #
            # check_trade() mandates MANDATORY_STOP_LOSS_PCT when the caller
            # supplied no stop, and used to say so in a warning reading
            # "enforced at 2.0%" while the order went out with stop_loss=None
            # â€” the broker received a naked position. The requirement was
            # computed, reported, and then dropped.
            #
            # This is the point where it becomes real: derive a stop price
            # from entry and side and write it onto the order so the adapter
            # carries it to the broker. Two refusals rather than a guess:
            #   - a close (reduce-only) has no stop to set;
            #   - an entry-gated order has no measured entry price, so a
            #     percentage of it would be a fabricated distance.
            _required_stop_pct = verdict.get("stop_loss_required_pct")
            if (
                _required_stop_pct
                and not _is_reduce_only
                and order.side in (OrderSide.BUY, OrderSide.SELL)
            ):
                _entry = order.price
                if _entry is None or float(_entry) <= 0:
                    logger.critical(
                        "Order %s VETOED â€” risk requires a %.2f%% stop but the "
                        "order carries no entry price, so the stop distance "
                        "cannot be measured",
                        order.id, _required_stop_pct,
                    )
                    self._record_audit({
                        "action": "RISK_VETOED",
                        "order_id": order.id,
                        "symbol": order.symbol,
                        "reason": "STOP_LOSS_UNPRICABLE",
                    })
                    return None

                _dist = float(_entry) * (float(_required_stop_pct) / 100.0)
                if order.side == OrderSide.BUY:
                    _stop_price = float(_entry) - _dist
                else:
                    _stop_price = float(_entry) + _dist

                if _stop_price <= 0:
                    logger.critical(
                        "Order %s VETOED â€” mandated %.2f%% stop on %s at entry "
                        "%.5f yields a non-positive price (%.5f)",
                        order.id, _required_stop_pct, order.symbol,
                        float(_entry), _stop_price,
                    )
                    self._record_audit({
                        "action": "RISK_VETOED",
                        "order_id": order.id,
                        "symbol": order.symbol,
                        "reason": "STOP_LOSS_NON_POSITIVE",
                    })
                    # REFUSE. This branch recorded the veto and then fell
                    # through: `order.stop_loss` was set to the non-positive
                    # price and the order was submitted anyway, so the audit
                    # log said RISK_VETOED for an order that in fact went to
                    # the broker. The sibling STOP_LOSS_UNPRICABLE refusal 20
                    # lines above ends with `return None`; this one did not.
                    return None
                order.stop_loss = _stop_price
                # stop_price is the broker-facing trigger; carry it too so a
                # STOP order and a consumer reading stop_price both see it.
                order.stop_price = _stop_price
                logger.info(
                    "Applied mandated %.2f%% stop-loss on %s: entry %.5f -> stop %.5f",
                    _required_stop_pct, order.symbol, float(_entry), _stop_price,
                )

        # 5. Submit order
        try:
            updated_order = await broker.submit_order(order)
            self._order_manager.track(updated_order)

            # 5.5 Fill-status gate: a REJECTED order must NEVER produce a Fill.
            # The old code built a phantom Fill (price 0.0) for rejected orders â€”
            # fake Telegram "TRADE EXECUTED", trailing stop anchored at 0,
            # polluted guard/cooldown state. Fail-closed on any non-FILLED status.
            if getattr(updated_order, "status", None) != OrderStatus.FILLED:
                logger.critical(
                    "Order %s NOT FILLED (status=%s, reason=%s) â€” no fill returned",
                    order.id,
                    getattr(updated_order.status, "value", updated_order.status),
                    updated_order.metadata.get("reason", "n/a"),
                )
                self._record_audit({
                    "action": "ORDER_NOT_FILLED",
                    "order_id": order.id,
                    "status": getattr(updated_order.status, "value", str(updated_order.status)),
                    "error_code": updated_order.metadata.get("error_code"),
                    "reason": updated_order.metadata.get("reason"),
                    "symbol": order.symbol,
                })
                return None

            self._record_audit({
                "action": "ORDER_SUBMITTED",
                "order_id": order.id,
                "broker": broker_name,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
            })


            # Use broker's actual fill price (from metadata), not the order's limit price
            fill_price = updated_order.metadata.get("fill_price") or updated_order.price or 0.0
            fill = Fill(
                id=str(uuid.uuid4()),
                order_id=order.id,
                symbol=order.symbol,
                side=order.side,
                quantity=order.quantity,
                price=fill_price,
                commission=updated_order.metadata.get("commission", 0.0),
                retcode=updated_order.metadata.get("retcode"),
            )
            # Stamp the broker ticket onto the signal context at send time.
            #
            # Attribution used to depend entirely on a later price match: the
            # signal was recorded with ticket=NULL and an hourly poll tried to
            # pair it to a deal by comparing entry prices. With the fixed
            # 0.001 band that matched 11 of 2,375 rows and 0 of 723 trades.
            # The join was doing work it could not do, and the ticket the
            # broker just handed us was the only exact link that existed.
            #
            # Best-effort by design: a failure here must not block a fill that
            # has already happened. The journal sync remains as the fallback
            # path, and a NULL ticket still means "not yet attributed" rather
            # than "attributed to nothing".
            try:
                _broker_ticket = updated_order.metadata.get("broker_order_id")
                if _broker_ticket:
                    from quant_nanggroe.engine.journal_sync import (
                        link_signal_to_ticket,
                    )
                    link_signal_to_ticket(
                        symbol=order.symbol,
                        entry_price=fill_price,
                        ticket=int(_broker_ticket),
                    )
            except Exception as stamp_exc:
                logger.warning(
                    "Could not stamp ticket %s onto signal context for %s: %s",
                    updated_order.metadata.get("broker_order_id"), order.symbol,
                    stamp_exc,
                )

            # Wire guards: record trade for cooldown, update position tracking
            self._cooldown_guard.record_trade(order.symbol)
            # RiskManager bookkeeping. Without this the daily-trade cap and
            # the aggregate position cap were fed by nothing on this path:
            # update_pnl only runs on realised P&L. The fill already happened,
            # so a failure here is logged, never raised back into the caller.
            try:
                risk_manager.record_fill(order.symbol, risk_reducing=_is_reduce_only)
            except Exception as fill_book_exc:
                logger.error(
                    "RiskManager.record_fill FAILED for %s (%s) — daily-trade "
                    "and aggregate-position counts are now STALE for this fill.",
                    order.symbol, fill_book_exc,
                )
            # Fill notional in account currency: price * quantity * contract
            # size, matching MaxPositionGuard.check. Omitting contract size
            # recorded one EURUSD lot as ~$1 of tracked exposure, so the guard
            # measured the book at a millionth of its real size. The manager
            # stamps contract_size into order.metadata before execution and
            # refuses the order if it cannot (manager.py contract-size gate).
            _fill_cs_raw = (order.metadata or {}).get("contract_size") if isinstance(order.metadata, dict) else None
            try:
                _fill_cs = float(_fill_cs_raw) if _fill_cs_raw is not None else 1.0
            except (TypeError, ValueError):
                _fill_cs = 1.0
            if not math.isfinite(_fill_cs) or _fill_cs <= 0:
                _fill_cs = 1.0
            fill_notional = fill.price * fill.quantity * _fill_cs
            # Accumulate, never assign: update_position() replaced the tracked
            # notional with this single fill's, so the guard measured the last
            # fill instead of the open position and let repeats through.
            self._max_position_guard.add_to_position(
                order.symbol, fill_notional, order.side
            )
            # Closing fills must clear stale exposure so the next entry is
            # not measured against a double-counted notional.
            try:
                _order_meta_for_close = order.metadata if isinstance(order.metadata, dict) else {}
                if _order_meta_for_close.get("reduce_only"):
                    self._max_position_guard.remove_position(order.symbol)
            except Exception:
                pass

            # Record fill in tracker for execution quality metrics
            self._fill_tracker.record(fill)
            # Slippage is measured against the price the order was intended to
            # trade at. `order.price or 0.0` used to coerce a missing price to
            # zero, which made the ratio 0.0 bps â€” an unevidenced "perfect
            # fill" that the get_fills tool then published as a measurement.
            #
            # `compute_execution_quality` returns None when there is no
            # intended price, and that None is stored as-is. The previous
            # `except Exception: pass` hid failures the same way: the field
            # kept its 0.0 default and nothing recorded that it was a default.
            try:
                quality = self._fill_tracker.compute_execution_quality(
                    fill, order.price or 0.0
                )
                fill.slippage = quality.slippage_bps
            except Exception as slip_exc:
                fill.slippage = None
                logger.warning(
                    "Slippage UNMEASURED for fill %s on %s (%s: %s) â€” recording "
                    "it as not-measured rather than 0 bps.",
                    fill.id, order.symbol,
                    type(slip_exc).__name__, slip_exc,
                )

            # Journal: exactly one write per fill, through the sanctioned
            # writers.
            #
            # A manager-initiated close closes the existing open row with a
            # targeted UPDATE (_journal_close_fill) and must NOT run
            # record_open: a close fill would otherwise create a second,
            # phantom 'open' row for a position it just closed.
            if _is_reduce_only:
                _journal_close_fill(order, fill)
            else:
                try:
                    from quant_nanggroe.engine.journal_sync import (
                        record_open,
                        strategy_for_magic,
                    )

                    _metadata = (
                        order.metadata if isinstance(order.metadata, dict) else {}
                    )
                    _updated_metadata = (
                        updated_order.metadata
                        if isinstance(updated_order.metadata, dict)
                        else {}
                    )
                    record_open(
                        symbol=order.symbol,
                        # The broker-visible magic stamp is the authority when
                        # it resolves; an explicit metadata name is the fallback
                        # for callers that never stamped one (e.g. the brokers
                        # API route, which sets strategy_name but no magic).
                        # Without the fallback those fills journalled as
                        # 'unknown' even though the caller named the strategy.
                        strategy=(
                            strategy_for_magic(
                                int(_metadata.get("magic", 0) or 0)
                            )
                            or str(
                                _metadata.get("strategy_name")
                                or _metadata.get("strategy")
                                or ""
                            ).strip()
                            or "unknown"
                        ),
                        side=order.side.value.lower()
                        if hasattr(order.side, "value")
                        else str(order.side).lower(),
                        entry=fill.price,
                        sl=getattr(order, "stop_loss", None),
                        tp=getattr(order, "take_profit", None),
                        confidence=float(
                            _metadata.get("confidence", 0.0) or 0.0
                        ),
                        ticket=int(
                            _updated_metadata.get("broker_order_id", 0) or 0
                        ),
                        magic=int(_metadata.get("magic", 0) or 0),
                        source="live",
                        quantity=order.quantity,
                        account_login=_account_login,
                    )
                except Exception as record_open_exc:
                    logger.debug("record_open skipped: %s", record_open_exc)

            return fill

        except Exception as exc:
            logger.error("Order execution failed: %s [%s]", exc, type(exc).__name__, exc_info=True)
            self._record_audit({
                "action": "EXECUTION_FAILED",
                "order_id": order.id,
                "error": str(exc),
                "error_type": type(exc).__name__,
            })
            return None

    async def execute_order_copytrade(
        self,
        order: Order,
        copytrade_id: Optional[str] = None,
    ) -> List[CopytradeFill]:
        """Broadcast a single order to ALL connected brokers (copytrade mode).

        Each broker resolves the symbol suffix independently via its own
        resolve_symbol(), so XAUUSD may become XAUUSDc on broker A,
        XAUUSDm on broker B, XAUUSDvxc on broker C â€” automatically.

        Fail-closed:
          - Brokers that are not connected are SKIPPED (not attempted).
          - A broker that rejects or errors does NOT block the others.
          - Guard pipeline + kill switch + RiskManager run ONCE on a clone
            of the original order before any broker leg is submitted. If
            the constitutional gate refuses, NO broker is touched.
          - Each leg's fill is captured independently into the returned list.

        Returns:
          List of CopytradeFill â€” one per attempted broker. Brokers that
          were skipped (disconnected) appear with status "SKIPPED".
        """
        import dataclasses as _dc

        _order_meta = order.metadata if isinstance(order.metadata, dict) else {}
        _requested_reduce_only = bool(_order_meta.get("reduce_only"))
        # A copytrade broadcast has no single broker book to prove against.
        # Treat every request as opening risk; a genuine close is still
        # allowed by the normal gates, but it may not claim an exemption.
        _is_reduce_only = False
        if _requested_reduce_only:
            logger.warning(
                "REDUCE_ONLY_UNPROVEN for copytrade order %s: no single broker "
                "book can prove an opposite position; applying opening-risk gates.",
                getattr(order, "id", "?"),
            )
        _overrides = metadata_overrides(getattr(order, "metadata", None))
        # Publish the proven value (False here): guards such as
        # MaxPositionGuard read metadata["reduce_only"] and a caller-asserted
        # True must not lower measured exposure on a broadcast with no book.
        _order_meta["reduce_only"] = _is_reduce_only

        # --- 1. Guard pipeline ONCE (order-level, account-independent) ---
        guard_result = self._run_guards(order)
        if not guard_result.allowed:
            self._record_audit({
                "action": "COPYTRADE_BLOCKED",
                "order_id": order.id,
                "guard": guard_result.guard_name,
                "reason": guard_result.reason,
                "copytrade_id": copytrade_id,
            })
            logger.warning(
                "Copytrade broadcast %s blocked by guard %s: %s",
                copytrade_id or order.id, guard_result.guard_name, guard_result.reason,
            )
            return []

        # --- 2. Per-leg gating: each account is judged by ITS OWN state ---
        # The legacy code gated the whole broadcast once with the DEFAULT
        # RiskManager/KillSwitch and zeroed inputs (check_trade saw
        # account_balance=0.0 — which a real RiskManager vetoes — so the
        # broadcast was dead fail-closed, or, once zero-inputs were "fixed",
        # every leg was accepted without per-account vetting). Kill-switch
        # and RiskManager gates now run per broker leg with the leg's real
        # account identity and balance. A veto rejects THAT leg and
        # continues; it does not kill the sibling accounts (T19.3/T20.2).
        fills: List[CopytradeFill] = []
        for broker_name, broker in self._brokers.items():
            if not broker.is_connected:
                # Fail-closed: disconnected brokers are SKIPPED, not attempted.
                fills.append(CopytradeFill(
                    broker_name=broker_name,
                    order_id="",
                    symbol_resolved="",
                    broker_order_id="",
                    fill_price=0.0,
                    quantity=0.0,
                    status="SKIPPED",
                    reason="broker not connected",
                ))
                self._record_audit({
                    "action": "COPYTRADE_SKIPPED",
                    "order_id": order.id,
                    "broker": broker_name,
                    "copytrade_id": copytrade_id,
                })
                continue

            # Resolve the leg's account identity, then its scoped managers.
            try:
                leg_login = int(getattr(broker, "login", 0) or 0)
            except (TypeError, ValueError):
                leg_login = 0
            risk_manager = self._risk_manager_for(leg_login)
            kill_switch = self._kill_switch_for(leg_login)

            # Kill switch — fail-closed for opening exposure.
            if kill_switch is None and not _is_reduce_only:
                fills.append(CopytradeFill(
                    broker_name=broker_name,
                    order_id="",
                    symbol_resolved="",
                    broker_order_id="",
                    fill_price=0.0,
                    quantity=0.0,
                    status="REJECTED",
                    reason="KILL_SWITCH_UNAVAILABLE",
                ))
                self._record_audit({
                    "action": "COPYTRADE_LEG_VETOED",
                    "order_id": order.id,
                    "broker": broker_name,
                    "account_login": leg_login,
                    "reason": "KILL_SWITCH_UNAVAILABLE",
                    "copytrade_id": copytrade_id,
                })
                logger.critical(
                    "Copytrade leg %s (account %s) BLOCKED: kill switch unavailable",
                    copytrade_id or order.id, leg_login,
                )
                continue

            if not _is_reduce_only and kill_switch is not None:
                # Feed the leg's REAL risk-state fractions when available.
                leg_daily = leg_weekly = leg_drawdown = 0.0
                if risk_manager is not None and hasattr(risk_manager, "state"):
                    try:
                        _st = risk_manager.state
                        _peak = float(getattr(_st, "peak_equity", 0.0) or 0.0)
                        if _peak > 0:
                            leg_daily = min(0.0, float(getattr(_st, "daily_pnl", 0.0) or 0.0)) / _peak
                            leg_weekly = min(0.0, float(getattr(_st, "weekly_pnl", 0.0) or 0.0)) / _peak
                            _eq = float(getattr(_st, "current_equity", 0.0) or 0.0)
                            if _eq > 0:
                                leg_drawdown = max(0.0, (_peak - _eq) / _peak)
                    except Exception:
                        # Unreadable leg state fails closed, as in execute_order.
                        leg_daily = float("-inf")
                        leg_weekly = float("-inf")
                        leg_drawdown = float("inf")
                kill_switch.check_auto_activate(
                    daily_pnl_pct=leg_daily,
                    weekly_pnl_pct=leg_weekly,
                    max_drawdown_pct=leg_drawdown,
                    volatility_pct=0.0,
                )
                if not kill_switch.can_trade():
                    fills.append(CopytradeFill(
                        broker_name=broker_name,
                        order_id="",
                        symbol_resolved="",
                        broker_order_id="",
                        fill_price=0.0,
                        quantity=0.0,
                        status="REJECTED",
                        reason="KILL_SWITCH_ACTIVE",
                    ))
                    self._record_audit({
                        "action": "COPYTRADE_LEG_VETOED",
                        "order_id": order.id,
                        "broker": broker_name,
                        "account_login": leg_login,
                        "reason": "KILL_SWITCH_ACTIVE",
                        "kill_switch_level": kill_switch.current_level.value,
                        "copytrade_id": copytrade_id,
                    })
                    logger.critical(
                        "Copytrade leg %s (account %s) BLOCKED by active kill switch",
                        copytrade_id or order.id, leg_login,
                    )
                    continue

            # RiskManager constitutional check — per leg, with REAL balance.
            if risk_manager is None:
                fills.append(CopytradeFill(
                    broker_name=broker_name,
                    order_id="",
                    symbol_resolved="",
                    broker_order_id="",
                    fill_price=0.0,
                    quantity=0.0,
                    status="REJECTED",
                    reason="NO_RISK_MANAGER_ATTACHED",
                ))
                self._record_audit({
                    "action": "COPYTRADE_LEG_VETOED",
                    "order_id": order.id,
                    "broker": broker_name,
                    "account_login": leg_login,
                    "reason": "NO_RISK_MANAGER_ATTACHED",
                    "copytrade_id": copytrade_id,
                })
                logger.critical(
                    "Copytrade leg %s (account %s) BLOCKED: no RiskManager",
                    copytrade_id or order.id, leg_login,
                )
                continue

            account_balance = 0.0
            try:
                account = await broker.get_account()
                account_balance = float(getattr(account, "balance", 0.0) or 0.0)
            except Exception:
                account_balance = 0.0

            verdict = risk_manager.check_trade(
                    symbol=order.symbol,
                    direction=order.side.value,
                    lot_size=order.quantity,
                    entry=order.price or 0.0,
                    stop_loss=order.stop_loss or order.stop_price or 0.0,
                    account_balance=account_balance,
                    daily_pnl_pct=0.0,
                    weekly_pnl_pct=0.0,
                    strategy=_overrides["strategy"],
                    regime=_overrides["regime"],
                    risk_reducing=_is_reduce_only,
                )
            if verdict.get("verdict") == "VETOED":
                fills.append(CopytradeFill(
                    broker_name=broker_name,
                    order_id="",
                    symbol_resolved="",
                    broker_order_id="",
                    fill_price=0.0,
                    quantity=0.0,
                    status="REJECTED",
                    reason=verdict.get("reason") or "RISK_VETOED",
                ))
                self._record_audit({
                    "action": "COPYTRADE_LEG_VETOED",
                    "order_id": order.id,
                    "broker": broker_name,
                    "account_login": leg_login,
                    "reason": verdict.get("reason"),
                    "failed_checkpoints": verdict.get("failed_checkpoints"),
                    "copytrade_id": copytrade_id,
                })
                logger.critical(
                    "Copytrade leg %s (account %s) BLOCKED by RiskManager: %s",
                    copytrade_id or order.id, leg_login, verdict.get("reason"),
                )
                continue

            # Clone the order so each broker leg is independent — a mutation
            # on one clone (e.g. SL mandated by risk manager) never leaks to
            # the other legs.
            clone = _dc.replace(order)
            clone.id = str(uuid.uuid4())
            clone.copytrade_id = copytrade_id

            # Risk-mandated stop propagation (T20.2): the leg's verdict may
            # carry stop_loss_required_pct (RiskGate sets it when the order
            # carries no stop). execute_order refuses rather than guessing
            # when the distance cannot be measured; the copytrade path used
            # to drop the mandate entirely, so clones traded stop-less while
            # the audit said risk was enforced. Same two refusals here —
            # per-LEG, so a bad input vetoes that leg, not the broadcast.
            _leg_required_stop_pct = verdict.get("stop_loss_required_pct")
            # Copytrade has no single broker book, so a caller-claimed
            # ``reduce_only`` is never proof (see _is_reduce_only above) and
            # must not exempt a leg from the risk-mandated stop. R-01.
            if (
                _leg_required_stop_pct
                and clone.side in (OrderSide.BUY, OrderSide.SELL)
            ):
                _leg_entry = clone.price
                if _leg_entry is None or float(_leg_entry) <= 0:
                    fills.append(CopytradeFill(
                        broker_name=broker_name,
                        order_id="",
                        symbol_resolved="",
                        broker_order_id="",
                        fill_price=0.0,
                        quantity=0.0,
                        status="REJECTED",
                        reason="STOP_LOSS_UNPRICABLE",
                    ))
                    self._record_audit({
                        "action": "COPYTRADE_LEG_VETOED",
                        "order_id": order.id,
                        "broker": broker_name,
                        "account_login": leg_login,
                        "reason": "STOP_LOSS_UNPRICABLE",
                        "copytrade_id": copytrade_id,
                    })
                    logger.critical(
                        "Copytrade leg %s (account %s) BLOCKED: risk mandates "
                        "a %.2f%% stop but the order carries no entry price",
                        copytrade_id or order.id, leg_login,
                        _leg_required_stop_pct,
                    )
                    continue

                _leg_dist = float(_leg_entry) * (float(_leg_required_stop_pct) / 100.0)
                _leg_stop = (
                    float(_leg_entry) - _leg_dist
                    if clone.side == OrderSide.BUY
                    else float(_leg_entry) + _leg_dist
                )
                if _leg_stop <= 0:
                    fills.append(CopytradeFill(
                        broker_name=broker_name,
                        order_id="",
                        symbol_resolved="",
                        broker_order_id="",
                        fill_price=0.0,
                        quantity=0.0,
                        status="REJECTED",
                        reason="STOP_LOSS_NON_POSITIVE",
                    ))
                    self._record_audit({
                        "action": "COPYTRADE_LEG_VETOED",
                        "order_id": order.id,
                        "broker": broker_name,
                        "account_login": leg_login,
                        "reason": "STOP_LOSS_NON_POSITIVE",
                        "copytrade_id": copytrade_id,
                    })
                    logger.critical(
                        "Copytrade leg %s (account %s) BLOCKED: mandated %.2f%% "
                        "stop on %s at entry %.5f yields non-positive price %.5f",
                        copytrade_id or order.id, leg_login,
                        _leg_required_stop_pct, clone.symbol,
                        float(_leg_entry), _leg_stop,
                    )
                    continue
                clone.stop_loss = _leg_stop
                clone.stop_price = _leg_stop
                logger.info(
                    "Copytrade leg %s (account %s): applied mandated %.2f%% "
                    "stop on %s: entry %.5f -> stop %.5f",
                    copytrade_id or order.id, leg_login,
                    _leg_required_stop_pct, clone.symbol,
                    float(_leg_entry), _leg_stop,
                )

            try:
                updated_order = await broker.submit_order(clone)
                self._order_manager.track(updated_order)

                # Resolve the broker-native symbol from the broker itself if
                # it exposes resolve_symbol; otherwise use the order's symbol.
                resolved_symbol = getattr(broker, "resolve_symbol", None)
                if resolved_symbol:
                    try:
                        broker_native = resolved_symbol(order.symbol)
                    except Exception:
                        broker_native = clone.symbol
                else:
                    broker_native = clone.symbol

                fill_price = updated_order.metadata.get("fill_price") or updated_order.price or 0.0
                broker_order_id = updated_order.metadata.get("broker_order_id", "") or updated_order.id

                if getattr(updated_order, "status", None) == OrderStatus.FILLED:
                    fill = CopytradeFill(
                        broker_name=broker_name,
                        order_id=clone.id,
                        symbol_resolved=broker_native,
                        broker_order_id=broker_order_id,
                        fill_price=fill_price,
                        quantity=clone.quantity,
                        status="FILLED",
                    )
                    self._record_audit({
                        "action": "COPYTRADE_FILLED",
                        "order_id": order.id,
                        "broker": broker_name,
                        "broker_order_id": broker_order_id,
                        "symbol": broker_native,
                        "copytrade_id": copytrade_id,
                    })
                else:
                    error_code = updated_order.metadata.get("error_code")
                    reason = updated_order.metadata.get("reason", "")
                    fill = CopytradeFill(
                        broker_name=broker_name,
                        order_id=clone.id,
                        symbol_resolved=broker_native,
                        broker_order_id=broker_order_id,
                        fill_price=fill_price,
                        quantity=clone.quantity,
                        status="REJECTED",
                        error_code=error_code,
                        reason=reason,
                    )
                    self._record_audit({
                        "action": "COPYTRADE_REJECTED",
                        "order_id": order.id,
                        "broker": broker_name,
                        "broker_order_id": broker_order_id,
                        "error_code": error_code,
                        "reason": reason,
                        "copytrade_id": copytrade_id,
                    })

            except TradingPermissionDenied as exc:
                # A constitutional denial is NOT a broker failure. Capture as
                # REJECTED so other brokers can still receive their leg.
                fill = CopytradeFill(
                    broker_name=broker_name,
                    order_id=clone.id,
                    symbol_resolved=clone.symbol,
                    broker_order_id="",
                    fill_price=0.0,
                    quantity=clone.quantity,
                    status="REJECTED",
                    error_code="TradingPermissionDenied",
                    reason=str(exc),
                )
                self._record_audit({
                    "action": "COPYTRADE_DENIED",
                    "order_id": order.id,
                    "broker": broker_name,
                    "error_type": "TradingPermissionDenied",
                    "reason": str(exc),
                    "copytrade_id": copytrade_id,
                })

            except Exception as exc:
                # Any other exception: capture as FAILED, continue with other brokers.
                fill = CopytradeFill(
                    broker_name=broker_name,
                    order_id=clone.id,
                    symbol_resolved=clone.symbol,
                    broker_order_id="",
                    fill_price=0.0,
                    quantity=clone.quantity,
                    status="FAILED",
                    error_code=type(exc).__name__,
                    reason=str(exc),
                )
                self._record_audit({
                    "action": "COPYTRADE_FAILED",
                    "order_id": order.id,
                    "broker": broker_name,
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                    "copytrade_id": copytrade_id,
                })

            fills.append(fill)

        return fills

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel a pending order.

        Args:
            order_id: Order ID to cancel.

        Returns:
            True if cancelled successfully.
        """
        order = self._order_manager.get(order_id)
        if order is None:
            return False

        # Try to cancel via the broker that handled the order
        try:
            broker_name = self._route_order(order)
        except RuntimeError:
            broker_name = None  # no live broker â€” fall through to try-all â†’ False
        broker = self._brokers.get(broker_name)
        if broker:
            try:
                return await broker.cancel_order(order_id)
            except Exception:
                pass

        # Fallback: try all other brokers
        for name, b in self._brokers.items():
            if name == broker_name:
                continue
            try:
                return await b.cancel_order(order_id)
            except Exception:
                continue

        return False

    def _as_guard_result(self, raw, name: str) -> GuardResult:
        """Normalize a guard's return value (GuardCheckResult / dict / GuardResult) to GuardResult."""
        if isinstance(raw, GuardResult):
            return raw
        # GuardCheckResult (cooldown guard) â€” has .allowed / .reason attributes
        if hasattr(raw, "allowed") and not isinstance(raw, dict):
            return GuardResult(bool(getattr(raw, "allowed", False)), name, getattr(raw, "reason", ""))
        if isinstance(raw, dict):
            return GuardResult(
                bool(raw.get("allowed", False)),
                name,
                raw.get("reason", ""),
            )
        # Unknown shape â†’ fail closed
        return GuardResult(False, name, "invalid guard response")

    def _run_guards(
        self, order: Order, risk_manager: Optional["RiskManager"] = None
    ) -> GuardResult:
        """Run all guard checks on an order.

        Args:
            order: Order to check.
            risk_manager: The account-scoped RiskManager the order path already
                resolved. ``None`` means the caller has no single account (the
                copytrade broadcast) and the process-default book is the only
                one available. Equity for the concentration guard MUST come
                from this manager: reading the default book judged a $10,000
                account against another account's (or a 1,000,000 sentinel)
                equity, so the per-symbol cap allowed 10x the intended size.

        Returns:
            GuardResult with allow/deny decision.
        """
        _equity_manager = risk_manager if risk_manager is not None else self._risk_manager
        # Cooldown guard
        result = self._as_guard_result(self._cooldown_guard.check(order), "cooldown")
        if not result.allowed:
            return GuardResult(False, "cooldown", result.reason)

        # Max position guard â€” update portfolio value from RiskManager before check.
        # Reading equity can raise (a live risk-state object is not a plain
        # record), and this method had no try around it: the exception escaped
        # `execute_order` entirely, turning a risk-state hiccup into an
        # unhandled mid-order error rather than a clean refusal. Fail closed on
        # the guard instead, which is what "no portfolio value" must mean.
        if _equity_manager is not None:
            try:
                equity = float(getattr(_equity_manager.state, "current_equity", 0.0) or 0.0)
            except Exception as eq_exc:
                logger.error(
                    "Max-position guard equity unreadable (%s) â€” leaving the "
                    "guard on its last known portfolio value rather than "
                    "propagating a mid-order exception", eq_exc,
                )
                equity = 0.0
            if equity > 0 and math.isfinite(equity):
                self._max_position_guard.update_portfolio_value(equity)
        result = self._as_guard_result(self._max_position_guard.check(order), "max_position")
        if not result.allowed:
            return GuardResult(False, "max_position", result.reason)

        # Whitelist guard
        result = self._as_guard_result(self._whitelist_guard.check(order), "whitelist")
        if not result.allowed:
            return GuardResult(False, "whitelist", result.reason)

        # Governance veto â€” fail-closed constitutional check
        gov_result = self._as_guard_result(
            self._governance_veto.check(order), "governance_veto"
        )
        if not gov_result.allowed:
            return GuardResult(False, "governance_veto", gov_result.reason)

        # Custom guards â€” normalize every return shape (dict / GuardCheckResult
        # / GuardResult) through the same normalizer as the built-in guards;
        # unknown shapes fail closed inside _as_guard_result.
        for guard in self._guards:
            result = self._as_guard_result(guard.check(order), guard.name)
            if not result.allowed:
                return GuardResult(False, guard.name, result.reason)

        return GuardResult(True, "all_guards", "All guards passed")

    def _route_order(self, order: Order) -> str:
        """Smart order routing.

        Selects the best broker for each order based on:
        - Symbol availability
        - Broker health (connected status)
        - Fallback chain if primary is unhealthy

        Args:
            order: Order to route.

        Returns:
            Broker name to use.
        """
        # An order that names its account is routed ONLY to that account's
        # broker. Falling back to another login would place the trade on the
        # wrong book — a wrong-account fill is worse than a rejected order.
        requested_login = int(getattr(order, "account_login", 0) or 0)
        if requested_login > 0:
            for name, candidate in self._brokers.items():
                candidate_login = getattr(candidate, "login", 0)
                try:
                    candidate_login = int(candidate_login or 0)
                except (TypeError, ValueError):
                    candidate_login = 0
                if candidate_login == requested_login and candidate.is_connected:
                    return name
            raise RuntimeError(
                f"No connected broker for account {requested_login} "
                f"(order {order.id}, {order.symbol}); refusing to route elsewhere."
            )

        # Symbol-specific routing hints
        crypto_symbols = {"BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "ADA-USD"}
        forex_symbols = {"EURUSD", "GBPUSD", "USDJPY", "USDCAD", "AUDUSD"}

        def _broker_healthy(name: str) -> bool:
            b = self._brokers.get(name)
            if b is None:
                return False
            return bool(b.is_connected)

        # REAL-ONLY routing: live selection only, no simulation.
        if self._primary_broker and self._primary_broker in self._brokers:
            if _broker_healthy(self._primary_broker):
                return self._primary_broker
            else:
                logger.warning("Primary broker %s unhealthy, falling back", self._primary_broker)

        # Symbol-aware fallback: try brokers that likely support the symbol
        if order.symbol in crypto_symbols:
            preferred_order = ["binance"]
        elif order.symbol in forex_symbols:
            # Match mt5 or mt5-{login} (multi-terminal copytrade naming)
            preferred_order = [n for n in self._brokers if n.startswith("mt5")]
        else:
            preferred_order = []

        for name in preferred_order:
            if name in self._brokers and _broker_healthy(name):
                return name

        # Last resort: any healthy broker
        for name, broker in self._brokers.items():
            if broker.is_connected:
                return name

        raise RuntimeError(
            f"No broker available for order {order.id} ({order.symbol}) "
            "â€” add a live broker. Paper fallback removed (REAL-ONLY)."
        )

    def get_audit_log(self) -> List[Dict[str, Any]]:
        """Get the execution audit log."""
        return list(self._audit_log)

    @property
    def order_manager(self) -> OrderManager:
        """Get the order manager."""
        return self._order_manager

    @property
    def fill_tracker(self) -> FillTracker:
        """Get the fill tracker."""
        return self._fill_tracker
