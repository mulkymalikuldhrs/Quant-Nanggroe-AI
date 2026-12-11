"""Fail-closed guards on the kill-switch API and the broker order route.

Three defects, each reproduced by reading the handler:

1. ``hasattr(state, "user_role") and ...`` is a fail-open idiom: when the
   attribute is ABSENT the ``and`` short-circuits to False and the whole
   condition is False, so the 403 is skipped. Any request that did not pass
   through AuthMiddleware reached the handler with no role check at all.

2. ``POST /kill-switch/activate`` caught every exception — including a failed
   activation — and returned HTTP 200 with a prose message. An operator (or
   script) that checked only the status code saw an acknowledged halt that
   never happened. On a kill switch, "activation failed" and "you are halted"
   must never look alike.

3. ``POST /api/brokers/{name}/order`` called ``exchange.place_order()``
   directly, bypassing ExecutionManager — and with it the kill switch, the
   cooldown and max-position guards, and RiskManager. It was blocked only
   because the route forwarded no strategy name, so the terminal permission
   gate saw ``strategy_name=None`` and refused. A check that passes because
   the input was empty is not a check.
"""

from __future__ import annotations

import ast
import json
import math
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENTS_PY = REPO_ROOT / "quant_nanggroe" / "api" / "routes" / "agents.py"
BROKERS_PY = REPO_ROOT / "quant_nanggroe" / "api" / "routes" / "brokers.py"


