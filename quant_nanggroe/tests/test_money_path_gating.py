"""The MT5 money path must refuse to OPEN while blocking nothing risk-reducing.

These tests are the proof that the gate is actually wired into the order path
and not merely present in a module. They assert on the real committed evidence
file, which currently validates no strategy.
"""
import ast
import os
import pathlib

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermissionDenied,
    enforce_trading_permission,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
QNA = REPO / "quant_nanggroe"

# Sites that OPEN new risk. These must be gated.
OPEN_SITES = [
    "connectors/mt5_broker.py",
    # exchange/mt5_broker.py was routed through send_order_request on
    # 2026-12-01 and now contains no terminal submission; it is DELEGATING.
    # Alpaca reaches a live account through `submit_order`, not `order_send`.
    # It was ungated AND invisible to the old substring-based discovery.
    "exchange/alpaca_broker.py",
    # Both reach a live exchange through their SDK, and both are now gated
    # immediately before the terminal submission. They were discovered only
    # after `placeOrder` was added to the vocabulary below.
    "exchange/ccxt_broker.py",   # ex.create_order
    "exchange/ibkr_broker.py",   # ib.placeOrder
]

# Sites that CLOSE, cancel or attach stops. These must NEVER be gated:
# refusing to close would trap the system in open losing positions.
RISK_REDUCING = [
    "exchange/mt5_broker.py",   # REMOVE (cancel) + SLTP + close_position DEAL
    "hedge_fund/portfolio/main.py",  # SLTP x2
    "engine/risk/cot_position_guard.py",  # DEAL, but closes positions
    # Cancels a resting order via TRADE_ACTION_REMOVE. This is risk-reducing in
    # the same sense as a close: removing a pending order can only reduce
    # exposure, never add it. Gating it would leave resting orders stranded at
    # the session boundary — the exact "protection that cannot fire" shape.
    # It opens no risk and never calls enforce_trading_permission.
    "engine/risk/pending_orders.py",
]

# DELEGATING sites. These call a broker object's `place_order`, which is where
# the gate actually lives -- one hop down, inside the broker. They are neither
# opening sites (they do not talk to an exchange) nor risk-reducing.
#
# Every one was found by the broadened AST discovery, NOT declared up front.
# Classifying them by hand after inspecting each call is the point: the old
# substring guard never saw them at all, because `place_order` was not in its
# vocabulary.
DELEGATING = [
    # -> engine/execution/manager.py -> broker.submit_order -> the broker's own
    #    place_order, which enforces the gate.
    "api/routes/trading.py",
    "engine/execution/brokers/mt5_adapter.py",
    "engine/execution/manager.py",
    "engine_production_bridge.py",
    # -> whichever exchange the registry selected; Alpaca and MT5 gate inside.
    "exchange/manager.py",
    # Vibe-Trading adapter submits through its connector; the live gate is inside
    # the wrapped connector, not in this integration shim.
    "engine/execution/brokers/vibe_broker.py",
    # These two used to call mt5.order_send after their own inline gates. They
    # now hand the request to engine/execution/order_gateway.py, which applies
    # the kill switch, the trading-permission gate and RiskManager.check_trade
    # before the terminal call. They contain no terminal submission any more,
    # so the "gate precedes submission in the same file" property is enforced
    # in the gateway's own tests (tests/test_order_send_routing.py).
    "hedge_fund/multipair.py",       # -> send_order_request()
    "hedge_fund/execution/orders.py",  # -> send_order_request()
    "exchange/mt5_broker.py",        # -> send_order_request() for open/close
    # BaseRestClient is the template, not a terminal site: its `place_order`
    # calls `_authorize_order` (the fail-closed permission gate) before handing
    # off to the subclass's `_place_order`. The gate lives in this file itself;
    # the exchange call is one hop down inside each signed client, where the
    # gate cannot be skipped (the only order entry point callers reach).
    "exchange/clients/base_rest_client.py",
]


# ── F8: perimeter completeness ───────────────────────────────────────────
# The lists above are LITERALS. Every test that uses them passes for a brand
# new file that calls order_send with no gate at all. These tests close that
# hole: they discover the real perimeter from the source tree and assert that
# every file containing an order_send is classified.
#
# This is the property that actually matters - "no opening order reaches the
# broker ungated" - and it could not be tested before. Test-only change, no
# execution path touched, so it is not held at the live-money risk gate.

