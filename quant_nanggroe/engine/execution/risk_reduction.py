"""Authoritative proof that an order reduces, not opens, risk.

The rule lives in Rust (``C:/qna_rust/qna-reduction-py``); Python must not duplicate
it. When the native module is unavailable this module returns ``False`` for
every request: the caller's ``reduce_only`` flag is not evidence.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

_NATIVE = None
_NATIVE_LOADED = False

_MT5_POSITION_LONG = 0
_MT5_POSITION_SHORT = 1


def _load_native():
    global _NATIVE, _NATIVE_LOADED
    if _NATIVE_LOADED:
        return _NATIVE
    _NATIVE_LOADED = True
    try:
        import qna_reduction  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001 - absent native module is a deny
        _NATIVE = None
    else:
        _NATIVE = qna_reduction
    return _NATIVE


def _get(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _normalise_side(raw: Any) -> str:
    if raw is None:
        return "unknown"
    if isinstance(raw, bool):
        return "unknown"
    raw = getattr(raw, "value", raw)
    if isinstance(raw, bool):
        return "unknown"
    if isinstance(raw, int):
        if raw == _MT5_POSITION_LONG:
            return "long"
        if raw == _MT5_POSITION_SHORT:
            return "short"
        return "unknown"
    text = str(raw).strip().lower()
    if text in {"0", "buy", "long"}:
        return "long"
    if text in {"1", "sell", "short"}:
        return "short"
    return "unknown"


def _normalise_order_side(raw: Any) -> str:
    if isinstance(raw, int) and not isinstance(raw, bool):
        if raw == 0:
            return "buy"
        if raw == 1:
            return "sell"
    text = str(raw or "").strip().lower()
    if text in {"0", "buy", "long"}:
        return "buy"
    if text in {"1", "sell", "short"}:
        return "sell"
    return ""


def _position_triple(position: Any) -> tuple[str, str, float]:
    symbol = str(_get(position, "symbol", "") or "")
    side = _normalise_side(_get(position, "type", _get(position, "side")))
    quantity = _get(position, "volume", _get(position, "quantity", 0.0))
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        quantity = float("nan")
    return symbol, side, quantity


def native_available() -> bool:
    return _load_native() is not None


def reducing_position_ticket(
    order_side: Any,
    order_quantity: float,
    symbol: str,
    positions: Optional[Iterable[Any]],
) -> Optional[int]:
    """Return the broker ticket the verified close should target, if unique.

    Authority stays in :func:`verify_risk_reducing`; this only selects the
    ticket AFTER the reduction was proven. Two candidate positions on the same
    instrument make the target ambiguous, and an ambiguous ticket is omitted
    rather than guessed.
    """
    side = _normalise_order_side(order_side)
    if not side or positions is None:
        return None
    target_symbol = str(symbol or "").upper().split(".")[0]
    opposite = "short" if side == "buy" else "long"
    tickets: set[int] = set()
    for position in positions:
        pos_symbol, pos_side, pos_qty = _position_triple(position)
        if pos_symbol.upper().split(".")[0] != target_symbol:
            continue
        if pos_side != opposite or pos_qty <= 0:
            continue
        if pos_qty + 1e-9 < float(order_quantity):
            continue
        raw_ticket = _get(position, "ticket")
        try:
            tickets.add(int(raw_ticket))
        except (TypeError, ValueError):
            continue
    return tickets.pop() if len(tickets) == 1 else None


def verify_risk_reducing(
    order_side: Any,
    order_quantity: float,
    symbol: str,
    positions: Optional[Iterable[Any]],
) -> bool:
    """Ask Rust whether this order is a proven reduction of ``positions``.

    Unreadable input, an unknown side, a non-positive quantity, an empty book,
    a same-direction position, or an oversize "close" all deny.
    """
    native = _load_native()
    if native is None:
        return False
    side = _normalise_order_side(order_side)
    if not side or positions is None:
        return False
    try:
        triples = [_position_triple(p) for p in positions]
    except Exception:  # noqa: BLE001 - unreadable book is a deny
        return False
    try:
        return bool(native.verify_risk_reducing(side, float(order_quantity), str(symbol), triples))
    except Exception:  # noqa: BLE001 - bridge failure is a deny
        return False
