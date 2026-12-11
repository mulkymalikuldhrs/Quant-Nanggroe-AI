"""Guards that were structurally present but could not fire.

Three "protection" mechanisms in the order path were inert, each for the same
reason: the code looked right and the comment asserted enforcement, but the
condition it depended on was never met.

1. `scan_and_close_conflicts` resolved the broker via
   `getattr(em, "_mt5_handle") / getattr(em, "_broker_handle")`.
   ExecutionManager defines neither; the real accessor is
   `get_mt5_connector()`. So the COT conflict exit returned [] on every call
   while positions were open.

2. The "constitutional" RiskManager gate in `execute_order` was wrapped in
   `if self._risk_manager is not None`, and the default is None. A bare
   `ExecutionManager()` — what the class docstring recommends — therefore
   traded with no daily-loss, weekly-loss, drawdown or VaR limit.

3. Seven `/api/trading/purified/*` routes imported a module that does not
   exist. Three of them caught the ImportError and returned HTTP 200 with
   {"status": "error"}; two read MetaTrader5 directly, bypassing every gate.
"""

from __future__ import annotations

import asyncio
import logging
import types

import pytest

from quant_nanggroe.engine.risk.cot_position_guard import scan_and_close_conflicts

# ── 1. COT conflict exit ────────────────────────────────────────────


class _FakeMT5:
    def __init__(self, positions=()):
        self._positions = list(positions)
        self.queried = False

    def positions_get(self):
        self.queried = True
        return self._positions


def _em_with(mt5):
    """An ExecutionManager stand-in exposing the accessor that actually exists."""

    class _EM:
        def get_mt5_connector(self):
            return mt5

    return _EM()


def test_cot_guard_reaches_positions_through_the_public_accessor():
    """The guard used to bail before calling positions_get on every run."""
    mt5 = _FakeMT5()
    em = _em_with(mt5)
    scan_and_close_conflicts(em)
    assert mt5.queried, (
        "COT guard never queried positions; the connection lookup it used "
        "does not exist on ExecutionManager"
    )


def test_cot_guard_never_depended_on_nonexistent_attributes():
    """Regression pin: those two attribute names are not on ExecutionManager."""
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    assert not hasattr(ExecutionManager, "_mt5_handle")
    assert not hasattr(ExecutionManager, "_broker_handle")
    assert hasattr(ExecutionManager, "get_mt5_connector")


def test_cot_guard_warns_when_it_cannot_see_positions(caplog):
    """"Closed nothing" and "never ran" are different facts. A guard that
    cannot see positions must say so loudly, not log at debug."""
    with caplog.at_level(logging.WARNING):
        out = scan_and_close_conflicts(types.SimpleNamespace())
    assert out == []
    assert any("COT guard" in r.getMessage() for r in caplog.records), (
        "an inoperable COT guard failed silently"
    )


def test_cot_guard_handles_a_none_manager():
    assert scan_and_close_conflicts(None) == []


# ── 2. The constitutional RiskManager gate ──────────────────────────


def test_execution_manager_blocks_when_no_risk_manager_is_attached():
    """A missing RiskManager must not read as 'no limits'."""
    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    assert em._risk_manager is None, (
        "the default must stay None so the fail-closed path is what runs"
    )

    audits: list[dict] = []
    em._record_audit = audits.append

    # Permit every earlier stage so execution reaches the constitutional gate.
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em._route_order = lambda order: "fake"

    class _PermissiveBroker:
        name = "fake"

        async def get_positions(self, symbol=None):
            return []

        async def get_account(self):
            return types.SimpleNamespace(balance=1000.0, equity=1000.0)

        async def submit_order(self, order):
            raise AssertionError(
                "the order reached the broker: the constitutional gate did "
                "not block it"
            )

    em.add_broker(_PermissiveBroker(), primary=True)

    order = Order(
        id="no-rm", symbol="EURUSD", side=OrderSide.BUY,
        order_type=OrderType.MARKET, quantity=0.01, price=1.0870,
    )
    out = asyncio.run(em.execute_order(order))

    assert out is None, "an order was returned with no RiskManager attached"
    assert any(a.get("reason") == "NO_RISK_MANAGER_ATTACHED" for a in audits), (
        f"expected a NO_RISK_MANAGER_ATTACHED audit entry, got {audits}"
    )


def test_builder_always_attaches_a_risk_manager():
    """The production constructor must be unaffected by the fail-closed change.

    build_execution_manager() raises unless a live MT5 account is present
    (REAL-ONLY mode), so this asserts the wiring in source rather than calling
    it, which would need a terminal.
    """
    import inspect

    from quant_nanggroe.engine.execution import builder

    src = inspect.getsource(builder.build_execution_manager)
    assert "set_risk_manager(" in src, (
        "builder no longer attaches a RiskManager; the fail-closed gate in "
        "execute_order would block every order"
    )
    assert "ExecutionManager()" in src


# ── 3. Routes that could never work ─────────────────────────────────


def test_purified_routes_are_gone():
    """They advertised a module that does not exist, three of them as HTTP 200."""
    from quant_nanggroe.api.routes import trading

    paths = {r.path for r in trading.router.routes}
    assert not [p for p in paths if "purified" in p], (
        f"/purified/* routes still mounted: "
        f"{sorted(p for p in paths if 'purified' in p)}"
    )


def test_purified_bridge_module_never_existed():
    """Documents the root cause: the import target is absent."""
    import importlib.util

    assert importlib.util.find_spec(
        "quant_nanggroe.engine_production_bridge_purified"
    ) is None, (
        "engine_production_bridge_purified now exists - if the purified "
        "engine is genuinely implemented, re-add the routes deliberately"
    )


def test_trading_loop_module_is_dead_and_cannot_even_import():
    """`/cycle` needs `engine.trading_loop.run_cycle`. That module imports
    `AutonomousAgent` from engine.agentic.autonomous, where the class is
    actually called `AutonomousPipeline`. So the module is unimportable, and
    the route's 501 is the correct answer rather than an implemented path.

    If someone renames the class, this test fails and the 501 should be
    revisited.
    """
    import importlib

    import pytest as _pytest

    from quant_nanggroe.engine.agentic import autonomous

    assert hasattr(autonomous, "AutonomousPipeline")
    assert not hasattr(autonomous, "AutonomousAgent"), (
        "autonomous.py now defines AutonomousAgent - engine/trading_loop may "
        "import again; re-check the 501 in POST /api/trading/cycle"
    )
    with _pytest.raises(ImportError):
        importlib.import_module("quant_nanggroe.engine.trading_loop")


def test_health_reports_execution_backend():
    """`get_execution_backend_status()` existed for this and was never called,
    so /health could read 'healthy' with no reachable broker."""
    import inspect

    from quant_nanggroe.api import app as app_mod

    src = inspect.getsource(app_mod)
    assert "get_execution_backend_status" in src, (
        "/health no longer consults the execution backend status"
    )
    assert "execution_backend" in src
