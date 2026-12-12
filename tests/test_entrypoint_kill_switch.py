"""Operator-reachable entry points must not bypass the safety gates.

Four defects, each verified by reading before the fix:

1. `scripts/qna_autonomous_cycle.py:295` called
   `em._brokers[primary].submit_order(order)` — into the ExecutionManager's
   private broker dict, around the manager. Kill-switch enforcement lives in
   `ExecutionManager.execute_order` (`engine/execution/manager.py:363-392`),
   so it never ran for this script's orders. An engaged kill switch was
   reported as active in the API while this script kept buying.

2. The same script `os.environ.setdefault("QNA_LIVE_TRADING", "1")`. When the
   operator had configured nothing, the script selected LIVE itself — real
   capital, no operator decision anywhere in the chain.

3. `QNA_DIR` was a hardcoded literal naming a different (near-empty) tree, so
   the script's `sys.path` did not point at the repo it ships in.

4. `mt5_adapter.submit_order` wrapped everything in a bare
   `except Exception`, turning `TradingPermissionDenied` (a `PermissionError`
   subclass) into `REJECTED` + `error_code="EXCEPTION"` — indistinguishable
   from the broker refusing the order.

No test here opens an MT5 session or sends an order: every broker is a stub
and the permission gate is driven through the real adapter.
"""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import pathlib
import sys
import types

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "qna_autonomous_cycle.py"


# ── fixtures / helpers ──────────────────────────────────────────────────


@pytest.fixture
def cycle_module():
    """Load the cycle script as a module without running a cycle.

    Import is inert: it only defines functions and reads MT5_PASSWORD from the
    environment. Nothing here connects to MT5 or touches the network.
    """
    spec = importlib.util.spec_from_file_location("qna_cycle_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _PermissiveKillSwitch:
    """A kill switch that permits trading, so the kill-switch block is the
    only thing under test."""

    current_level = types.SimpleNamespace(value="NONE")

    def check_auto_activate(self, **kw):
        return None

    def can_trade(self):
        return True

    def check_warning(self, **kw):
        return None

    def status(self):
        return {"status": "inactive"}


class _EngagedKillSwitch(_PermissiveKillSwitch):
    """LEVEL_1 engaged: new positions must be blocked."""

    current_level = types.SimpleNamespace(value="LEVEL_1")
    is_active = True

    def can_trade(self):
        return False

    def status(self):
        return {"status": "active"}


class _RejectingBroker:
    """Minimal `Broker` stand-in.

    Records the order it was handed and returns a FILLED order, so a clear
    kill switch produces a real fill. An order arriving here while the kill
    switch is engaged is exactly the bug under test.
    """

    name = "fake"
    is_connected = True
    submitted: list = []

    async def get_positions(self, symbol=None):
        return []

    async def get_account(self):
        return types.SimpleNamespace(
            balance=10000.0, equity=10000.0,
            margin_available=10000.0, buying_power=10000.0,
        )

    async def submit_order(self, order):
        from quant_nanggroe.engine.execution.base import OrderStatus

        _RejectingBroker.submitted.append(order.id)
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


def _manager_with(kill_switch):
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em._record_audit = lambda entry: None  # keep the JSONL writer out of the test
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em._route_order = lambda order: "fake"
    em.set_kill_switch(kill_switch)
    # A RiskManager must be attached or execution stops earlier at the
    # constitutional gate (NO_RISK_MANAGER_ATTACHED), which would mask the
    # kill switch we are trying to observe.
    em.set_risk_manager(types.SimpleNamespace(state=types.SimpleNamespace(peak_equity=0.0)))
    em._risk_manager = types.SimpleNamespace(
        state=types.SimpleNamespace(peak_equity=0.0, daily_pnl=0.0, weekly_pnl=0.0,
                                    current_equity=0.0),
        check_trade=lambda **kw: {"verdict": "APPROVED"},
        check_total_concentration=lambda book, portfolio_value: {
            "verdict": "APPROVED"
        },
        drawdown_monitor=types.SimpleNamespace(update=lambda eq: None),
    )
    em.add_broker(_RejectingBroker(), primary=True)
    return em


def _order():
    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType

    return Order(
        id="entrypoint-test",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.0870,
    )


# ── 1. the kill switch applies to this entry point ──────────────────────


def test_cycle_script_routes_orders_through_the_execution_manager(cycle_module):
    """Regression: the script called the broker adapter directly.

    `em.execute_order` is the ONLY path that consults `self._kill_switch.can_trade()`
    (manager.py:363-392). Reaching into `em._brokers[primary]` skips it, so a
    tripped kill switch has no effect on this script's orders. Any direct
    `submit_order` on a broker handle is a bypass.
    """
    source = SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(source)

    bypasses = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "submit_order"
        # em._brokers[primary].submit_order / broker.submit_order — anything
        # that is NOT em.execute_order.
        and not (
            isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "execute_order"
        )
    ]
    assert not bypasses, (
        "scripts/qna_autonomous_cycle.py calls broker.submit_order directly at "
        f"lines {[n.lineno for n in bypasses]}; orders must go through "
        "em.execute_order so the kill switch is enforced"
    )