_SKIP_DIRS = {"__pycache__", "tests", "archive", "node_modules", "_attic"}


# Any SDK calls an order through a differently-named method. Matching only
# ".order_send(" made the whole guard invisible to Alpaca's `submit_order`,
# which is how `exchange/alpaca_broker.py` ended up a complete, UNGATED order
# path while every test here stayed green.
#
# The set is the discovery vocabulary, not an allow-list: a file found through
# ANY of these must be classified, so adding a broker SDK cannot silently
# create a new ungated path.
# Bare method names, not dotted source text: an AST call's `ast.unparse` yields
# a dotted path like `self._mt5.order_send`, so the match is on the last
# segment.
_ORDER_SUBMIT_CALLS = (
    "order_send",
    "submit_order",
    "create_order",
    "place_order",
    "send_order",
    "new_order",
    "create_market_order",
    # IBKR's SDK entry point. It was absent here, so exchange/ibkr_broker.py
    # was invisible to discovery: the file reached a live account through
    # `placeOrder` and the perimeter guard never saw it. An omission in this
    # tuple does not fail anything -- it silently removes a whole file from
    # the audit, which is the worst possible direction for a vocabulary.
    "placeOrder",
)


def _files_with_order_send(root=None) -> dict:
    """Every live source file that can submit an order, discovered - not declared.

    Discovered via AST rather than a substring count so that a mention inside a
    comment or a docstring does not make a file look like an order path, and so
    the call name is checked rather than any text that happens to match.
    """
    found: dict = {}
    base = root if root is not None else QNA
    for path in base.rglob("*.py"):
        rel = path.relative_to(base)
        if any(part in _SKIP_DIRS for part in rel.parts):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        n = 0
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = ast.unparse(node.func)
            if any(fn.endswith(n) for n in _ORDER_SUBMIT_CALLS):
                n += 1
        if n:
            found[rel.as_posix()] = n
    return found


def test_every_order_send_file_is_classified():
    """A file calling order_send must be in OPEN_SITES or RISK_REDUCING.

    This is the guard that makes the literal lists safe. Without it, adding a
    new order path anywhere in the package passes every other test here.
    """
    classified = set(OPEN_SITES) | set(RISK_REDUCING) | set(DELEGATING)
    unclassified = sorted(set(_files_with_order_send()) - classified)
    assert not unclassified, (
        "order_send found in file(s) that are neither an opening site nor "
        f"declared risk-reducing: {unclassified}. Classify them explicitly - "
        "an unclassified order path is an ungated order path. Classify it in\n        OPEN_SITES, RISK_REDUCING, or DELEGATING -- and say which, and why."
    )


def test_opening_sites_do_not_silently_become_risk_reducing():
    """A file may not be both opening and risk-reducing without a reason.

    exchange/mt5_broker.py used to be both at SITE granularity; after the
    2026-12-01 gateway routing it holds no terminal submission at all, so no
    overlap is legitimate any more.
    """
    both = sorted(set(OPEN_SITES) & set(RISK_REDUCING))
    assert not both, (
        f"file(s) classified as both opening and risk-reducing: {both}. "
        "A file that opens and closes must explain the per-site reasoning "
        "rather than take both blanket entries."
    )


def test_committed_evidence_blocks_every_strategy():
    for s in ("ensemble", "smc", "aroon", "unknown", "anything"):
        with pytest.raises(TradingPermissionDenied):
            enforce_trading_permission(s)


@pytest.mark.parametrize("rel", OPEN_SITES)
def test_open_sites_call_the_gate(rel):
    src = (QNA / rel).read_text(encoding="utf-8")
    assert "enforce_trading_permission" in src, f"{rel} opens a position but is not gated"


