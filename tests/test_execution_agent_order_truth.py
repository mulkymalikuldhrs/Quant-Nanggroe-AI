"""The execution agent must not report an order it never transmitted.

THE DEFECT THIS PINS
--------------------
`ExecutionAgent.run()` used to build its `orders_placed` list by walking its own
LLM-derived `actionable` decisions and stamping each one:

    {"symbol": ..., "action": ..., "quantity": ...,
     "status": "SUBMITTED", "timestamp": datetime.now().isoformat()}

No broker was ever contacted. `agent.py` contains no `place_order`, no
`order_send`, no `submit_order` call and no ToolNode invocation — `use_tools=True`
only *binds* the tools so the model may request them, and a tool call in a
response is an intention, never a transmission. So the list was not an imperfect
measurement, it was a fabricated one, complete with a timestamp implying a
transmission that had not happened. An operator reading `orders_placed` would
conclude the desk was trading while not one order left the process.

That is worse than an empty list. An empty list says "nothing happened"; a
`SUBMITTED` record says "something happened and here is the evidence".

WHAT MUST HOLD NOW
------------------
1. Actionable decisions with no broker call produce an EMPTY `orders_placed`.
2. No order-lifecycle status (`SUBMITTED`/`PLACED`/`FILLED`) appears anywhere in
   what the agent returns — not in the order list, not in the prose, not in the
   structured `data` payload.
3. "Nothing was decided" and "something was decided but nothing was transmitted"
   remain distinguishable, so the empty `orders_placed` cannot be read as "the
   agent did no work".

A note on what this test does NOT do: it does not supply the missing execution
path. Wiring `submit_order` into `run()` so the field could be non-empty is a
separate, larger piece of work. Building that here would mean inventing a
capability, and CANONICAL.md §5.7 forbids documenting or shipping a capability
that is dead — nor does reporting the truth require one.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest

from quant_nanggroe.agents.execution import tools as execution_tools
from quant_nanggroe.agents.execution.agent import ExecutionAgent

# The marker constant is part of the FIX, not the defect. It is imported
# defensively so that against the pre-fix agent this file still collects and
# reports a clean assertion failure — a collection error would prove nothing
# about which behaviour regressed, only that an import went missing.
try:
    from quant_nanggroe.agents.execution.agent import NO_ORDERS_TRANSMITTED
except ImportError:  # pre-fix agent: the marker does not exist yet
    NO_ORDERS_TRANSMITTED = "[NO ORDERS TRANSMITTED]"
from quant_nanggroe.agents.state import TradeAction

# Any status that asserts an order exists on a venue. An agent that cannot reach
# a broker must emit none of them. Checked against every string the agent
# returns, at every depth — a status smuggled into the prose is still a lie an
# operator reads.
TRANSMISSION_STATUSES = ("SUBMITTED", "PLACED", "FILLED", "FILLED_PARTIALLY",
                         "WORKING", "ACCEPTED", "EXECUTED")


class _FakeResponse:
    """Minimal stand-in for an AIMessage.

    `content` plus an optional `tool_calls` attribute, which is all
    `BaseAgent.invoke_llm` hands back to `run()`.
    """

    def __init__(self, content: str = "Execution analysis complete.",
                 tool_calls: List[Dict[str, Any]] | None = None) -> None:
        self.content = content
        # Present-but-empty exercises the `if ... .tool_calls:` guard honestly;
        # absent exercises `hasattr`. Tests below pin each separately.
        if tool_calls is not None:
            self.tool_calls = tool_calls


class _FakeLLM:
    """A chat model that answers with a canned message and never runs a tool.

    Having no `bind_tools`, it is never tool-bound, so `invoke_llm` reaches this
    object whether or not tools are requested. It cannot reach a broker: it has
    no route to one. That is the point — the agent's honesty may not depend on
    the LLM cooperating.
    """

    def __init__(self, tool_calls: List[Dict[str, Any]] | None = None) -> None:
        self._tool_calls = tool_calls
        self.calls: List[Any] = []

    def invoke(self, messages):
        self.calls.append(messages)
        return _FakeResponse(tool_calls=self._tool_calls)


@pytest.fixture(autouse=True)
def _no_broker_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make any attempt to reach a broker an immediate, loud test failure.

    This test runs on a host whose `.env` sets `QNA_LIVE_TRADING=1` and carries
    real MT5 credentials. `submit_order` lazily builds a real `ExecutionManager`,
    so if execution were ever wired into this path the suite would place live
    orders as a side effect of a regression test. The production lazy loaders
    are replaced with functions that raise: reaching either is itself the
    failure this file is here to catch.

    This changes no production behaviour and weakens no guard — it removes the
    capability to send an order from the test environment entirely.
    """
    def _refuse(*args, **kwargs):
        raise AssertionError(
            "The execution agent reached a broker while being tested. That is "
            "the exact defect this file pins: orders_placed may only be "
            "populated by a real transmission, never synthesised from "
            "decisions."
        )

    monkeypatch.setattr(execution_tools, "_get_execution_manager", _refuse)
    monkeypatch.setattr(execution_tools, "_get_execution_tool", _refuse)