def test_cycle_script_submits_via_execute_order(cycle_module):
    """The order must actually be dispatched through the manager."""
    source = SCRIPT.read_text(encoding="utf-8")
    assert "em.execute_order(" in source, (
        "the cycle script no longer submits through ExecutionManager.execute_order"
    )


def test_an_engaged_kill_switch_blocks_an_order_from_this_entry_point(cycle_module):
    """Behavioural half of finding 1.

    Drive the real `ExecutionManager.execute_order` with an ENGAGED kill
    switch — the exact state the cycle script would face mid-crash — and
    assert no fill is produced and the broker is never touched.
    """
    em = _manager_with(_EngagedKillSwitch())
    audits: list[dict] = []
    em._record_audit = audits.append
    _RejectingBroker.submitted = []

    result = asyncio.run(em.execute_order(_order()))

    assert result is None, (
        "an engaged kill switch returned a fill — the order was not blocked"
    )
    assert _RejectingBroker.submitted == [], (
        "the order reached the broker while the kill switch was engaged"
    )
    assert any(a.get("action") == "KILL_SWITCH_BLOCKED" for a in audits), (
        f"expected a KILL_SWITCH_BLOCKED audit entry, got {audits}"
    )


def test_a_clear_kill_switch_permits_the_same_order(cycle_module):
    """Control: the block above is the kill switch acting, not a stub that
    blocks everything. With a clear switch the order reaches the broker."""
    em = _manager_with(_PermissiveKillSwitch())
    _RejectingBroker.submitted = []

    result = asyncio.run(em.execute_order(_order()))

    assert _RejectingBroker.submitted == ["entrypoint-test"], (
        "a clear kill switch blocked an order it should have allowed — "
        "the previous test is not proving what it claims"
    )
    assert result is not None, "a permitted order produced no fill"


def test_a_missing_kill_switch_blocks_new_exposure(cycle_module):
    """A missing safety authority is a veto, never an implicit clear state."""
    em = _manager_with(None)
    audits: list[dict] = []
    em._record_audit = audits.append
    _RejectingBroker.submitted = []

    result = asyncio.run(em.execute_order(_order()))

    assert result is None, "an order was accepted without a kill switch"
    assert _RejectingBroker.submitted == [], "an order reached the broker without a kill switch"
    assert any(a.get("action") == "KILL_SWITCH_UNAVAILABLE" for a in audits), audits


# ── 2. the script cannot silently select live trading ───────────────────


