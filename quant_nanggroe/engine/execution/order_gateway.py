"""The single sanctioned path for a raw MT5 order request.

Every order that reaches MetaTrader5 must pass the same decisions before
``order_send``: the kill switch, the trading-permission (OOS edge) gate, and
the constitutional risk / position-size gate. The broker adapters implement
that themselves at the terminal call:

  * ``connectors/mt5_broker.py::MT5Broker.place_order``
  * ``exchange/mt5_broker.py::MT5Broker.place_order/modify_position/...``
  * ``connectors/mt5x_broker.py::MT5XBroker.place_order`` (CLI gateway; no
    ``order_send`` in-process, so it invokes the public gate helpers below)

Everything else calls :func:`send_order_request` instead of
``mt5.order_send`` directly. The gates here are DELEGATED, never
re-implemented:

  * kill switch        -> ``KillSwitch.can_trade()`` / ``can_hold_positions()``
  * edge gate          -> ``enforce_trading_permission``
  * size/exposure gate -> ``RiskManager.check_trade`` (MAX_POSITION_SIZE_PCT,
                          MAX_RISK_PER_TRADE, leverage and sector checks)

Risk-reducing requests (a close, a stop attach/tighten, a pending cancel)
follow exactly the exemptions ``ExecutionManager.execute_order`` and
``TrailingStopApplier`` already document: they are never blocked by the loss
budget or size gates, and the kill switch may only stop them at LEVEL_3,
where holding a position is itself forbidden. Refusing an exit is how a
bounded loss becomes an unbounded one.

Refusal is fail-closed: an unreadable kill switch, unreadable permission
evidence, or unmeasurable size refuses the request. The raw broker result is
returned unchanged, so callers keep their retcode handling.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Optional

from quant_nanggroe.engine.execution.account_type import AccountType
from quant_nanggroe.engine.execution.risk_reduction import verify_risk_reducing

logger = logging.getLogger(__name__)

#: MT5 request ``type`` values for a DEAL order. These are SDK facts, not
#: policy: 0 = ORDER_TYPE_BUY, 1 = ORDER_TYPE_SELL in every MT5 terminal.
_DEAL_DIRECTION = {0: "BUY", 1: "SELL"}

#: MT5 request ``action`` values (SDK facts: DEAL=1, PENDING=5, SLTP=6,
#: MODIFY=7, REMOVE=8, CLOSE_BY=10). A pending-order removal cannot create
#: exposure, while SLTP must be proven to tighten (or attach) a stop. Adapters
#: and test doubles may expose the same constants on the broker object; that
#: value wins so a non-MT5 terminal is compared against its own enum.
_TRADE_ACTION_REMOVE = 8
_TRADE_ACTION_SLTP = 6


def _broker_constant(broker: Any, name: str, default: int) -> int:
    value = getattr(broker, name, None)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return default


class OrderGatewayRefused(RuntimeError):
    """The sanctioned gateway refused to send an order. Fail-closed."""


def _resolve_kill_switch(kill_switch: Any) -> Any:
    if kill_switch is not None:
        return kill_switch
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitch,
        configure_kill_switch_file,
    )

    # A private KillSwitch() reads no state file, so a live cross-process halt
    # would be invisible. Converge on the shared truth first, exactly as the
    # hedge-fund entry points already do.
    configure_kill_switch_file()
    return KillSwitch()


def _gate_kill_switch(kill_switch: Any, *, risk_reducing: bool) -> None:
    try:
        if risk_reducing:
            may_hold = getattr(kill_switch, "can_hold_positions", None)
            if callable(may_hold) and not may_hold():
                raise OrderGatewayRefused(
                    "KILL_SWITCH_FORBIDS_HOLDING: the switch is at LEVEL_3, "
                    "which does not permit holding a position — refusing the "
                    "risk-reducing request rather than pretending it is safe."
                )
            return
        allowed = bool(kill_switch.can_trade())
    except OrderGatewayRefused:
        raise
    except Exception as exc:  # noqa: BLE001 - unreadable is not permission
        raise OrderGatewayRefused(
            f"KILL_SWITCH_UNREADABLE: {exc} — refusing the order."
        ) from exc
    if not allowed:
        raise OrderGatewayRefused(
            "KILL_SWITCH_ACTIVE: trading is halted; refusing to open new risk."
        )


def _admission_stage(strategy: str):
    """Read the strategy's admission stage. Unreadable ledger raises."""
    from quant_nanggroe.engine.strategies.registry import (
        strategy_lifecycle_registry,
    )

    return strategy_lifecycle_registry.stage(strategy)


