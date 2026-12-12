"""Apply computed trailing stops to the broker — behind the risk gates.

``TrailingStopManager`` (``trailing_stop.py``) computes a trailing stop but
never sends it anywhere: ``update()`` returns a symbol to close on, and the
only other consumer is ``get_stop_price()``. Before this module the computed
stop was, on the live path, purely in-process bookkeeping — a number that
moved but protected nothing.

This module is the bridge to the real broker SL. The broker API is
``MT5Broker.modify_position()`` at ``exchange/mt5_broker.py:782``, which
issues ``TRADE_ACTION_SLTP`` and is already mapped onto the async execution
engine by ``MT5ExecutionBroker.modify_position()`` at
``engine/execution/brokers/mt5_adapter.py:271``. Both are used here; no
modify API is invented.

SAFETY ORDERING — the whole point of this module
-----------------------------------------------
Tightening a stop is *risk-reducing*, and the existing order path says so in
two places that this module deliberately does not contradict:

* ``KillSwitch.LEVEL_1`` is documented "Block new positions"
  (``kill_switch.py:126``) and ``ExecutionManager.execute_order`` exempts
  ``reduce_only`` orders (``manager.py:418``);
* ``enforce_trading_permission``'s ``risk_reducing`` bypass is documented at
  ``trading_permission.py:226-229`` as covering "closes a position or
  attaches / tightens a stop", which "MUST NOT be blocked: refusing to close
  would trap the system in open, losing positions".

So a kill switch must never trap an open, losing position behind a stop that
cannot be tightened. The kill switch is therefore enforced here as an
**emergency override only**: it blocks when the switch is at LEVEL_3
(``can_hold_positions() is False``, ``kill_switch.py:1789-1791``), and it
permits — but only against an explicit justification supplied by the caller —
at LEVEL_1/LEVEL_2, where holding is still permitted.

That permit is a *floor*, not an optimisation, so everything else stays
conservative. The trading-permission gate is checked strictly, with **no**
risk-reducing bypass: tightening a stop only happens for a strategy that is
itself validated, so an unvalidated strategy never acquires broker-side
protection it did not earn. ``apply_stop()`` takes the justification as an
explicit argument rather than inferring it, so the permit cannot be reached
by accident from a code path that never considered it.

Every gate is evaluated per call, from live state — never captured at import
time. The applier holds no decision at construction beyond the broker
reference; importing this module cannot arm or disarm anything.
"""
from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

from quant_nanggroe.engine.risk.trading_permission import (
    evaluate_permission,
    load_permission,
)

log = logging.getLogger("QNA.TrailingStopBroker")

#: MT5 reports "no stop" as exactly 0.0 — all 2375 ``signal_context`` rows
#: carry ``sl=0.0 AND tp=0.0``. ``get_positions()`` collapses the sentinel to
#: ``None`` at ``exchange/mt5_broker.py:475-476``, but a raw adapter or dict
#: carries the 0.0 itself, so every layer here normalises before comparing.
NO_STOP_SENTINEL = 0.0

#: Distance floor applied even when the broker reports no stops level, so a
#: missing/zero ``trade_stops_level`` cannot become "any distance is fine".
_DEFAULT_MIN_STOP_DISTANCE = 1e-8


def normalize_stop(value: Any) -> Optional[float]:
    """Return a usable stop price, or ``None`` when there is no real stop.

    ``0.0``/``None``/non-finite all mean "no stop". The sentinel is never
    computed against as if it were protection: a long whose broker SL is 0.0
    has NO protection, so any candidate tightens against nothing — the one
    case in which sending one is unambiguously right.
    """
    if value is None:
        return None
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(price):
        return None
    if price <= NO_STOP_SENTINEL:
        return None
    return price


@dataclass(frozen=True)
class StopDecision:
    """Why a stop was or was not sent. Every refusal names its reason."""

    symbol: str
    ticket: Optional[int]
    sent: bool
    reason: str
    new_stop: Optional[float] = None
    previous_stop: Optional[float] = None

    @property
    def skipped(self) -> bool:
        return not self.sent


def _attr(obj: Any, name: str) -> Any:
    """Read ``name`` from an object or a mapping."""
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def _position_side(pos: Any) -> Optional[str]:
    """Direction of a live position, or ``None`` when it cannot be measured.

    ``None`` is a real answer and callers MUST treat it as a refusal to act.
    An earlier version defaulted an undeterminable side to "BUY", which was
    not a neutral default: it made every unmeasurable position a long, and
    for an actual short that inverts the monotonicity check — a stop that
    ratcheted AWAY from profit reads as a tightening. Combined with an
    unknown price (which skipped the side constraint entirely) that moved a
    short's stop further into loss. An unknown direction is now explicit and
    blocks the send.
    """
    side = _attr(pos, "side")
    if side is not None:
        return _normalize_side(side)
    type_field = _attr(pos, "type")
    if type_field is not None:
        return _normalize_side(type_field)
    return None