def _agent(tool_calls: List[Dict[str, Any]] | None = None) -> ExecutionAgent:
    """An ExecutionAgent on a fake LLM, with the real execution tools bound.

    Tools are left at the production default on purpose. The strongest form of
    this assertion is that the agent stays honest *with* `submit_order` bound
    and available — not merely when it has been stripped of the ability to
    trade.
    """
    return ExecutionAgent(llm=_FakeLLM(tool_calls=tool_calls))


def _state(*decisions: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "decisions": list(decisions),
        "portfolio_state": {},
        "market_data": {},
        "trade_date": "2026-10-01",
        "symbols": ["EURUSD"],
        "agent_outputs": {},
    }


def _status_claims(value: Any, depth: int = 0) -> List[str]:
    """Every string VALUE reachable from a return value, at any nesting depth.

    Dict KEYS are deliberately excluded. `orders_placed` is a state field whose
    name contains "placed", but a field name asserts nothing about an order —
    only a value does. Scanning keys would make this test fail on its own
    vocabulary rather than on any lie the agent actually tells.
    """
    if depth > 8:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out: List[str] = []
        for v in value.values():
            out.extend(_status_claims(v, depth + 1))
        return out
    if isinstance(value, (list, tuple, set)):
        out = []
        for v in value:
            out.extend(_status_claims(v, depth + 1))
        return out
    return []


# ── the defect: decisions must not masquerade as orders ──────────────────

def test_actionable_decisions_are_not_reported_as_orders_placed():
    """The core lie: an actionable decision is not an order.

    Two actionable decisions go in. Nothing is transmitted — there is no wired
    path that could. So `orders_placed` must come back empty.
    """
    result = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
        {"symbol": "GBPUSD", "action": TradeAction.SELL.value, "quantity": 50},
    ))

    assert result["orders_placed"] == [], (
        "The execution agent reported orders it never sent to a broker. "
        f"Got: {result['orders_placed']!r}"
    )


def test_no_transmission_status_appears_anywhere_in_the_return_value():
    """No order-lifecycle status survives anywhere in the agent's output.

    Not in the order list, not in the decision list, not in the prose, not in
    the structured `data` payload. A status is a claim that an order reached a
    venue; an agent with no route to one may not make that claim in any form.
    """
    result = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
    ))

    haystack = _status_claims(result)
    assert haystack, "test is vacuous: the agent returned nothing to inspect"

    for text in haystack:
        for status in TRANSMISSION_STATUSES:
            assert status not in text.upper(), (
                f"Agent output claims order status {status!r} although no broker "
                f"was contacted. Offending text: {text!r}"
            )


def test_requested_tool_calls_are_not_counted_as_orders():
    """A model ASKING to trade is not a trade.

    This is the sharpest case. The LLM returns a `submit_order` tool call, and
    the real `submit_order` is bound and available. The agent still must not
    report an order — nothing executed that tool call, so no order exists. If
    this ever regresses by actually firing the request, the `_no_broker_reachable`
    fixture fails the run instead of sending it.
    """
    result = _agent(tool_calls=[{
        "name": "submit_order",
        "args": {"symbol": "EURUSD", "action": "BUY", "quantity": 100},
    }]).run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
    ))

    assert result["orders_placed"] == [], (
        "A requested tool call was promoted to a placed order without ever "
        f"reaching a broker. Got: {result['orders_placed']!r}"
    )


def test_execution_output_states_that_no_order_was_transmitted():
    """The operator-facing output must say so, not merely omit orders.

    An empty list is ambiguous — it reads the same as "no decision to trade" and
    as "the agent did nothing". The output has to name the truth: decisions were
    analysed, no broker was contacted, nothing was sent.
    """
    result = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
    ))

    output = result["execution_output"]
    assert NO_ORDERS_TRANSMITTED in output, (
        f"Output does not disclose that nothing was transmitted: {output!r}"
    )
    assert "1" in output, (
        f"Output does not say a decision was actually analysed: {output!r}"
    )