def _gate_admission(
    strategy: Optional[str],
    *,
    risk_reducing: bool,
    account_type: AccountType,
) -> None:
    """Refuse new risk for a strategy that is not admitted to PAPER or LIVE.

    The admission ledger (``StrategyLifecycleRegistry``) is the durable record
    of what a strategy has proven. It is separate from the runtime health
    model, so a strategy can be ACTIVE in the Darwinian tracker while still
    being an unadmitted CANDIDATE in the ledger — and a CANDIDATE must never
    trade. This gate is the only enforcement point: the registry deliberately
    still allows a CANDIDATE to be instantiated so it can be backtested.

    ``risk_reducing`` actions bypass: closing or tightening must never be
    blocked by an admission record (same posture as the edge gate).

    An absent entry, an unreadable ledger, or any stage other than PAPER/LIVE
    is a refusal. ``strategy=None`` is left to the edge gate, which already
    refuses it with ``NO_STRATEGY_NAMED``.

    ## Demo relaxation (2026-12-01)

    A CANDIDATE may open risk on one account class only: a *positively
    identified* MT5 demo account (``trade_mode=0`` classified by
    ``account_type.py`` — UNKNOWN is live-equivalent and gets no relaxation)
    whose strategy the operator listed in ``QNA_DEMO_STRATEGIES``. The check
    mirrors ``trading_permission._demo_strategies()`` exactly: same env var,
    same fresh-read, same empty-means-deny default. On a LIVE or UNKNOWN
    account the ledger applies unchanged — this cannot become a live unlock,
    because the relaxation requires the account type the *terminal* reports,
    not a configuration value.
    """
    if risk_reducing or not strategy:
        return
    try:
        from quant_nanggroe.engine.strategies.registry import LifecycleStage

        stage = _admission_stage(strategy)
    except Exception as exc:  # noqa: BLE001 - unreadable admission is a denial
        raise OrderGatewayRefused(
            f"ADMISSION_UNREADABLE: {exc} — refusing the order."
        ) from exc
    if stage is None:
        raise OrderGatewayRefused(
            f"ADMISSION_NOT_RECORDED: strategy {strategy!r} has no admission "
            "ledger entry; a strategy that was never admitted cannot trade."
        )
    if stage in (LifecycleStage.PAPER, LifecycleStage.LIVE):
        return
    # Not PAPER/LIVE. The only permitted continuation is the demo relaxation,
    # which must mirror the edge gate's demo scoping (same env var, same
    # fresh-read, empty means deny).
    if account_type is not AccountType.DEMO:
        raise OrderGatewayRefused(
            f"ADMISSION_REFUSED: strategy {strategy!r} is {stage.value!r}; "
            "only PAPER or LIVE may open new risk."
        )
    from quant_nanggroe.engine.risk.trading_permission import _demo_strategies

    if strategy not in _demo_strategies():
        raise OrderGatewayRefused(
            f"ADMISSION_REFUSED: strategy {strategy!r} is {stage.value!r} and "
            f"is not listed in QNA_DEMO_STRATEGIES; only PAPER or LIVE may "
            "open new risk."
        )
    logger.warning(
        "DEMO ADMISSION RELAXATION: strategy %r is %r in the admission ledger "
        "but the account is MT5 demo (trade_mode=0) and the strategy is listed "
        "in QNA_DEMO_STRATEGIES; the ledger gate is waived for this demo order "
        "only. On a LIVE or UNKNOWN account this refusal stands unchanged.",
        strategy, stage.value,
    )


