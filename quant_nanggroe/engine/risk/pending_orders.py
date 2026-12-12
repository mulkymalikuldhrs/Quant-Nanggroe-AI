"""Cancel pending (unfilled) orders at the session boundary.

## Why this exists

The kill switch closes POSITIONS. It never touched PENDING orders — no
`orders_get`, no `TRADE_ACTION_REMOVE`, anywhere on the flatten path. That is a
real gap, not a theoretical one, because `connectors/mt5_broker.py` accepts
`OrderType.LIMIT` and `STOP` and maps them to `mt5.ORDER_TYPE_BUY_LIMIT`,
`..._STOP`, `..._SELL_LIMIT`, `..._SELL_STOP`.

A pending order left resting across the daily close is not a position, so:

* it is invisible to every position-based risk check, and to the equity curve;
* on a prop firm it can be counted against the overnight-exposure rule, or
  simply fill at the next open at a price nobody chose in that context;
* it can fill while the session gate is refusing new exposure, because the
  gate governs `place_order` and a fill is not a `place_order`.

So the book that looks flat is not flat. A strategy that believes it holds
nothing while a stop-order sits one tick away is running on a position it
cannot see.

## Fail-closed, in the direction that matters

`None` means "could not enumerate pending orders" — NOT "there were none". An
unreachable broker and an empty order book are different facts, and this module
never collapses them. The caller is given the distinction so it can log
"cancel NOT attempted, broker unreadable" rather than "nothing to cancel".

A cancel that fails is reported as a failure with the broker's own retcode. A
partial cancel is a partial cancel — reporting it as a success would leave a
resting order while the log claims the book is clean.

## Advisory by default

`plan_pending_cancels()` never executes. Cancelling is an action on the live
book; deciding is not. The caller runs the plan and acts, exactly as with
`exit_manager`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from quant_nanggroe.engine.execution.order_gateway import send_order_request
from quant_nanggroe.utils.market_calendar import SessionVerdict, session_verdict

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PendingOrder:
    """One resting order, as the broker describes it."""

    ticket: Any
    symbol: str
    order_type: str
    volume: float
    price: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticket": self.ticket,
            "symbol": self.symbol,
            "order_type": self.order_type,
            "volume": self.volume,
            "price": self.price,
        }


@dataclass(frozen=True)
class CancelPlan:
    """What should be cancelled, and whether the broker could even be asked."""

    #: False means "could not enumerate" — which is NOT "none pending".
    enumerable: bool
    reason: str
    session_state: str
    orders: list[PendingOrder]
    session: Optional[SessionVerdict] = None

    @property
    def should_cancel(self) -> bool:
        """True only when the session is over AND the book is readable.

        Both conditions. Cancelling when the broker is unreadable would be
        guessing; not cancelling when the session is still open would strand a
        resting order for no reason.
        """
        return self.enumerable and self.session is not None and not self.session.may_open

    def to_dict(self) -> dict[str, Any]:
        return {
            "enumerable": self.enumerable,
            "reason": self.reason,
            "session_state": self.session_state,
            "should_cancel": self.should_cancel,
            "count": len(self.orders),
            "orders": [o.to_dict() for o in self.orders],
            "session": self.session.to_dict() if self.session else None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


def enumerate_pending(mt5: Any) -> Optional[list[PendingOrder]]:
    """Read resting orders from the broker, or None when that is impossible.

    None is the important value here. It means "I could not ask", and callers
    must not read it as an empty book.
    """
    if mt5 is None or not hasattr(mt5, "orders_get"):
        return None
    try:
        raw = mt5.orders_get()
    except Exception as exc:  # noqa: BLE001 — a failed read is not an empty book
        logger.warning("pending order enumeration failed: %s", exc)
        return None
    if raw is None:
        # MT5 returns None when the call itself failed; [] is a genuinely
        # empty book. Collapsing them here is the exact defect this module
        # exists to avoid, so they stay apart all the way up.
        return None

    out: list[PendingOrder] = []
    for order in raw or []:
        try:
            out.append(PendingOrder(
                ticket=getattr(order, "ticket", None),
                symbol=str(getattr(order, "symbol", "") or ""),
                order_type=str(getattr(order, "type", "") or ""),
                volume=float(getattr(order, "volume_current", 0.0) or 0.0),
                price=float(getattr(order, "price_open", 0.0) or 0.0),
            ))
        except Exception as exc:  # noqa: BLE001
            logger.warning("skipping unreadable pending order: %s", exc)
    return out


def plan_pending_cancels(mt5: Any, *, now=None, session: Optional[SessionVerdict] = None) -> CancelPlan:
    """Decide which resting orders should be cancelled. Executes nothing."""
    verdict = session if session is not None else session_verdict(now)
    orders = enumerate_pending(mt5)

    if orders is None:
        return CancelPlan(
            enumerable=False,
            reason=(
                "broker unreadable — pending orders NOT enumerated. This is "
                "NOT 'there were none'. No cancel was attempted."
            ),
            session_state=verdict.state,
            orders=[],
            session=verdict,
        )

    return CancelPlan(
        enumerable=True,
        reason=(
            f"{len(orders)} resting order(s); session={verdict.state}"
            + ("" if verdict.may_open else " — outside an open session")
        ),
        session_state=verdict.state,
        orders=orders,
        session=verdict,
    )


def cancel_pending(mt5: Any, plan: CancelPlan) -> dict[str, Any]:
    """Execute a plan against the broker. Never raises.

    Returns a per-order result so a partial cancel is visible as one. Every
    outcome carries the broker's own retcode; a cancel that did not happen is
    never reported as one that did.
    """
    if not plan.enumerable:
        return {
            "attempted": False,
            "cancelled": 0,
            "failed": 0,
            "results": [],
            "reason": plan.reason,
        }
    if not plan.should_cancel:
        return {
            "attempted": False,
            "cancelled": 0,
            "failed": 0,
            "results": [],
            "reason": f"session={plan.session_state} — no cancel warranted",
        }
    if not plan.orders:
        # The book is readable and empty. Nothing was attempted — reporting
        # `attempted: True` here would imply order sends that never happened.
        return {
            "attempted": False,
            "cancelled": 0,
            "failed": 0,
            "results": [],
            "reason": "pending book readable and empty — nothing to cancel",
        }
    if mt5 is None or not hasattr(mt5, "order_send"):
        return {
            "attempted": False,
            "cancelled": 0,
            "failed": 0,
            "results": [],
            "reason": "broker exposes no order_send — cannot cancel",
        }

    action = getattr(mt5, "TRADE_ACTION_REMOVE", None)
    done_codes = {
        getattr(mt5, "TRADE_RETCODE_DONE", 10009),
        getattr(mt5, "TRADE_RETCODE_DONE_PARTIAL", 10010),
    }

    results: list[dict[str, Any]] = []
    for order in plan.orders:
        entry: dict[str, Any] = {"ticket": order.ticket, "symbol": order.symbol,
                                 "cancelled": False, "retcode": None, "comment": None}
        try:
            if action is None:
                entry["comment"] = "broker exposes no TRADE_ACTION_REMOVE"
            else:
                # A pending cancel is risk-reducing. It is sent through the
                # sanctioned gateway so the kill switch's hold policy applies
                # (LEVEL_3 forbids even holding exposure), but the edge/session
                # and size gates are bypassed exactly as for any exit.
                # Deliberately NOT tied to edge evidence: an unvalidated edge
                # must never strand a resting order.
                res = send_order_request(
                    mt5,
                    {
                        "action": action,
                        "order": order.ticket,
                        "symbol": order.symbol,
                    },
                    risk_reducing=True,
                )
                entry["retcode"] = getattr(res, "retcode", None)
                entry["comment"] = getattr(res, "comment", None)
                entry["cancelled"] = entry["retcode"] in done_codes
        except Exception as exc:  # noqa: BLE001
            entry["comment"] = f"{type(exc).__name__}: {exc}"
        results.append(entry)

    cancelled = sum(1 for r in results if r["cancelled"])
    if results and cancelled < len(results):
        logger.error(
            "pending cancel PARTIAL: %d of %d succeeded — resting orders remain",
            cancelled, len(results),
        )
    return {
        "attempted": True,
        "cancelled": cancelled,
        "failed": len(results) - cancelled,
        "results": results,
        "reason": plan.reason,
    }