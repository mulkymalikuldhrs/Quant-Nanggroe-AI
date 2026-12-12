"""Regression tests for the colony execution worker's execution contract."""
from __future__ import annotations

import pytest

from quant_nanggroe.engine.colony.tasks import TaskStatus, execution_task
from quant_nanggroe.engine.colony.worker import ExecutionWorker
from quant_nanggroe.engine.execution.base import Fill, OrderSide


@pytest.mark.asyncio
async def test_execution_worker_uses_guarded_execution_manager(monkeypatch):
    captured = {}
    fill = Fill(
        id="fill-1",
        order_id="task-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        quantity=0.1,
        price=1.085,
    )

    class Manager:
        async def execute_order(self, order):
            captured["order"] = order
            return fill

    def build_execution_manager(*, allow_live):
        captured["allow_live"] = allow_live
        return Manager()

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        build_execution_manager,
    )
    worker = ExecutionWorker(role="execution", goal="guarded order execution")
    task = execution_task(
        "open EURUSD",
        {
            "symbol": "EURUSD",
            "side": "buy",
            "strategy": "validated_strategy",
            "regime": "trending",
            "quantity": 0.1,
            "price": 1.085,
            "stop_loss": 1.08,
            "take_profit": 1.095,
        },
    )
    task.id = "task-1"

    result = await worker.execute(task)

    order = captured["order"]
    assert captured["allow_live"] is True
    assert order.id == "task-1"
    assert order.symbol == "EURUSD"
    assert order.side is OrderSide.BUY
    assert order.quantity == 0.1
    assert order.metadata["strategy"] == "validated_strategy"
    assert order.metadata["regime"] == "trending"
    assert result["filled"] is True
    assert result["fill_id"] == "fill-1"


@pytest.mark.asyncio
async def test_execution_worker_never_forwards_task_reduce_only(monkeypatch):
    """A task parameter must not exempt an order from the kill switch.

    ExecutionManager reads ``metadata['reduce_only']`` to skip the kill switch
    and position guards. Colony task params are client input, so a task that
    asserts the flag must not reach the manager with it set.
    """
    captured = {}
    fill = Fill(
        id="fill-reduce-1",
        order_id="reduce-task-1",
        symbol="EURUSD",
        side=OrderSide.SELL,
        quantity=0.1,
        price=1.085,
    )

    class Manager:
        async def execute_order(self, order):
            captured["order"] = order
            return fill

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        lambda *, allow_live: Manager(),
    )
    worker = ExecutionWorker(role="execution", goal="guarded order execution")
    task = execution_task(
        "reduce EURUSD",
        {
            "symbol": "EURUSD",
            "side": "sell",
            "strategy": "validated_strategy",
            "quantity": 0.1,
            "price": 1.085,
            "reduce_only": True,
        },
    )
    task.id = "reduce-task-1"

    await worker.execute(task)

    assert "reduce_only" not in captured["order"].metadata


@pytest.mark.asyncio
async def test_execution_worker_uses_broker_native_auto_sizing_when_quantity_is_omitted(monkeypatch):
    from quant_nanggroe.engine_production_bridge import ProductionExecutionManager

    captured = {}
    fill = Fill(
        id="fill-auto-1",
        order_id="auto-task-1",
        symbol="EURUSD",
        side=OrderSide.BUY,
        quantity=0.05,
        price=1.085,
    )

    class Manager:
        async def execute_order(self, order):
            captured["order"] = order
            return fill

    monkeypatch.setattr(
        ProductionExecutionManager,
        "get_current_price",
        lambda self, symbol, side: 1.085,
    )
    monkeypatch.setattr(
        ProductionExecutionManager,
        "calculate_position_size",
        lambda self, symbol, side, entry, stop, risk_pct=None: 0.05,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        lambda *, allow_live: Manager(),
    )

    worker = ExecutionWorker(role="execution", goal="guarded order execution")
    task = execution_task(
        "auto-sized EURUSD",
        {
            "symbol": "EURUSD",
            "side": "buy",
            "strategy": "validated_strategy",
            "stop_loss": 1.08,
        },
    )
    task.id = "auto-task-1"

    result = await worker.execute(task)

    assert captured["order"].quantity == pytest.approx(0.05)
    assert captured["order"].price == pytest.approx(1.085)
    assert result["filled"] is True
    assert result["quantity"] == pytest.approx(0.05)


@pytest.mark.asyncio
async def test_execution_worker_rejects_missing_strategy_before_manager(monkeypatch):
    def forbidden_builder(*, allow_live):
        pytest.fail("ExecutionManager must not be initialized for incomplete intent")

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        forbidden_builder,
    )
    worker = ExecutionWorker(role="execution", goal="guarded order execution")
    task = execution_task(
        "missing strategy",
        {"symbol": "EURUSD", "side": "buy", "quantity": 0.1, "price": 1.085},
    )

    with pytest.raises(ValueError, match="admitted strategy identity"):
        await worker.execute(task)


@pytest.mark.asyncio
async def test_execution_worker_raises_when_manager_rejects_order(monkeypatch):
    class Manager:
        async def execute_order(self, order):
            order.metadata["reason"] = "TRADING_PERMISSION_DENIED"
            return None

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        lambda *, allow_live: Manager(),
    )
    worker = ExecutionWorker(role="execution", goal="guarded order execution")
    task = execution_task(
        "rejected EURUSD",
        {
            "symbol": "EURUSD",
            "side": "buy",
            "strategy": "unapproved_strategy",
            "quantity": 0.1,
            "price": 1.085,
        },
    )

    with pytest.raises(RuntimeError, match="TRADING_PERMISSION_DENIED"):
        await worker.execute(task)


@pytest.mark.asyncio
async def test_worker_run_marks_rejected_execution_failed(monkeypatch):
    class Manager:
        async def execute_order(self, order):
            return None

    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.builder.build_execution_manager",
        lambda *, allow_live: Manager(),
    )
    worker = ExecutionWorker(role="execution", goal="guarded order execution")
    task = execution_task(
        "rejected EURUSD",
        {
            "symbol": "EURUSD",
            "side": "buy",
            "strategy": "unapproved_strategy",
            "quantity": 0.1,
            "price": 1.085,
        },
    )

    result = await worker.run(task)

    assert result.status is TaskStatus.FAILED
    assert result.error is not None