def test_structured_data_reports_zero_orders_and_false_broker_contact():
    """The `data` payload is machine-read; it must carry the same truth.

    `data["orders_placed"]` used to be `len(orders_placed)` — a count of
    fabricated records. A consumer counting this believes the desk is trading.
    """
    result = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
        {"symbol": "GBPUSD", "action": TradeAction.CLOSE.value, "quantity": 25},
    ))

    data = result["agent_outputs"]["execution"]["data"]

    assert data["orders_placed"] == 0, (
        f"Structured output counts orders that were never placed: {data!r}"
    )
    assert data["broker_contacted"] is False, (
        f"Structured output claims a broker was contacted: {data!r}"
    )


# ── the empty and non-empty cases must stay distinguishable ──────────────

def test_decided_but_not_transmitted_is_distinguishable_from_nothing_to_do():
    """An empty `orders_placed` must not collapse two different facts.

    Case A: HOLD/VETOED, nothing to execute.
    Case B: two actionable decisions, analysed but not transmitted.

    Both correctly report zero orders. They are NOT the same event, and a
    consumer must be able to tell them apart without parsing prose — otherwise a
    silent failure to route looks exactly like a quiet market.
    """
    quiet = _agent().run(_state(
        {"symbol": "EURUSD", "action": "HOLD", "quantity": 0},
        {"symbol": "GBPUSD", "action": "VETOED", "quantity": 0},
    ))
    busy = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
        {"symbol": "GBPUSD", "action": TradeAction.SELL.value, "quantity": 50},
    ))

    # Neither case may claim an order.
    assert quiet["orders_placed"] == []
    assert busy["orders_placed"] == []

    # The intent counts differ: 0 decisions versus 2 analysed decisions.
    assert len(quiet["orders_intended"]) == 0
    assert len(busy["orders_intended"]) == 2, (
        "Analysed decisions were not recorded, so a failure to route orders "
        "would be indistinguishable from having nothing to do: "
        f"{busy['orders_intended']!r}"
    )

    # ...and so do the structured counts.
    assert quiet["agent_outputs"]["execution"]["data"]["orders_intended"] == 0
    assert busy["agent_outputs"]["execution"]["data"]["orders_intended"] == 2


def test_intended_records_carry_no_order_lifecycle_fields():
    """The decision list must not borrow the vocabulary of an order.

    `status`, an order id, and a submission timestamp are order-lifecycle
    fields. A record that never entered a lifecycle must not wear its clothing
    — that is precisely what made the original list read as executed.
    """
    result = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
    ))

    intended = result["orders_intended"]
    assert len(intended) == 1, f"expected the analysed decision, got {intended!r}"

    record = intended[0]
    assert record == {"symbol": "EURUSD", "action": "BUY", "quantity": 100}, (
        f"Decision record gained fields beyond symbol/action/quantity: {record!r}"
    )
    for banned in ("status", "order_id", "timestamp", "submitted_at", "fill_price"):
        assert banned not in record, (
            f"Decision record carries order-lifecycle field {banned!r}: {record!r}"
        )