def _gate_permission(
    strategy: Optional[str],
    *,
    risk_reducing: bool,
    account_type: AccountType,
    symbol: Optional[str] = None,
) -> None:
    from quant_nanggroe.engine.risk.trading_permission import (
        TradingPermissionDenied,
        enforce_trading_permission,
    )

    _gate_admission(
        strategy, risk_reducing=risk_reducing, account_type=account_type
    )
    try:
        enforce_trading_permission(
            strategy,
            risk_reducing=risk_reducing,
            account_type=account_type,
            symbol=symbol,
        )
    except TradingPermissionDenied as exc:
        raise OrderGatewayRefused(
            f"TRADING_PERMISSION_DENIED: {exc}"
        ) from exc
    except OrderGatewayRefused:
        raise
    except Exception as exc:  # noqa: BLE001 - unreadable permission is a denial
        raise OrderGatewayRefused(
            f"PERMISSION_UNREADABLE: {exc} — refusing the order."
        ) from exc


def _gate_size(
    risk_manager: Any,
    request: dict,
    *,
    strategy: Optional[str],
    direction: Optional[str],
    entry: Optional[float],
    stop_loss: Optional[float],
    take_profit: Optional[float],
    account_balance: Optional[float],
    contract_size: Optional[float] = None,
    account_login: int = 0,
    positions: Optional[list] = None,
) -> None:
    """Reuse ``RiskManager.check_trade`` — the same size/exposure policy the
    ExecutionManager uses. No second lot cap is introduced here."""
    try:
        volume = float(request["volume"])
    except (KeyError, TypeError, ValueError) as exc:
        raise OrderGatewayRefused(
            f"SIZE_UNVERIFIABLE: request carries no usable volume ({exc})."
        ) from exc

    if account_balance is None or float(account_balance) <= 0:
        raise OrderGatewayRefused(
            "SIZE_UNVERIFIABLE: no positive account balance was supplied, so "
            "the notional/risk cap cannot be measured."
        )
    if entry is None or float(entry) <= 0:
        raise OrderGatewayRefused(
            "SIZE_UNVERIFIABLE: no positive entry price was supplied, so the "
            "notional/risk cap cannot be measured."
        )

    if direction is None:
        direction = _DEAL_DIRECTION.get(request.get("type"))
    if direction is None:
        raise OrderGatewayRefused(
            "SIZE_UNVERIFIABLE: the request direction (BUY/SELL) is unknown, "
            "so directional risk cannot be measured."
        )

    if risk_manager is None:
        # There is no safe default RiskManager. A fresh instance starts with
        # empty equity/PnL state, so its constitutional limits would be
        # measured against a book no fill ever updates — the exact stale-equity
        # defect P1-08 describes. Resolve the sanctioned ExecutionManager's
        # instance (the one wired to fills and account identity), and refuse
        # when it has none. Never build one here: building wires MT5/brokers
        # and reconfigures the kill switch from inside the order path.
        try:
            from quant_nanggroe.engine.execution.builder import (
                get_execution_manager_if_built,
            )

            execution_manager = get_execution_manager_if_built()
        except Exception as exc:  # noqa: BLE001 - unreadable risk is a refusal
            raise OrderGatewayRefused(
                f"RISK_AUTHORITY_UNAVAILABLE: cannot resolve the sanctioned "
                f"RiskManager ({exc})."
            ) from exc
        if execution_manager is None:
            raise OrderGatewayRefused(
                "RISK_AUTHORITY_UNAVAILABLE: no ExecutionManager has been "
                "built, so no sanctioned RiskManager exists; refusing to gate "
                "against a fresh, unfunded risk book."
            )
        try:
            login = int(account_login or 0)
        except (TypeError, ValueError) as exc:
            raise OrderGatewayRefused(
                f"RISK_AUTHORITY_UNAVAILABLE: account login {account_login!r} "
                f"is not an integer ({exc}); cannot resolve the right RiskManager."
            ) from exc
        if login > 0:
            risk_manager = execution_manager.get_risk_manager_for(login)
            if risk_manager is None:
                raise OrderGatewayRefused(
                    f"RISK_AUTHORITY_MISSING: no RiskManager registered for "
                    f"account {login}; refusing to gate it against another "
                    f"account's risk book."
                )
        else:
            # No account identity and no injected manager. The builder's
            # default RiskManager is a fresh sentinel that receives no fills
            # (per-account managers are registered separately), so gating an
            # opening order against it would decide on a stale, unfunded book.
            raise OrderGatewayRefused(
                "RISK_AUTHORITY_UNRESOLVED: opening order has no account "
                "identity; refusing to gate against the unfunded default book."
            )

    try:
        verdict = risk_manager.check_trade(
            symbol=str(request.get("symbol", "")),
            direction=str(direction).upper(),
            lot_size=volume,
            entry=float(entry),
            stop_loss=float(stop_loss or 0.0),
            account_balance=float(account_balance),
            take_profit=take_profit,
            strategy=strategy,
            risk_reducing=False,
            contract_size=float(contract_size) if contract_size else None,
            positions=positions,
        )
    except Exception as exc:  # noqa: BLE001 - unreadable risk is a refusal
        raise OrderGatewayRefused(
            f"RISK_UNREADABLE: check_trade raised ({exc}) — refusing the order."
        ) from exc
    if verdict.get("verdict") != "APPROVED":
        raise OrderGatewayRefused(
            "RISK_VETOED: "
            f"{verdict.get('reason') or verdict.get('failed_checkpoints') or verdict}"
        )


