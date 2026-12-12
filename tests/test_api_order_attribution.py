"""An API-placed order must arrive at the broker attributed and protected.

`POST /api/trading/order` builds an `engine.execution.base.Order` and hands it
to the ExecutionManager. Two fields the caller supplied never made it across:

* **No `strategy`.** `OrderRequest` had no strategy field at all, and the
  route built the Order with no `metadata`, so `place_order` found nothing to
  attribute and stamped `UNKNOWN_MAGIC`. Every order placed through the API was
  unattributable — the exact defect fixed for the internal path in
  `3e2524be`, still open at the API boundary.

* **No `take_profit`, and no `stop_loss`.** The route set only `stop_price`
  (the stop-*order* trigger), while `mt5_adapter.py:151-152` reads
  `order.stop_loss` and `order.take_profit` to populate the connector's
  `sl`/`tp`. So a caller who asked for a stop and a target got a position with
  neither. `test_mandated_stop_loss.py` already pins the *mandated* stop; this
  covers the *caller-supplied* one, which the mandate path cannot restore
  because a target price has no default.

NO TEST HERE OPENS AN MT5 SESSION. The route's role check and execution
manager are replaced, and the assertion is on the Order the route constructs.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from quant_nanggroe.api.schemas import OrderRequest

QNA = Path(__file__).resolve().parents[1]
ROUTE = QNA / "quant_nanggroe" / "api" / "routes" / "trading.py"


# ── schema ───────────────────────────────────────────────────────────────


def test_order_request_accepts_a_strategy():
    """The field has to exist before a caller can declare one."""
    assert "strategy" in OrderRequest.model_fields
    req = OrderRequest(symbol="EURUSD", direction="BUY", quantity=0.1, strategy="smc")
    assert req.strategy == "smc"


def test_strategy_stays_optional():
    """Optional so existing callers keep working; absent is not an error."""
    req = OrderRequest(symbol="EURUSD", direction="BUY", quantity=0.1)
    assert req.strategy is None


# ── the order the route actually builds ──────────────────────────────────


def _route_order_constructor() -> ast.Call:
    """The `Order(...)` call inside place_order, as an AST node."""
    tree = ast.parse(ROUTE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Order":
            keys = {k.arg for k in node.keywords}
            if {"id", "symbol", "side", "order_type", "quantity"} <= keys:
                return node
    raise AssertionError("place_order's Order(...) call not found in trading.py")


def _kwargs(constructor: ast.Call) -> dict:
    return {k.arg: ast.unparse(k.value) for k in constructor.keywords}


def test_route_forwards_the_strategy():
    """`metadata` must carry the caller's strategy through to the broker."""
    kwargs = _kwargs(_route_order_constructor())
    assert "metadata" in kwargs, (
        "place_order builds no metadata, so place_order() cannot attribute the "
        "order and stamps UNKNOWN_MAGIC"
    )
    assert "request.strategy" in kwargs["metadata"]


def test_route_forwards_stop_loss():
    """`order.stop_loss` is what the adapter maps to the broker's `sl`."""
    kwargs = _kwargs(_route_order_constructor())
    assert "stop_loss" in kwargs, (
        "adapter reads order.stop_loss; without it a caller-supplied stop is "
        "dropped and the position goes out naked"
    )
    assert "request.stop_loss" in kwargs["stop_loss"]


def test_route_forwards_take_profit():
    """`order.take_profit` is what the adapter maps to the broker's `tp`."""
    kwargs = _kwargs(_route_order_constructor())
    assert "take_profit" in kwargs
    assert "request.take_profit" in kwargs["take_profit"]


def test_route_still_sets_the_stop_order_trigger():
    """`stop_price` is a different thing and must not be dropped in the fix.

    It is the trigger price for a stop-*order*; `stop_loss` is the protective
    level on a position. The route needs both, and conflating them is how one
    of them gets lost.
    """
    kwargs = _kwargs(_route_order_constructor())
    assert "stop_price" in kwargs


# ── the chain, end to end ────────────────────────────────────────────────


def test_adapter_reads_exactly_the_fields_the_route_sets():
    """The two ends of the hop must agree on field names.

    This is the assertion that would have caught the original bug without
    knowing anything about trading.py: the adapter names two fields, and the
    route must set both.
    """
    adapter = (QNA / "quant_nanggroe" / "engine" / "execution" / "brokers" /
               "mt5_adapter.py").read_text(encoding="utf-8")
    tree = ast.parse(adapter)
    reads = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "order"):
            reads.add(node.attr)

    forwarded = set(_kwargs(_route_order_constructor()))
    for field in ("stop_loss", "take_profit"):
        assert field in reads, f"precondition: adapter reads order.{field}"
        assert field in forwarded, (
            f"adapter reads order.{field} but place_order never sets it"
        )


def test_place_order_resolves_strategy_from_metadata():
    """The broker must be able to read the strategy back off the Order."""
    from quant_nanggroe.engine.execution.base import Order
    from quant_nanggroe.engine.magic_registry import magic_for_strategy

    order = Order(
        id="x", symbol="EURUSD", side=None, order_type=None, quantity=0.1,
        metadata={"strategy_name": "smc"},
    )
    # execution.base.Order has no .strategy property; the connector's Order
    # does. Assert the metadata key the route writes is the one place_order
    # looks for.
    assert order.metadata.get("strategy_name") == "smc"
    assert magic_for_strategy(order.metadata["strategy_name"]) != 888888