#: Raw MT5 position-type constants: POSITION_TYPE_BUY=0, POSITION_TYPE_SELL=1.
_MT5_TYPE_LONG = 0
_MT5_TYPE_SHORT = 1


def _normalize_side(raw: Any) -> Optional[str]:
    """Map a side/type field onto "BUY"/"SELL", or ``None`` if unrecognised.

    Accepts the domain model's ``PositionSide.LONG``/``.SHORT`` (``.FLAT`` is
    not a position with a stop) and a raw MT5 position type. The raw int
    mapping matters: an earlier ``"1" -> BUY`` test inverted every raw MT5
    type, since POSITION_TYPE_BUY is 0 and POSITION_TYPE_SELL is 1 — the same
    fail-loudly-toward-the-permissive-direction defect, one layer down.
    """
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        if raw == _MT5_TYPE_LONG:
            return "BUY"
        if raw == _MT5_TYPE_SHORT:
            return "SELL"
        return None
    text = str(getattr(raw, "value", raw)).strip().upper()
    if text in ("LONG", "BUY", "POSITION_TYPE_BUY"):
        return "BUY"
    if text in ("SHORT", "SELL", "POSITION_TYPE_SELL"):
        return "SELL"
    # FLAT, FLAT-position, "", and anything unrecognised are all UNKNOWN.
    return None


def _is_long(side: Optional[str]) -> Optional[bool]:
    """True for long, False for short, None when the side is undeterminable."""
    if side is None:
        return None
    normalized = _normalize_side(side)
    if normalized is None:
        return None
    return normalized == "BUY"


def _extract_stops_level(info: Any) -> Optional[float]:
    """Pull ``trade_stops_level`` out of whatever shape symbol info arrived in."""
    if info is None:
        return None
    raw = _attr(info, "trade_stops_level")
    if raw is None and isinstance(info, (int, float)):
        raw = info
    try:
        level = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(level) or level < 0:
        return None
    return level