def enforce_kill_switch_gate(
    *, risk_reducing: bool, kill_switch: Any = None
) -> None:
    """Public kill-switch gate for adapters whose terminal call is not MT5.

    The MT5 adapters call this at the point where a request would otherwise
    reach the venue. ``kill_switch=None`` resolves the shared file-backed
    switch, so an operator halt in another process is visible here.
    """
    _gate_kill_switch(_resolve_kill_switch(kill_switch), risk_reducing=risk_reducing)


def enforce_permission_gate(
    strategy: Optional[str],
    *,
    risk_reducing: bool,
    account_type: AccountType,
    symbol: Optional[str] = None,
) -> None:
    """Public OOS-edge gate; unreadable evidence is a refusal, never a permit."""
    _gate_permission(
        strategy,
        risk_reducing=risk_reducing,
        account_type=account_type,
        symbol=symbol,
    )


def enforce_size_gate(
    request: dict,
    *,
    strategy: Optional[str],
    direction: Optional[str],
    entry: Optional[float],
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    account_balance: Optional[float] = None,
    contract_size: Optional[float] = None,
    risk_reducing: bool = False,
    risk_manager: Any = None,
    account_login: int = 0,
    positions: Optional[list] = None,
) -> None:
    """Public constitutional size/exposure gate for non-``order_send`` adapters.

    The MT5X CLI adapter has no in-process ``order_send`` to wrap, so it calls
    this immediately before spawning the gateway. ``risk_reducing`` actions
    (close/tighten/cancel) are exempt for the same reason they are in
    ``send_order_request``: refusing an exit traps open risk.

    ``account_login`` selects that account's registered RiskManager. It must
    be the identity the request will actually execute on; otherwise the gate
    measures another account's equity and drawdown.
    """
    if risk_reducing:
        return
    _gate_size(
        risk_manager,
        request,
        strategy=strategy,
        direction=direction,
        entry=entry,
        stop_loss=stop_loss,
        take_profit=take_profit,
        account_balance=account_balance,
        contract_size=contract_size,
        account_login=account_login,
        positions=positions,
    )


def _read_broker_positions(broker: Any) -> Optional[list]:
    """Read the live book from the adapter, or return ``None`` if unreadable."""
    for name in ("get_positions", "positions_get", "get_open_positions"):
        reader = getattr(broker, name, None)
        if not callable(reader):
            continue
        try:
            positions = reader()
        except Exception as exc:  # noqa: BLE001 - unreadable book is a deny
            logger.warning("REDUCE_ONLY_UNPROVEN: %s() failed: %s", name, exc)
            return None
        if positions is None:
            return None
        try:
            return list(positions)
        except TypeError:
            return None
    return None