def test_cycle_script_does_not_default_to_live_trading(monkeypatch, cycle_module):
    """Regression: `os.environ.setdefault("QNA_LIVE_TRADING", "1")`.

    `setdefault` means "if the operator never said otherwise, assume live" —
    a maintenance script electing itself into real capital. Running the cycle
    with NO live variables set must refuse to trade and must not write the
    variables itself.
    """
    monkeypatch.delenv("QNA_LIVE_TRADING", raising=False)
    monkeypatch.delenv("QNA_MT5_LIVE", raising=False)
    # A cycle with no MT5 must bail out at the gate above the build step,
    # not proceed to wire a live broker.
    monkeypatch.setattr(cycle_module, "SYMBOLS", [])

    exit_code = cycle_module.run_cycle()

    assert "QNA_LIVE_TRADING" not in __import__("os").environ, (
        "the cycle script enabled QNA_LIVE_TRADING on its own"
    )
    assert "QNA_MT5_LIVE" not in __import__("os").environ, (
        "the cycle script enabled QNA_MT5_LIVE on its own"
    )
    assert exit_code != 0, (
        "the cycle reported success with no operator live choice — "
        "an absent permission must never read as a completed cycle"
    )


def test_cycle_script_source_contains_no_setdefault_to_live():
    """Static counterpart: the self-selecting opt-in must not reappear.

    Walks the AST rather than the raw text so the comments explaining *why*
    the old setdefault was dangerous are not mistaken for live code.
    """
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    offenders = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "setdefault"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and (node.args[0].value in ("QNA_LIVE_TRADING", "QNA_MT5_LIVE"))
    ]
    assert not offenders, (
        "the cycle script re-introduces a live-trading default at lines "
        f"{offenders} — an unset flag must mean 'not permitted'"
    )


def test_cycle_script_honours_an_explicit_operator_opt_in(monkeypatch, cycle_module):
    """The gate must not be a blanket "never live" — an operator who sets the
    flag explicitly gets past the consent check (and then still faces
    LiveModeGuard, which is fail-closed on its own)."""
    monkeypatch.setenv("QNA_LIVE_TRADING", "1")
    monkeypatch.setattr(cycle_module, "SYMBOLS", [])

    # We only assert the consent gate is not what stops us: build_execution_manager
    # is monkeypatched to a stub whose primary broker is not "mt5", so the cycle
    # returns 1 at the paper-fallback check — after the consent gate passed.
    seen: dict = {}

    class _StubEM:
        _brokers = {}
        _primary_broker = "paper"
        _risk_manager = None

        def __repr__(self):
            return "<stub>"

    def _fake_build(allow_live=None):
        seen["allow_live"] = allow_live
        return _StubEM()

    import quant_nanggroe.engine.execution.builder as builder

    monkeypatch.setattr(builder, "build_execution_manager", _fake_build)

    exit_code = cycle_module.run_cycle()

    assert seen.get("allow_live") is True, (
        "an explicit QNA_LIVE_TRADING=1 did not enable the live build"
    )
    assert exit_code == 1, (
        "the stub run should have stopped at the paper-fallback check, "
        f"not earlier (exit={exit_code})"
    )


# ── 3. the decoy repo path is gone ─────────────────────────────────────


