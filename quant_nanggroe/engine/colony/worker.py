"""Worker agent base class and concrete trading workers.

Each worker has a role, a goal, and a toolset. Workers execute tasks
independently — one failure does not crash the colony.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, List, Optional

from quant_nanggroe.engine.colony.message_bus import Message, MessageBus
from quant_nanggroe.engine.colony.tasks import Task, TaskStatus


@dataclass
class Worker(ABC):
    """Base worker — override execute() with the actual logic."""

    role: str
    goal: str
    toolset: List[str] = field(default_factory=list)
    bus: Optional[MessageBus] = None

    @abstractmethod
    async def execute(self, task: Task) -> Any:
        """Run the task and return a result. One worker failure is isolated."""
        ...

    async def run(self, task: Task) -> Task:
        """Execute a task with lifecycle tracking and error isolation."""
        task.status = TaskStatus.RUNNING
        try:
            result = await self.execute(task)
            task.result = result
            task.status = TaskStatus.SUCCESS
        except Exception as e:
            task.error = f"[{self.role}] {e}"
            task.status = TaskStatus.FAILED
        task.completed_at = __import__("datetime").datetime.utcnow()
        if self.bus:
            await self.bus.publish(Message(
                topic=f"worker.{self.role}.done",
                payload=task,
                sender=self.role,
            ))
        return task


# ── Concrete workers ──────────────────────────────────────────────────


class StrategyWorker(Worker):
    """Runs trading strategies via StrategyRegistry."""

    async def execute(self, task: Task) -> Any:
        strategy_name = task.name
        params = task.params
        symbol = params.get("symbol", "UNKNOWN")
        df = params.get("dataframe")
        if df is None:
            return {"strategy": strategy_name, "signal": "hold", "confidence": 0.0, "error": "no_dataframe"}
        try:
            from quant_nanggroe.engine.strategies.registry import StrategyRegistry
            strategy = StrategyRegistry.create(strategy_name)
            if strategy is None:
                return {"strategy": strategy_name, "signal": "hold", "confidence": 0.0, "error": "unknown_strategy"}
            signal = strategy.generate_signal(df, symbol=symbol)
            return {
                "strategy": strategy_name,
                "signal": signal.direction.value if hasattr(signal, "direction") else "hold",
                "confidence": float(getattr(signal, "confidence", 0.0)),
                "reasoning": getattr(signal, "reasoning", ""),
            }
        except Exception as e:
            return {"strategy": strategy_name, "signal": "error", "confidence": 0.0, "error": str(e)}


class RiskWorker(Worker):
    """Runs risk checks via ConstitutionalRiskGuard."""

    async def execute(self, task: Task) -> Any:
        params = task.params
        try:
            from quant_nanggroe.engine.risk.checks import ConstitutionalRiskGuard
            guard = ConstitutionalRiskGuard()
            symbol = params.get("symbol", "UNKNOWN")
            side = params.get("side", "buy")
            size = params.get("size", 0.01)
            price = params.get("price", 0.0)
            result = guard.evaluate(symbol=symbol, direction=side, lot_size=size, entry=price)
            return {
                "risk_check": task.name,
                "passed": result.get("approved", False),
                "reason": "; ".join(result.get("reasons", []) or result.get("failed_checkpoints", [])),
            }
        except Exception as e:
            return {"risk_check": task.name, "passed": False, "error": str(e)}


class DataWorker(Worker):
    """Fetches market data via ExchangeManager."""

    async def execute(self, task: Task) -> Any:
        params = task.params
        symbol = params.get("symbol", "UNKNOWN")
        try:
            from quant_nanggroe.services import get_exchange_manager
            em = get_exchange_manager()
            from quant_nanggroe.types.market import TimeFrame as TF
            tf_str = params.get("timeframe", "1d")
            tf_map = {"1m": TF.M1, "5m": TF.M5, "15m": TF.M15, "1h": TF.H1, "4h": TF.H4, "1d": TF.D1}
            tf = tf_map.get(tf_str, TF.D1)
            limit = int(params.get("limit", 100))
            candles = await em.get_ohlcv(symbol=symbol, timeframe=tf, limit=limit)
            if not candles:
                return {"data": task.name, "rows": 0, "columns": [], "error": "no_data"}
            import pandas as pd
            df = pd.DataFrame([{"open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume} for c in candles])
            return {"data": task.name, "rows": len(df), "columns": list(df.columns), "dataframe": df}
        except Exception as e:
            return {"data": task.name, "rows": 0, "columns": [], "error": str(e)}


class ExecutionWorker(Worker):
    """Handles order placement via the canonical guarded ExecutionManager."""

    async def execute(self, task: Task) -> Any:
        """Submit only through the canonical guarded ExecutionManager.

        A rejected or incomplete execution is raised to Worker.run(), which
        marks the task FAILED. It must never be reported as a successful task
        containing a nested error object.
        """
        params = task.params
        symbol = str(params.get("symbol", "")).strip()
        side = str(params.get("side", "")).strip().lower()
        strategy = str(params.get("strategy", "")).strip()
        regime = params.get("regime")
        if not symbol:
            raise ValueError("Execution requires an explicit symbol")
        if side not in ("buy", "sell"):
            raise ValueError("Execution side must be buy or sell")
        if not strategy:
            raise ValueError("Execution requires an admitted strategy identity")

        try:
            raw_price = params.get("price")
            price = float(raw_price) if raw_price is not None else 0.0
            raw_quantity = params.get("quantity")
            quantity = float(raw_quantity) if raw_quantity is not None else None
        except (TypeError, ValueError) as exc:
            raise ValueError("Execution price and quantity must be numeric") from exc

        if quantity is not None and quantity <= 0:
            raise ValueError("An explicitly supplied quantity must be positive")
        if quantity is None:
            stop_loss = params.get("stop_loss")
            if stop_loss is None:
                raise ValueError(
                    "Automatic sizing requires an explicit protective stop loss"
                )
            from quant_nanggroe.engine_production_bridge import ProductionExecutionManager

            sizing_bridge = ProductionExecutionManager()
            price = float(sizing_bridge.get_current_price(symbol, side))
            quantity = float(
                sizing_bridge.calculate_position_size(
                    symbol,
                    side,
                    price,
                    float(stop_loss),
                    params.get("risk_pct"),
                )
            )
            if quantity <= 0:
                raise ValueError("Broker-native position sizing returned no tradable volume")
        elif price <= 0:
            raise ValueError("Explicit quantity requires a positive reference price")

        from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
        from quant_nanggroe.engine.execution.builder import build_execution_manager

        manager = build_execution_manager(allow_live=True)
        order = Order(
            id=task.id,
            symbol=symbol,
            side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
            order_type=OrderType.MARKET,
            quantity=quantity,
            price=price,
            stop_loss=params.get("stop_loss"),
            take_profit=params.get("take_profit"),
            metadata={
                "strategy": strategy,
                "regime": regime,
                # `reduce_only` is a privileged field: ExecutionManager reads it
                # to exempt an order from the kill switch and position guards.
                # A colony task parameter is client input, so it must never set
                # it. Reductions that need the exemption must be verified
                # against broker positions at the layer that owns them.
                "source": "qna_colony_execution_worker",
                "task_id": task.id,
            },
        )
        fill = await manager.execute_order(order)
        if fill is None:
            reason = order.metadata.get("reason") or order.metadata.get("error") or "ExecutionManager rejected the order"
            raise RuntimeError(f"Execution rejected for {symbol}: {reason}")

        return {
            "execution": task.name,
            "filled": True,
            "order_id": fill.order_id,
            "fill_id": fill.id,
            "symbol": fill.symbol,
            "side": fill.side.value,
            "quantity": fill.quantity,
            "price": fill.price,
            "commission": fill.commission,
            "retcode": fill.retcode,
        }