def _handler_source(path: Path, function_name: str) -> str:
    """Extract one function's source by AST, without importing the module.

    Importing ``quant_nanggroe.api.routes.*`` pulls in the FastAPI app and can
    open an MT5 session. These tests must never do that.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
            if node.name == function_name:
                return ast.get_source_segment(
                    path.read_text(encoding="utf-8"), node
                ) or ""
    raise AssertionError(f"{function_name} not found in {path}")


# ── 1 & 2: kill-switch route authorization ─────────────────────────────────



def _strip_comments(source: str) -> str:
    """Return executable source only, with comments and docstrings removed.

    A test that greps for a banned construct must not be defeated by a
    comment that explains why the construct was removed.
    """
    lines = []
    for line in source.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        lines.append(line.split("  #")[0] if "  #" in line else line)
    text = "\n".join(lines)
    # Drop the module/function docstring, which legitimately mentions the
    # old idiom by name when documenting the fix.
    return re.sub(r'"""(?:.|\n)*?"""', "", text)


@pytest.mark.parametrize(
    "handler", ["activate_kill_switch", "reset_kill_switch"]
)
def test_no_fail_open_hasattr_role_check_remains(handler):
    """The `hasattr(...) and role not in (...)` idiom must be gone.

    It evaluates to False — i.e. "authorized" — whenever the attribute is
    missing, which is precisely the unauthenticated case.
    """
    # Match real code only: strip comments and docstrings so an explanatory
    # comment that NAMES the old idiom does not fail the test.
    source = _strip_comments(_handler_source(AGENTS_PY, handler))
    assert "hasattr" not in source, (
        f"{handler} still uses a hasattr-based role check, which passes when "
        "the role attribute is absent"
    )



@pytest.mark.parametrize(
    "handler", ["activate_kill_switch", "reset_kill_switch"]
)
def test_kill_switch_handlers_use_the_fail_closed_helper(handler):
    source = _handler_source(AGENTS_PY, handler)
    assert "require_role" in source, (
        f"{handler} must gate through require_role(), which refuses a "
        "missing or non-UserRole value instead of passing it"
    )
    assert "ADMIN" in source, f"{handler} must still require the ADMIN role"


def test_failed_activation_raises_instead_of_returning_200():
    """A failed halt must never be reported as a successful one.

    The old handler caught every exception and returned the response_model
    with HTTP 200, so a caller checking only the status code could not tell
    "halted" from "the halt did not happen".
    """
    source = _handler_source(AGENTS_PY, "activate_kill_switch")
    assert "HTTPException" in source, (
        "a failed kill-switch activation must raise, not return a 200 body"
    )
    # The old shape: a bare return of the response model inside `except`.
    assert 'return KillSwitchStatusResponse(is_active=False, message=f"Failed' not in source, (
        "a failed activation is still being returned as a normal 200 response"
    )


def test_failed_reset_raises_instead_of_returning_200():
    source = _handler_source(AGENTS_PY, "reset_kill_switch")
    assert "HTTPException" in source
    assert 'return KillSwitchStatusResponse(is_active=True, message=f"Failed' not in source


# ── 3: the broker order route must go through ExecutionManager ────────────


def test_broker_order_route_does_not_call_exchange_directly():
    """The route must not reach the exchange without the guard pipeline.

    ``em._registrations[name].exchange.place_order(...)`` bypasses the kill
    switch, the guards, and RiskManager. It must go through
    ``em.execute_order``, which applies all of them.
    """
    source = _handler_source(BROKERS_PY, "place_order")
    assert ".exchange.place_order(" not in source, (
        "the broker order route still calls the exchange directly, bypassing "
        "ExecutionManager and therefore the kill switch and RiskManager"
    )
    assert "execute_order" in source, (
        "the route must route orders through ExecutionManager.execute_order"
    )


def test_broker_order_route_rejects_an_unmeasurable_exposure():
    """An order with no price has no measurable exposure and must be refused.

    A MARKET order legitimately arrives without a price, and every size-based
    check divides notional by equity — so a price-less ticket reports zero
    exposure and passes the leverage, concentration and per-trade-risk checks
    together. The refusal is the point, not the price requirement itself.
    """
    source = _handler_source(BROKERS_PY, "place_order")
    assert "price is None" in source or "price is required" in source, (
        "the route must refuse an order whose exposure cannot be measured"
    )


def test_broker_order_route_reports_a_veto_distinctly():
    """execute_order returns None on veto; that is not a successful order."""
    source = _handler_source(BROKERS_PY, "place_order")
    assert "if fill is None" in source, (
        "a None fill means a guard vetoed the order; it must not be returned "
        "as a successful order"
    )
    assert "403" in source


# ── 4: the hedge-fund modules must read the shared kill-switch state ───────


@pytest.mark.parametrize(
    "relative_path",
    [
        "quant_nanggroe/hedge_fund/execution/orders.py",
        "quant_nanggroe/hedge_fund/multipair.py",
    ],
)
def test_hedge_fund_modules_converge_on_the_shared_kill_switch(relative_path):
    """A private KillSwitch() reads no state file, so a live halt is invisible.

    Both modules gated on ``KillSwitch().can_trade()`` without first calling
    ``configure_kill_switch_file()``. With an ACTIVE level_3 halt on disk those
    instances reported ``can_trade() == True`` and the order proceeded.
    """
    source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
    assert "configure_kill_switch_file()" in source, (
        f"{relative_path} builds a private KillSwitch() that never reads the "
        "shared state file, so an active cross-process halt is invisible there"
    )


def test_private_kill_switch_would_ignore_a_live_halt():
    """Prove the premise: an unconfigured KillSwitch cannot see a halt.

    If this ever stops being true the wiring above becomes belt-and-braces
    rather than required, and this test says so instead of passing vacuously.
    """
    import os
    import tempfile

    os.environ.pop("QNA_KILL_SWITCH_STATE_FILE", None)
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitch,
        configure_kill_switch_file,
    )

    assert KillSwitch().can_trade() is True, (
        "an unconfigured KillSwitch is expected to report tradable"
    )

    handle = tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False, encoding="utf-8"
    )
    with handle as fh:
        json.dump(
            {
                "status": "active",
                "current_level": "level_3",
                "activated_at": "2026-09-30T22:29:34+00:00",
                "reason": "test",
            },
            fh,
        )
    path = handle.name

    previous = os.environ.get("QNA_KILL_SWITCH_STATE_FILE")
    try:
        configure_kill_switch_file(path)
        assert KillSwitch().can_trade() is False, (
            "a configured KillSwitch MUST refuse to trade when the shared "
            "state file records an active halt"
        )
    finally:
        if previous is None:
            os.environ.pop("QNA_KILL_SWITCH_STATE_FILE", None)
        else:
            os.environ["QNA_KILL_SWITCH_STATE_FILE"] = previous


# ── 5: the live MT5 bridge path must be gated before the broker call ───────

def _source_function(path: Path, function_name: str) -> str:
    """Return one function's source without importing broker-facing modules."""
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == function_name:
                return ast.get_source_segment(text, node) or ""
    raise AssertionError(f"function not found: {function_name} in {path}")