def test_repo_path_is_derived_from_the_script_location():
    """Regression: a hardcoded drive-letter literal pointed at a different tree.

    The script resolved its imports against a repo it was not part of. The
    path must be anchored to this file, matching trading_permission.py:77
    and kill_switch.py:116.
    """
    source = SCRIPT.read_text(encoding="utf-8")
    bad_prefix = "QNA_DIR = r" + '"' + "D" + ":"
    assert bad_prefix not in source, (
        "QNA_DIR is a hardcoded absolute path again — derive it from __file__"
    )

    spec = importlib.util.spec_from_file_location("qac_path", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert pathlib.Path(module.QNA_DIR).resolve() == REPO.resolve(), (
        f"QNA_DIR resolved to {module.QNA_DIR!r}, not the repo root {REPO}"
    )


# ── 4. a constitutional denial is unmistakable at the adapter ───────────


def _denying_broker():
    """The real MT5 adapter over a connector that raises the REAL denial.

    Mirrors connectors/mt5_broker.py:255, which calls
    enforce_trading_permission before `order_send` — so the adapter is where
    the exception is actually raised.
    """
    from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker

    class _FakeMT5:
        """Minimal connected connector surface for the adapter."""

        connected = True

        def get_account_info(self):
            return types.SimpleNamespace(balance=10000.0, equity=10000.0)

        def get_balance(self):
            return 10000.0

        def get_positions(self):
            return []

        def get_current_price(self, symbol, side):
            # The adapter delegates to this; without it the manager's live-quote
            # guard vetoes with LIVE_PRICE_UNAVAILABLE before the permission
            # gate is reached, which would mask the denial under test.
            return 1.10

        def get_contract_size(self, symbol):
            return 100_000.0

        def place_order(self, order):
            from quant_nanggroe.engine.risk.trading_permission import (
                TradingPermissionDenied,
            )

            raise TradingPermissionDenied("NO_STRATEGY_VALIDATED", "ensemble")

    return MT5ExecutionBroker(_FakeMT5())


def test_permission_denial_is_not_flattened_into_a_broker_rejection():
    """Regression: the bare `except Exception` at mt5_adapter.py:191.

    `TradingPermissionDenied` is a `PermissionError`. Swallowing it into
    REJECTED + error_code="EXCEPTION" made a constitutional refusal
    indistinguishable from a broker rejection — the operator cannot tell "the
    repo's safety mechanism said no" from "the broker said no".
    """
    from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied

    broker = _denying_broker()
    order = _order()

    # The denial must be distinguishable: either it propagates as its own
    # exception type, or the returned order carries a dedicated error_code.
    try:
        result = asyncio.run(broker.submit_order(order))
    except TradingPermissionDenied:
        # Propagated — unmistakable. Acceptable per the fix contract.
        return
    except Exception as exc:  # noqa: BLE001 — any OTHER type is a laundering
        pytest.fail(
            f"the denial surfaced as {type(exc).__name__}: {exc} — it must "
            "not be re-wrapped as a generic failure"
        )

    error_code = result.metadata.get("error_code")
    assert error_code == "TRADING_PERMISSION_DENIED", (
        f"a constitutional denial returned error_code={error_code!r}; it must "
        "be distinct from EXCEPTION/REJECTED so it cannot be mistaken for a "
        "broker rejection"
    )


def test_the_manager_records_the_denial_distinctly_for_its_consumers():
    """Consumer check: does anything DOWNSTREAM flatten the distinction?

    `ExecutionManager.execute_order` catches whatever `broker.submit_order`
    raises (manager.py:540-548) and returns None, recording
    `error_type=type(exc).__name__`. The API route
    (api/routes/trading.py:195-217) recovers the true cause by scanning for
    `error_type == "TradingPermissionDenied"` and turns it into a 403.

    So the re-raise is only useful if the ORIGINAL exception type survives to
    the manager. This drives the real adapter through the real manager and
    asserts the audit entry the API depends on is actually produced.
    """
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    audits: list[dict] = []
    em._record_audit = audits.append
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    # A RiskManager must be attached or execution stops earlier at the
    # constitutional gate (NO_RISK_MANAGER_ATTACHED), never reaching the
    # permission gate we are trying to observe. This one approves.
    em._risk_manager = types.SimpleNamespace(
        state=types.SimpleNamespace(peak_equity=0.0, daily_pnl=0.0, weekly_pnl=0.0,
                                    current_equity=0.0),
        check_trade=lambda **kw: {"verdict": "APPROVED"},
        check_total_concentration=lambda book, portfolio_value: {
            "verdict": "APPROVED"
        },
        drawdown_monitor=types.SimpleNamespace(update=lambda eq: None),
    )
    em.set_kill_switch(_PermissiveKillSwitch())
    em.add_broker(_denying_broker(), primary=True)

    result = asyncio.run(em.execute_order(_order()))

    assert result is None, "a denied order produced a fill"
    denials = [
        a for a in audits
        if a.get("action") == "EXECUTION_FAILED"
        and a.get("error_type") == "TradingPermissionDenied"
    ]
    assert denials, (
        "the manager swallowed the denial without recording "
        "error_type='TradingPermissionDenied'; api/routes/trading.py:214 "
        f"would then report a 409 instead of a 403. audits={audits}"
    )


def test_a_permission_denial_does_not_trip_the_circuit_breaker():
    """The denial happened BEFORE the broker was contacted.

    Recording a circuit-breaker failure here would, after five denials, block
    every unrelated legitimate order — a protection that fires on the wrong
    event. Nothing reached MT5 and nothing failed.
    """
    from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied

    broker = _denying_broker()
    with pytest.raises(TradingPermissionDenied):
        asyncio.run(broker.submit_order(_order()))

    assert not broker._circuit_breaker.is_tripped, (
        "a constitutional denial (which never reached MT5) counted toward "
        "the circuit breaker"
    )
    assert not broker._circuit_breaker._failures, (
        f"denial recorded as a broker failure: {broker._circuit_breaker._failures}"
    )


def test_a_genuine_broker_exception_still_reports_ex_exception():
    """The distinct denial must not swallow ordinary broker failures."""
    from quant_nanggroe.engine.execution.base import OrderStatus

    class _BrokenMT5:
        def place_order(self, order):
            raise ValueError("broker socket dropped")

    from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker

    broker = MT5ExecutionBroker(_BrokenMT5())
    result = asyncio.run(broker.submit_order(_order()))

    assert result.status is OrderStatus.REJECTED
    assert result.metadata["error_code"] == "EXCEPTION", (
        f"a plain broker failure reported {result.metadata.get('error_code')!r}"
    )


def test_an_unpriceable_but_submitted_order_is_unknown_not_rejected():
    """`place_order` returned, so the broker may hold the order.

    Reporting REJECTED contradicted `error_code="AMBIGUOUS_SUBMISSION"` and
    invited a retry that could double-submit a live order. The outcome must
    stay UNKNOWN until broker reconciliation.
    """
    from quant_nanggroe.engine.execution.base import OrderStatus

    class _SubmittedNoTickMT5:
        def place_order(self, order):
            return 987654

        def resolve_symbol(self, symbol):
            return symbol

        def symbol_info_tick(self, symbol):
            return None

    from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker

    broker = MT5ExecutionBroker(_SubmittedNoTickMT5())
    result = asyncio.run(broker.submit_order(_order()))

    assert result.status is OrderStatus.UNKNOWN
    assert result.metadata["error_code"] == "AMBIGUOUS_SUBMISSION"
    assert result.metadata["broker_order_id"] == 987654


def test_metadata_forwarding_at_the_conversion_is_undisturbed():
    """mt5_adapter.py:148 forwards metadata into the connector order.

    The permission gate reads the strategy from there; dropping the dict makes
    every order raise before order_send. Pinned so the denial fix cannot
    regress the attribution that gives the denial its strategy name.
    """
    captured = {}

    class _FakeMT5:
        def place_order(self, order):
            captured["order"] = order
            raise RuntimeError("stop here: we only care about the conversion")

    from quant_nanggroe.engine.execution.brokers.mt5_adapter import MT5ExecutionBroker

    broker = MT5ExecutionBroker(_FakeMT5())
    order = _order()
    order.metadata = {"strategy": "ensemble", "reduce_only": True}
    asyncio.run(broker.submit_order(order))

    conn = captured.get("order")
    assert conn is not None, "place_order was never reached"
    assert conn.metadata["strategy"] == "ensemble"
    assert conn.strategy == "ensemble"


# ── the gate itself stays shut ──────────────────────────────────────────


def test_opening_a_position_is_still_denied_by_the_real_gate():
    """Nothing above may have widened the constitutional gate."""
    from quant_nanggroe.engine.risk.trading_permission import (
        TradingPermissionDenied,
        enforce_trading_permission,
    )

    with pytest.raises(TradingPermissionDenied):
        enforce_trading_permission("ensemble")

    # A close is exempt, by design — refusing to close traps capital.
    assert enforce_trading_permission("ensemble", risk_reducing=True).allowed is True


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