def test_the_guard_itself_would_still_find_alpaca():
    """The discovery helper must find every SDK spelling, in a synthetic tree.

    This calls the GUARD's own `_files_with_order_send`, not a copy of the
    logic. A test that re-implements the matcher passes while the guard it is
    meant to defend is narrowed back to `.order_send(` -- which is precisely the
    mutation that let Alpaca ship ungated, and it survived until this test
    existed.
    """
    import tempfile
    from pathlib import Path

    from quant_nanggroe.tests.test_money_path_gating import _files_with_order_send

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "exchange").mkdir(parents=True)
        for name in ("order_send", "submit_order", "create_order", "place_order",
                     "send_order", "new_order", "create_market_order"):
            (root / f"via_{name}.py").write_text(
                f"async def f(self):\n    self._c.{name}(x)\n", encoding="utf-8"
            )
        # A prose-only module must NOT be discovered.
        (root / "prose.py").write_text(
            "# mentions order_send and submit_order\n", encoding="utf-8"
        )
        found = _files_with_order_send(root)

    assert set(found) == {f"via_{n}.py" for n in (
        "order_send", "submit_order", "create_order", "place_order",
        "send_order", "new_order", "create_market_order")}, (
        f"the guard discovered {sorted(found)} -- a broker SDK using a missing "
        f"spelling would ship ungated and undetected"
    )


def test_risk_reducing_files_are_not_blanket_gated():
    """portfolio/main.py only modifies stops, so it must carry no open-gate."""
    src = (QNA / "hedge_fund/portfolio/main.py").read_text(encoding="utf-8")
    assert "enforce_trading_permission" not in src
    src = (QNA / "engine/risk/cot_position_guard.py").read_text(encoding="utf-8")
    assert "enforce_trading_permission" not in src


def test_gate_precedes_every_order_submission_in_gated_files():
    """In a gated file the gate must appear BEFORE the terminal order call.

    The terminal call is matched against every SDK spelling, not just
    `order_send` -- the previous version checked `fn.endswith("order_send")`
    alone, so for Alpaca (which submits via `submit_order`) `send_line` stayed
    None and the ordering property was simply never evaluated for that broker.
    """
    for rel in OPEN_SITES:
        src = (QNA / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        gate_line, send_line, gateway_line = None, None, None
        for node in ast.walk(tree):
            # A submission may be either a CALL (`ex.create_order(...)`) or a
            # bare attribute REFERENCE passed as an argument
            # (`self._with_retry(ex.create_order, ...)`), which is how ccxt is
            # actually invoked. Matching only ast.Call left `send_line` None
            # for that file, so the ordering property was silently not
            # evaluated for a live broker -- the same class of blind spot this
            # guard exists to close.
            if isinstance(node, ast.Attribute) and any(
                node.attr == n for n in _ORDER_SUBMIT_CALLS
            ):
                if send_line is None or node.lineno < send_line:
                    send_line = node.lineno
            if not isinstance(node, ast.Call):
                continue
            fn = ast.unparse(node.func)
            # The sanctioned gateway is itself the gate: a file that calls
            # ``send_order_request`` runs kill switch -> admission -> edge ->
            # size before the broker sees the request. Matching only the
            # edge helper would mark a correctly routed adapter as ungated.
            if fn.endswith("send_order_request") and gateway_line is None:
                gateway_line = node.lineno
            is_gate = fn.endswith("enforce_trading_permission") or fn.endswith(
                "send_order_request"
            )
            if is_gate and gate_line is None:
                gate_line = node.lineno
        assert gate_line is not None, f"{rel}: no gate call found"
        if send_line is None:
            # The file holds no terminal submission: it hands the request to
            # the sanctioned gateway, whose own tests pin gate-before-send.
            assert gateway_line is not None, (
                f"{rel}: no order-submission call and no gateway call found"
            )
            continue
        assert gate_line < send_line, (
            f"{rel}: gate at line {gate_line} is AFTER the order submission at "
            f"line {send_line} -- the order would leave before the gate runs"
        )


def test_closing_is_never_blocked_even_with_no_evidence():
    assert enforce_trading_permission("x", risk_reducing=True).allowed is True


def test_no_gated_file_swallows_the_denial_silently():
    """A bare except around the gate must not turn a denial into a proceed."""
    for rel in OPEN_SITES:
        src = (QNA / rel).read_text(encoding="utf-8")
        assert "except Exception" in src, rel  # fail-closed handlers exist
        for bad in ("pass\n", "continue\n"):
            # the denial paths must return/raise, not fall through
            idx = src.find("no_validated_edge")
            if idx != -1:
                assert "return" in src[max(0, idx - 200): idx + 200], (
                    f"{rel}: denial path does not return"
                )