class TrailingStopApplier:
    """Push computed trailing stops to the broker behind the risk gates.

    ``broker`` is any object exposing the live modify API:
    ``async modify_position(ticket, stop_loss=None, take_profit=None) ->
    dict``. ``MT5Broker`` (``exchange/mt5_broker.py:782``) and
    ``MT5ExecutionBroker`` (``engine/execution/brokers/mt5_adapter.py:271``)
    both satisfy this; so does an ``AsyncMock``, which is how the tests
    observe the call without a terminal.
    """

    def __init__(
        self,
        broker: Any,
        *,
        kill_switch: Any = None,
        permission_path: Any = None,
        min_stop_distance: Optional[float] = None,
    ) -> None:
        self._broker = broker
        self._kill_switch = kill_switch
        self._permission_path = permission_path
        self._min_stop_distance = min_stop_distance

    # ── Gates. Read live state on every call; nothing is cached. ──────

    def _kill_switch_verdict(self) -> tuple[bool, str]:
        """(allowed, reason) for the kill-switch gate, evaluated now.

        LEVEL_3 forbids holding positions at all (``can_hold_positions()``,
        ``kill_switch.py:1789-1791``) and wins outright. Below LEVEL_3 a halt
        does not forbid holding, and a stop that protects an open position is
        the opposite of the trap the switch must not create — but the caller
        must say so explicitly, which :meth:`apply_stop` requires whenever the
        switch is active. Absent that justification the stop is skipped, never
        forced.
        """
        ks = self._kill_switch
        if ks is None:
            return True, "NO_KILL_SWITCH"
        if not getattr(ks, "is_active", False):
            return True, "KILL_SWITCH_INACTIVE"
        if not getattr(ks, "can_hold_positions", lambda: True)():
            return False, "KILL_SWITCH_FORBIDS_HOLDING"
        return True, "KILL_SWITCH_HOLDING_PERMITTED"

    def _permission_verdict(self, strategy: Optional[str]) -> tuple[bool, str]:
        """(allowed, reason) for the trading-permission gate, evaluated now.

        Uses ``evaluate_permission`` directly — NOT
        ``enforce_trading_permission(..., risk_reducing=True)``. That bypass
        is right for closes; for attaching protection it would let an
        unvalidated strategy acquire broker-side stops, and the OOS evidence
        this gate demands is exactly what says whether a stop on that
        strategy means anything. Strict here, deliberately.
        """
        perm = evaluate_permission(load_permission(self._permission_path), strategy)
        if perm.allowed:
            return True, perm.reason
        return False, perm.reason

    # ── Broker constraints ────────────────────────────────────────────

    def _min_distance(self, symbol: str) -> float:
        """Minimum price distance at which the broker accepts a stop."""
        floor = _DEFAULT_MIN_STOP_DISTANCE
        if self._min_stop_distance is not None:
            return max(float(self._min_stop_distance), 0.0)
        get_info = getattr(self._broker, "get_symbol_info", None)
        if get_info is None:
            return floor
        try:
            info = get_info(symbol)
            if asyncio.iscoroutine(info):
                info = asyncio.run(info)
        except Exception as exc:
            # An unreadable broker is UNKNOWN, not "unconstrained" — keep the
            # floor rather than guessing the instrument allows any distance.
            log.warning("stops level unavailable for %s: %s", symbol, exc)
            return floor
        level = _extract_stops_level(info)
        if level is None:
            return floor
        return max(float(level), floor)

    @staticmethod
    def _validate(
        new_stop: float,
        current_price: Optional[float],
        is_long: bool,
        min_distance: float,
    ) -> Optional[str]:
        """Return a rejection reason, or ``None`` when the stop is valid.

        Rejects the three ways a stop gets refused by the broker or on the
        merits: non-finite, on the wrong side of price, or closer to market
        than the instrument's stops level.
        """
        if not math.isfinite(new_stop):
            return "STOP_NOT_FINITE"
        # An unknown market price is UNKNOWN, not "unconstrained". Without it
        # the side constraint cannot be checked at all, and a stop that may be
        # on the wrong side of the market is precisely what the broker will
        # refuse. There is no sound reason to proceed: the stop can always be
        # re-evaluated on the next cycle, once a price is available, whereas
        # a wrong-side stop that reached the venue is a rejected order and an
        # unlogged defect. So this fails closed.
        if current_price is None:
            return "MARKET_PRICE_UNKNOWN"
        if current_price <= 0 or not math.isfinite(current_price):
            return "MARKET_PRICE_UNUSABLE"
        # Side is checked BEFORE distance. A wrong-side stop sits a negative
        # distance from market, so testing distance first reports every
        # wrong-side stop as "too close" and hides the actual defect.
        if is_long and new_stop >= current_price:
            return "STOP_WRONG_SIDE_LONG"
        if not is_long and new_stop <= current_price:
            return "STOP_WRONG_SIDE_SHORT"
        if min_distance > 0:
            if is_long and (current_price - new_stop) < min_distance:
                return "STOP_TOO_CLOSE_LONG"
            if not is_long and (new_stop - current_price) < min_distance:
                return "STOP_TOO_CLOSE_SHORT"
        return None

    @staticmethod
    def _tightens(
        new_stop: float, previous: Optional[float], is_long: Optional[bool]
    ) -> bool:
        """Monotonicity: a stop may only ever move toward profit.

        ``previous`` is ``None`` for a position with no broker stop (the
        ``sl=0.0`` sentinel), which is always a tightening — there is no
        existing protection to loosen.

        An unknown ``is_long`` is NOT a tightening. Direction decides which way
        "toward profit" is, so without it the comparison has no defined
        meaning; treating it as long is how a short's stop gets walked away
        from. Refuse instead.
        """
        if is_long is None:
            return False
        if previous is None:
            return True
        return new_stop > previous if is_long else new_stop < previous

    # ── The call ──────────────────────────────────────────────────────

    async def apply_stop(
        self,
        *,
        symbol: str,
        ticket: int,
        side: Optional[str] = None,
        current_price: Optional[float] = None,
        new_stop: Any = None,
        broker_stop: Any = None,
        strategy: Optional[str] = None,
        take_profit: Optional[float] = None,
        risk_reducing_kill_switch_permitted: bool = False,
    ) -> StopDecision:
        """Send one computed stop to the broker, or skip it with a reason.

        Gate order is deliberate and matches the module contract: kill switch,
        then trading permission, then validity, then monotonicity. Nothing is
        sent until every gate passes, and each refusal returns ``sent=False``
        with its reason — never a silent success.
        """
        candidate = normalize_stop(new_stop)
        previous = normalize_stop(broker_stop)

        # 1. Kill switch — first, because it is the operator's override.
        allowed, ks_reason = self._kill_switch_verdict()
        if not allowed:
            return StopDecision(symbol, ticket, False, ks_reason, candidate, previous)
        if ks_reason == "KILL_SWITCH_HOLDING_PERMITTED" and not (
            risk_reducing_kill_switch_permitted
        ):
            # Active but holding-permitted: only an explicitly justified
            # risk-reducing tighten passes, and the justification is the
            # caller's to supply. Absent it, skip.
            return StopDecision(
                symbol, ticket, False, "KILL_SWITCH_PERMIT_NOT_JUSTIFIED",
                candidate, previous,
            )

        # 2. Trading permission — strict, no risk-reducing bypass.
        allowed, perm_reason = self._permission_verdict(strategy)
        if not allowed:
            return StopDecision(symbol, ticket, False, perm_reason, candidate, previous)

        if candidate is None:
            return StopDecision(symbol, ticket, False, "NO_STOP_COMPUTED", None, previous)

        # An undeterminable side is a refusal to act, never a default. Guessing
        # BUY here would silently invert the monotonicity check for a short.
        is_long = _is_long(side)
        if is_long is None:
            return StopDecision(
                symbol, ticket, False, "SIDE_UNKNOWN", candidate, previous
            )

        # 3. Broker constraints — never send a stop the venue will refuse.
        invalid = self._validate(
            candidate, current_price, is_long, self._min_distance(symbol)
        )
        if invalid is not None:
            return StopDecision(symbol, ticket, False, invalid, candidate, previous)

        # 4. Monotonicity — a trailing stop must never loosen.
        if not self._tightens(candidate, previous, is_long):
            return StopDecision(
                symbol, ticket, False, "STOP_WOULD_LOOSEN", candidate, previous
            )

        # 5. Send. Any failure is logged and reported as not-sent; the broker
        #    keeps whatever stop it already had, because nothing was sent.
        try:
            result = await self._broker.modify_position(
                ticket, candidate, take_profit
            )
        except Exception as exc:
            log.error(
                "Trailing stop modify FAILED %s ticket=%s stop=%s: %s",
                symbol, ticket, candidate, exc,
            )
            return StopDecision(
                symbol, ticket, False, f"MODIFY_ERROR:{exc}", candidate, previous
            )
        if isinstance(result, dict) and not result.get("success", False):
            log.warning(
                "Trailing stop REJECTED by broker %s ticket=%s stop=%s: %s",
                symbol, ticket, candidate, result.get("error"),
            )
            return StopDecision(
                symbol, ticket, False, f"BROKER_REJECTED:{result.get('error')}",
                candidate, previous,
            )
        log.info(
            "Trailing stop applied %s ticket=%s stop=%s (prev=%s)",
            symbol, ticket, candidate, previous,
        )
        return StopDecision(symbol, ticket, True, "APPLIED", candidate, previous)

    async def apply_stops(
        self,
        manager: Any,
        positions: Iterable[Any],
        *,
        strategy: Optional[str] = None,
        prices: Optional[Dict[str, float]] = None,
        risk_reducing_kill_switch_permitted: bool = False,
    ) -> List[StopDecision]:
        """Apply the manager's computed stop to each supplied live position.

        ``positions`` are live positions exposing ``ticket``, ``symbol``, an
        existing stop under ``stop_loss``/``sl``/``stop_price``, and
        ``side``/``type``. They are the broker's own truth, not the manager's
        internal state, so a stop the broker already holds past the computed
        value is not pushed back down.

        ``stop_price`` is the key
        `_open_positions_broker_truth()` (autonomous.py:2600) emits. Reading
        only ``stop_loss``/``sl`` silently treated that position as having NO
        stop, so monotonicity compared against nothing and a loosening stop
        would have been approved on a position that already carried one.
        """
        decisions: List[StopDecision] = []
        tracked = getattr(manager, "_positions", {}) or {}
        for pos in positions:
            symbol = _attr(pos, "symbol")
            if symbol is None or symbol not in tracked:
                continue
            side = _position_side(pos)
            broker_stop = None
            for key in ("stop_loss", "sl", "stop_price"):
                broker_stop = _attr(pos, key)
                if broker_stop is not None:
                    break
            market = (prices or {}).get(symbol, _attr(pos, "current_price"))
            decisions.append(await self.apply_stop(
                symbol=symbol,
                ticket=_attr(pos, "ticket") or 0,
                side=side,
                current_price=float(market) if market is not None else None,
                new_stop=tracked[symbol].current_stop,
                broker_stop=broker_stop,
                strategy=strategy,
                risk_reducing_kill_switch_permitted=risk_reducing_kill_switch_permitted,
            ))
        return decisions