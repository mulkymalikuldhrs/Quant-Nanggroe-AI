"""
Execution Agent for Quant Nanggroe Algorithmics Trading Framework.

Handles smart order routing, order management, and fill tracking.
Ensures best execution quality and monitors slippage.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

try:
    from langchain_core.language_models import BaseChatModel
except ImportError:
    BaseChatModel = None

from quant_nanggroe.agents.base import BaseAgent
from quant_nanggroe.agents.execution.prompts import (
    EXECUTION_SYSTEM_PROMPT,
    EXECUTION_TASK_TEMPLATE,
)
from quant_nanggroe.agents.execution.tools import EXECUTION_TOOLS
from quant_nanggroe.agents.registry import AgentRegistry
from quant_nanggroe.agents.state import AgentRole, AgentState, TradeAction

logger = logging.getLogger(__name__)

# Marker prefixed to every execution path's operator-facing output. A decision
# to trade and an order on a venue are different facts; this states which one
# actually occurred. See the EXECUTION TRUTH block in `run()`.
NO_ORDERS_TRANSMITTED = "[NO ORDERS TRANSMITTED]"


@AgentRegistry.register("execution", AgentRole.EXECUTION)
class ExecutionAgent(BaseAgent):
    """
    Execution Agent for order routing and management.

    Handles smart order routing, order submission, cancellation,
    and fill tracking. Monitors execution quality and slippage.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        tools: Optional[List] = None,
        system_prompt: Optional[str] = None,
    ) -> None:
        super().__init__(
            name="execution",
            role=AgentRole.EXECUTION,
            description=(
                "Handles smart order routing, order management, and fill tracking. "
                "Ensures best execution quality and monitors slippage."
            ),
            llm=llm,
            tools=tools or EXECUTION_TOOLS,
            system_prompt=system_prompt or EXECUTION_SYSTEM_PROMPT,
        )

    def run(self, state: AgentState) -> Dict[str, Any]:
        """Analyse trading decisions and report what was actually transmitted.

        This method has no wired route to a broker, so it never places an
        order. It returns the decisions it ANALYSED under `orders_intended`
        and reports `orders_placed` as empty, with the reason stated in the
        output. Building the missing execution path is separate work; until it
        exists, this agent fails closed rather than reporting orders it did
        not send.
        """
        decisions = state.get("decisions", [])

        # Filter out non-actionable decisions
        actionable = [
            d for d in decisions
            if isinstance(d, dict) and d.get("action") in (
                TradeAction.BUY.value, TradeAction.SELL.value, TradeAction.CLOSE.value
            )
        ]

        if not actionable:
            content = "No actionable trades to execute. All decisions are HOLD or VETOED."
            output = self.create_output(
                content=content,
                # Same keys as the transmitting branch, so a machine consumer
                # can tell "nothing to do" from "could not transmit" without
                # parsing prose. Both report zero orders — correctly.
                data={
                    "orders_placed": 0,
                    "orders_intended": 0,
                    "broker_contacted": False,
                    "execution_status": "NOTHING_TO_EXECUTE",
                    "reason": "No actionable decisions; nothing was analysed for execution.",
                },
                confidence=1.0,
            )
            return {
                "execution_output": content,
                "orders_placed": [],
                # Key always present, so "no decision" and "decision but no
                # transmission" are distinguishable without reading prose.
                "orders_intended": [],
                "agent_outputs": {
                    **state.get("agent_outputs", {}),
                    self.name: output.model_dump(),
                },
                "sender": self.name,
            }

        task = EXECUTION_TASK_TEMPLATE.format(
            decisions=str(actionable)[:2000],
            portfolio_state=str(state.get("portfolio_state", {}))[:1000],
            market_data_summary=self._summarize_market_data(state),
        )

        messages = self.build_messages(state, user_content=task)
        response = self.invoke_llm(messages, use_tools=True)
        content = response.content

        # These are tool REQUESTS the model emitted. Nothing in this method
        # executes them — see EXECUTION TRUTH below — so they are recorded as
        # requested, and never as orders placed.
        tool_calls_requested = []
        if hasattr(response, "tool_calls") and response.tool_calls:
            for tc in response.tool_calls:
                tool_calls_requested.append({"name": tc.get("name", ""), "args": tc.get("args", {})})

            final_response = self.invoke_llm(messages, use_tools=False)
            content = final_response.content

        # ── EXECUTION TRUTH ───────────────────────────────────────────────
        # `run()` has NO wired route to a broker. `use_tools=True` only *binds*
        # `submit_order`/`cancel_order` so the model may REQUEST them; a tool
        # call in the response is an intention, and no ToolNode is ever invoked
        # here to run it. So no order was transmitted, and the only honest
        # value for `orders_placed` is the empty list.
        #
        # An entry stamped "SUBMITTED" with a fresh timestamp at this point is
        # a fabricated execution carrying evidence of a transmission that never
        # happened: an operator reading `orders_placed` concludes the desk is
        # trading when not one order left the process. That is a worse failure
        # than an absent order list, because it buys false confidence.
        # CANONICAL.md §5 (prohibitions 1 and 3) forbids writing down a trade
        # outcome that was not observed. Fails closed until a real broker call
        # can populate this list.
        orders_placed: List[Dict[str, Any]] = []

        # What the agent DECIDED, kept separate from what was TRANSMITTED.
        # Deliberately carries no `status`, no order id and no submission
        # timestamp: those describe an order lifecycle, and these records are
        # not in one. The two lists are different objects with different
        # meanings, not two views of one thing.
        orders_intended = [
            {
                "symbol": d.get("symbol", ""),
                "action": d.get("action", ""),
                "quantity": d.get("quantity", 0),
            }
            for d in actionable
        ]

        reason = (
            f"{len(orders_intended)} actionable decision(s) were analysed; "
            "this agent has no wired execution path, so no broker was "
            "contacted and no order was transmitted."
        )

        output = self.create_output(
            content=f"{NO_ORDERS_TRANSMITTED} {reason}\n\n{content}",
            data={
                "orders_placed": 0,
                "orders_intended": len(orders_intended),
                "broker_contacted": False,
                "execution_status": "NO_ORDERS_TRANSMITTED",
                "reason": reason,
            },
            confidence=0.8,
            tool_calls=tool_calls_requested,
        )

        return {
            "execution_output": f"{NO_ORDERS_TRANSMITTED} {reason}",
            "orders_placed": orders_placed,
            "orders_intended": orders_intended,
            "agent_outputs": {
                **state.get("agent_outputs", {}),
                self.name: output.model_dump(),
            },
            "sender": self.name,
        }

    def _summarize_market_data(self, state: AgentState) -> str:
        """Summarize market data."""
        market_data = state.get("market_data", {})
        if not market_data:
            return "No market data available"
        return str(market_data)[:1000]