def test_intended_records_are_the_analyzed_decisions_not_the_state():
    """The intent list must reflect what was actually analysed.

    Guards the mapping itself: a symbol or quantity silently dropped here would
    make the "nothing was transmitted" report describe a different set of trades
    from the ones that were in play.
    """
    result = _agent().run(_state(
        {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
        {"symbol": "XAUUSD", "action": TradeAction.CLOSE.value, "quantity": 5},
        {"symbol": "GBPUSD", "action": "HOLD", "quantity": 0},  # not actionable
    ))

    assert result["orders_intended"] == [
        {"symbol": "EURUSD", "action": "BUY", "quantity": 100},
        {"symbol": "XAUUSD", "action": "CLOSE", "quantity": 5},
    ], f"analysed decisions were misreported: {result['orders_intended']!r}"


# ── the graph must not resurrect the lie ─────────────────────────────────

def test_graph_order_execution_node_forwards_no_orders_when_none_were_placed():
    """`graph.py` must not turn a truthful empty list back into fake orders.

    The node is driven directly, unbound, against a stub graph whose factory
    hands back a stub execution agent. No graph, no LLM and no factory is
    constructed — the assertion is about the node's own forwarding, so the real
    execution agent's behaviour is irrelevant here.
    """
    from quant_nanggroe.agents import graph as graph_mod

    truthful = {
        "execution_output": f"{NO_ORDERS_TRANSMITTED} 2 actionable decision(s) analysed.",
        "orders_placed": [],
        "orders_intended": [
            {"symbol": "EURUSD", "action": "BUY", "quantity": 100},
            {"symbol": "GBPUSD", "action": "SELL", "quantity": 50},
        ],
        "agent_outputs": {},
        "sender": "execution",
    }

    calls: List[str] = []

    class _StubExecutionAgent:
        def __call__(self, state):
            calls.append("run")
            return truthful

    class _StubFactory:
        def create_agent(self, name):
            calls.append(name)
            assert name == "execution", f"unexpected agent requested: {name!r}"
            return _StubExecutionAgent()

    class _StubGraph:
        _factory = _StubFactory()

        def _check_wall(self, source_node, target_node):
            calls.append("check_wall")

    update = graph_mod.TradingGraph._order_execution_node(_StubGraph(), _state())

    assert calls == ["check_wall", "execution", "run"], (
        f"the node did not exercise the real code path it claims to test: {calls!r}"
    )
    assert update["orders_placed"] == [], (
        f"The graph node manufactured orders from an empty agent result: {update!r}"
    )
    for text in _status_claims(update):
        for status in TRANSMISSION_STATUSES:
            assert status not in text.upper(), (
                f"Graph state asserts order status {status!r}: {text!r}"
            )


def test_graph_order_execution_node_reports_nothing_placed_on_agent_failure():
    """The failure branch must also stay silent about orders.

    An exception is not an order. The node's error branch returns an empty
    `orders_placed`; this pins that it keeps doing so, so a future error path
    cannot fill that list while assembling a diagnostic.
    """
    from quant_nanggroe.agents import graph as graph_mod

    class _ExplodingExecutionAgent:
        def __call__(self, state):
            raise RuntimeError("execution engine unavailable")

    class _StubFactory:
        def create_agent(self, name):
            return _ExplodingExecutionAgent()

    class _StubGraph:
        _factory = _StubFactory()

        def _check_wall(self, source_node, target_node):
            pass

    update = graph_mod.TradingGraph._order_execution_node(_StubGraph(), _state())

    assert update["orders_placed"] == []
    for text in _status_claims(update):
        for status in TRANSMISSION_STATUSES:
            assert status not in text.upper(), (
                f"Error path asserts order status {status!r}: {text!r}"
            )


# ── the audit counter must count real events only ────────────────────────

def test_audit_daily_report_does_not_count_the_agents_order_list():
    """`audit.py` counts `order_placed` audit EVENTS. Confirm it is not fed by
    the execution agent's list.

    Two things are asserted. First, the counter reads audit events, not agent
    output: an agent run that reported orders would still not move it. Second,
    it does move when a real `order_placed` event is logged — otherwise the
    counter is simply broken, which would be its own kind of false comfort.
    """
    import asyncio
    import tempfile
    from pathlib import Path

    from quant_nanggroe.security.audit import AuditLogger

    tmp_db = Path(tempfile.mkdtemp()) / "audit.db"

    async def scenario() -> Dict[str, Any]:
        logger_ = AuditLogger(db_path=tmp_db)
        try:
            agent_result = _agent().run(_state(
                {"symbol": "EURUSD", "action": TradeAction.BUY.value, "quantity": 100},
            ))
            after_agent = await logger_.generate_daily_report()
            return {
                "agent_orders": agent_result["orders_placed"],
                "report": after_agent,
            }
        finally:
            logger_.close()

    outcome = asyncio.run(scenario())

    assert outcome["report"].orders_placed == 0, (
        "The audit daily report counted orders that exist only as a Python "
        "list inside an agent: the counter is not reading observed events."
    )
    assert outcome["agent_orders"] == []

    # Now prove the counter can move — a report stuck at zero proves nothing.
    async def log_real_event() -> int:
        logger_ = AuditLogger(db_path=tmp_db)
        try:
            await logger_.log_event(
                agent="execution",
                event_type="order_placed",
                symbol="EURUSD",
                action="BUY",
                details={"quantity": 100},
            )
            report = await logger_.generate_daily_report()
            return report.orders_placed
        finally:
            logger_.close()

    counted = asyncio.run(log_real_event())
    assert counted == 1, (
        "The audit counter did not move for a real logged `order_placed` "
        f"event, so the zero above proves nothing: counted={counted}"
    )