def test_live_mt5_order_path_uses_canonical_execution_manager():
    """The bridge must delegate to the manager, never send directly to MT5."""
    bridge_path = REPO_ROOT / "quant_nanggroe" / "engine_production_bridge.py"
    source = _source_function(bridge_path, "_execute_signal_inner")
    init_source = _source_function(bridge_path, "_lazy_init")

    assert "await self._exec_mgr.execute_order(order)" in source
    assert "build_execution_manager(allow_live=True)" in init_source
    assert "self._mt5.place_order" not in source
    assert "MT5Broker()" not in init_source


def test_the_gates_run_before_the_broker_call():
    """The canonical manager must complete its guards before the broker call.

    Historical note (T19.3): broker ROUTING (`_route_order`) was hoisted above
    the guard pipeline on purpose — routing is pure in-memory broker selection
    with no broker I/O, and account-scoped risk state needs the resolved
    account identity before the F14 read. The safety property that matters is
    that no ORDER reaches a broker (`broker.submit_order`) before every guard,
    the kill-switch gate and the RiskManager verdict have passed. This test
    asserts that end-to-end ordering on the source.
    """
    manager_path = REPO_ROOT / "quant_nanggroe" / "engine" / "execution" / "manager.py"
    source = _source_function(manager_path, "execute_order")

    guards_at = source.find("self._run_guards(order,")
    if guards_at == -1:
        guards_at = source.find("self._run_guards(order)")
    submit_at = source.find("await broker.submit_order(order)")
    assert guards_at != -1, "ExecutionManager must run the configured guard pipeline"
    assert submit_at != -1, "ExecutionManager must submit through the broker adapter"
    assert guards_at < submit_at, (
        "no order may reach the broker before the guard pipeline has allowed it"
    )

    # The kill-switch gate and the RiskManager verdict also run between the
    # guards and submission — a routed broker must never see an order that
    # either would have blocked.
    ks_gate_at = source.find("if not kill_switch.can_trade():")
    assert guards_at < ks_gate_at < submit_at, (
        "the kill-switch gate must run after the guards and before submission"
    )


def test_execution_manager_refreshes_market_price_and_contract_size_before_risk():
    manager_path = REPO_ROOT / "quant_nanggroe" / "engine" / "execution" / "manager.py"
    source = _source_function(manager_path, "execute_order")

    assert "get_current_price" in source
    assert "get_contract_size" in source
    assert 'order.metadata["contract_size"] = contract_size' in source
    assert "contract_size=contract_size" in source


def test_a_failed_risk_check_blocks_rather_than_raising_through():
    """A guard veto returns no Fill; the bridge represents it as rejected."""
    manager_path = REPO_ROOT / "quant_nanggroe" / "engine" / "execution" / "manager.py"
    bridge_path = REPO_ROOT / "quant_nanggroe" / "engine_production_bridge.py"
    manager_source = _source_function(manager_path, "execute_order")
    bridge_source = _source_function(bridge_path, "_execute_signal_inner")

    assert "if not guard_result.allowed" in manager_source
    assert "return None" in manager_source
    assert "if fill is None" in bridge_source
    assert '"executed": False' in bridge_source
    assert '"status": "rejected"' in bridge_source