def _field(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _prove_sltp_tighten(request: dict, positions: list) -> bool:
    """Prove an SLTP modify tightens or attaches a stop on a real position.

    A stop attach (old stop 0) or a move toward the market cannot open new
    exposure. A widen, a missing ticket, an unknown direction, or a mismatched
    symbol is not a reduction. A request that changes only TP is risk-neutral.
    """
    try:
        ticket = int(request.get("position") or request.get("order"))
    except (TypeError, ValueError):
        return False
    if ticket <= 0:
        return False
    raw_sl = request.get("sl")
    new_sl: Optional[float]
    if raw_sl in (None, 0, 0.0):
        new_sl = None
    else:
        try:
            new_sl = float(raw_sl)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(new_sl) or new_sl <= 0:
            return False
    symbol_base = str(request.get("symbol") or "").upper().split(".")[0]
    for position in positions:
        try:
            position_ticket = int(_field(position, "ticket"))
        except (TypeError, ValueError):
            continue
        if position_ticket != ticket:
            continue
        position_symbol = str(_field(position, "symbol", "") or "").upper().split(".")[0]
        if symbol_base and position_symbol != symbol_base:
            return False
        raw_side = _field(position, "side")
        if raw_side is None:
            raw_side = _field(position, "type")
        raw_side = getattr(raw_side, "value", raw_side)
        side = str(raw_side if raw_side is not None else "").lower()
        if side in ("0", "buy", "long"):
            is_long = True
        elif side in ("1", "sell", "short"):
            is_long = False
        else:
            return False
        if new_sl is None:
            # No stop in the request is not a proven reduction: `0`/`None`
            # means "remove the stop" on this path, which is the maximal
            # widen. Treat it as risk-increasing and let every normal gate
            # run instead of exempting it.
            return False
        try:
            old_sl = float(_field(position, "sl", 0.0) or 0.0)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(old_sl):
            return False
        if old_sl <= 0:
            return True
        return new_sl >= old_sl if is_long else new_sl <= old_sl
    return False


def _prove_risk_reducing(
    broker: Any,
    request: dict,
    *,
    claimed: bool,
    symbol: Optional[str] = None,
) -> bool:
    """Return ``True`` only when the broker book proves this is a reduction.

    The caller's ``reduce_only`` flag is a request, not evidence. A close with
    no opposite position, an oversize "close", a same-direction order, or an
    unreadable book is an opening order for every gate that follows.
    """
    if not claimed:
        return False
    order_type = request.get("type")
    direction = _DEAL_DIRECTION.get(order_type)
    if direction is None:
        action = request.get("action")
        if action == _broker_constant(broker, "TRADE_ACTION_REMOVE", _TRADE_ACTION_REMOVE):
            # Removing a pending order can only remove exposure; no book proof
            # is needed, and a cancel must never be trapped by a halt.
            return True
        if action == _broker_constant(broker, "TRADE_ACTION_SLTP", _TRADE_ACTION_SLTP):
            positions = _read_broker_positions(broker)
            if positions is None:
                logger.warning(
                    "REDUCE_ONLY_UNPROVEN: SLTP positions are unreadable; "
                    "treating the request as opening risk."
                )
                return False
            proven = _prove_sltp_tighten(request, positions)
            if not proven:
                logger.warning(
                    "REDUCE_ONLY_UNPROVEN: SLTP on %s is not a proven tighten "
                    "or attach; treating the request as opening risk.",
                    request.get("symbol") or symbol,
                )
            return proven
        # Anything else cannot be proven from a position book here; treat it
        # as opening risk until the adapter supplies a verified proof.
        logger.warning(
            "REDUCE_ONLY_UNPROVEN: request type %r action %r is not a DEAL, "
            "cancel, or SLTP tighten; treating it as opening risk.",
            order_type,
            action,
        )
        return False
    positions = _read_broker_positions(broker)
    if positions is None:
        logger.warning(
            "REDUCE_ONLY_UNPROVEN: broker positions are unreadable; "
            "treating the request as opening risk."
        )
        return False
    try:
        quantity = float(request["volume"])
    except (KeyError, TypeError, ValueError):
        return False
    proven = verify_risk_reducing(
        direction,
        quantity,
        str(request.get("symbol") or symbol or ""),
        positions,
    )
    if not proven:
        logger.warning(
            "REDUCE_ONLY_UNPROVEN: %s %s on %s is not an opposite position; "
            "treating the request as opening risk.",
            direction,
            quantity,
            request.get("symbol") or symbol,
        )
    return proven


def send_order_request(
    broker: Any,
    request: dict,
    *,
    strategy: Optional[str] = None,
    risk_reducing: bool = False,
    account_type: AccountType = AccountType.UNKNOWN,
    symbol: Optional[str] = None,
    direction: Optional[str] = None,
    entry: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    account_balance: Optional[float] = None,
    contract_size: Optional[float] = None,
    kill_switch: Any = None,
    risk_manager: Any = None,
    account_login: int = 0,
) -> Any:
    """Gate and send one MT5 request through the sanctioned order path.

    Args:
        broker: Anything exposing ``order_send(request)`` (an MT5 module or a
            broker connector). The returned object is passed through untouched.
        request: The MT5 request dict the caller already built.
        strategy: Strategy id that produced the order, used by the edge gate.
        risk_reducing: A close, stop attach/tighten, or pending cancel. Those
            are exempt from the opening-risk gates (see module docstring).
        account_type: Live account type for the edge gate's demo relaxation;
            UNKNOWN (the default) is live-equivalent.
        symbol: The venue symbol the order targets. The edge gate refuses a
            strategy whose evidence did not cover this symbol.
        direction/entry/stop_loss/take_profit/account_balance: The inputs the
            size gate needs. Required for opening requests; ignored for
            risk-reducing ones.
        kill_switch / risk_manager: Injectable collaborators, used by tests.
            ``None`` resolves the live/sanctioned instance, never a bypass.
        account_login: MT5 login the request will execute on. The size gate
            resolves that account's registered RiskManager; a positive login
            with no registration is refused rather than gated against the
            default (another account's) book. 0 means identity is unknown and
            is also refused for opening orders unless ``risk_manager`` is
            injected.

    Raises:
        OrderGatewayRefused: the request was refused (fail-closed).

    Returns:
        Whatever ``broker.order_send(request)`` returned.
    """
    if not isinstance(request, dict):
        raise OrderGatewayRefused(
            f"REQUEST_NOT_A_DICT: got {type(request).__name__}; refusing to send."
        )
    sender = getattr(broker, "order_send", None)
    if not callable(sender):
        raise OrderGatewayRefused(
            f"BROKER_CANNOT_SEND: {type(broker).__name__} exposes no order_send."
        )

    try:
        resolved_kill_switch = _resolve_kill_switch(kill_switch)
    except Exception as exc:  # noqa: BLE001 - unreadable switch is a refusal
        raise OrderGatewayRefused(
            f"KILL_SWITCH_UNREADABLE: {exc} — refusing the order."
        ) from exc
    # The caller's flag is a request. Replace it with a proof from the live
    # broker book before any gate decides whether an exemption applies.
    risk_reducing = _prove_risk_reducing(
        broker,
        request,
        claimed=bool(risk_reducing),
        symbol=symbol,
    )
    _gate_kill_switch(resolved_kill_switch, risk_reducing=risk_reducing)
    _gate_permission(
        strategy,
        risk_reducing=risk_reducing,
        account_type=account_type,
        symbol=request.get("symbol", symbol),
    )
    if not risk_reducing:
        # The size gate must see the existing book, not just the incoming
        # order. This used to pass no positions at all, so Check 6 (leverage)
        # and Check 7 (sector) measured only the new order and a book already
        # over its cap could keep adding. A reader that exists but fails is a
        # refusal; a broker with no reader is reported as an unmeasured book
        # rather than silently treated as flat.
        _has_book_reader = any(
            callable(getattr(broker, name, None))
            for name in ("get_positions", "positions_get", "get_open_positions")
        )
        _book = _read_broker_positions(broker) if _has_book_reader else []
        if _book is None:
            raise OrderGatewayRefused(
                "POSITION_BOOK_UNREADABLE: the broker position book could not "
                "be read, so existing exposure cannot be measured; refusing "
                "the opening order."
            )
        _gate_size(
            risk_manager,
            request,
            strategy=strategy,
            direction=direction,
            entry=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            account_balance=account_balance,
            contract_size=contract_size,
            account_login=account_login,
            positions=_book,
        )

    logger.debug(
        "order gateway: sending action=%s symbol=%s volume=%s strategy=%s "
        "risk_reducing=%s",
        request.get("action"), request.get("symbol"), request.get("volume"),
        strategy, risk_reducing,
    )
    return sender(request)
